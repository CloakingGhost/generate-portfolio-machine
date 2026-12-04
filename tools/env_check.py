#!/usr/bin/env python3
"""신이비 개발 환경 검사 도구 (Windows / macOS 공용, 표준 라이브러리만 사용).

검사 내용
  1. 파이썬 버전: .python-version(또는 --python) 의 major.minor 와 같은지
  2. requirements.txt 의 고정 버전(==) 과 설치된 패키지 비교
     - 누락, 버전 불일치, 고정되지 않은 줄
     - requirements.txt 에도, 그 의존성에도 없는데 설치된 패키지(직접 설치 의심)
  3. .env.example 과 .env 의 변수 "이름" 비교 (값은 절대 출력하지 않음)

이 도구는 아무것도 설치하거나 지우지 않는다. 해결 명령만 출력한다.

종료 코드: 0 문제 없음 / 1 문제 있음 / 2 검사를 시작할 수 없음(파일·가상환경 없음)

사용 예
  Windows : .venv\\Scripts\\python tools\\env_check.py
  macOS   : .venv/bin/python tools/env_check.py
  (가상환경 밖에서 실행하면 저장소의 .venv 파이썬으로 자동으로 다시 실행한다)
  자체 시험: python env_check.py --self-test
"""
from __future__ import annotations

import argparse
import os
import platform
import re
import subprocess
import sys
from importlib import metadata
from pathlib import Path

IGNORED_EXTRAS = {"pip", "setuptools", "wheel"}
CHILD_FLAG = "ENV_CHECK_CHILD"
IS_WINDOWS = os.name == "nt"


# ---------------------------------------------------------------- 출력 준비
def setup_stdout() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def venv_python(root: Path) -> Path:
    if IS_WINDOWS:
        return root / ".venv" / "Scripts" / "python.exe"
    return root / ".venv" / "bin" / "python"


def cmd_python() -> str:
    return r".venv\Scripts\python" if IS_WINDOWS else ".venv/bin/python"


def in_venv() -> bool:
    return sys.prefix != getattr(sys, "base_prefix", sys.prefix)


# ---------------------------------------------------------------- 이름과 표기
def normalize(name: str) -> str:
    """PEP 503 이름 정규화."""
    return re.sub(r"[-_.]+", "-", name).lower()


def read_text(path: Path) -> str:
    # utf-8-sig: Windows 메모장이 붙이는 BOM 제거. 줄바꿈(CRLF/LF)은 splitlines 로 흡수
    return path.read_text(encoding="utf-8-sig")


# ---------------------------------------------------------------- 마커 평가
_MARKER_CLAUSE = re.compile(
    r"""^\s*(sys_platform|platform_system|os_name|python_version)\s*
        (==|!=|<=|>=|<|>)\s*["']([^"']+)["']\s*$""",
    re.X,
)


def _ver_tuple(text: str) -> tuple[int, ...]:
    return tuple(int(p) for p in re.findall(r"\d+", text))


def eval_marker(marker: str, env: dict | None = None) -> tuple[bool, bool]:
    """(적용 여부, 해석 성공 여부). 'and' 로 이어진 단순 조건만 해석한다."""
    env = env or {
        "sys_platform": sys.platform,
        "platform_system": platform.system(),
        "os_name": os.name,
        "python_version": f"{sys.version_info[0]}.{sys.version_info[1]}",
    }
    if " or " in marker or "(" in marker:
        return True, False
    result = True
    for clause in marker.split(" and "):
        m = _MARKER_CLAUSE.match(clause)
        if not m:
            return True, False
        var, op, value = m.groups()
        left = env[var]
        if var == "python_version":
            a, b = _ver_tuple(left), _ver_tuple(value)
        else:
            a, b = left, value
        ok = {
            "==": a == b, "!=": a != b, "<": a < b,
            "<=": a <= b, ">": a > b, ">=": a >= b,
        }[op]
        result = result and ok
    return result, True


# ---------------------------------------------------------------- requirements 읽기
_REQ_LINE = re.compile(
    r"^(?P<name>[A-Za-z0-9][A-Za-z0-9._-]*)(?:\[(?P<extras>[^\]]*)\])?\s*(?P<spec>[^;]*)?(?:;(?P<marker>.*))?$"
)


def parse_requirements(text: str) -> tuple[dict, list[str]]:
    """{정규화 이름: {'name','version','extras','line'}}, 경고 목록"""
    reqs: dict[str, dict] = {}
    warnings: list[str] = []
    text = text.lstrip("﻿")
    for no, raw in enumerate(text.splitlines(), 1):
        line = raw.split(" #", 1)[0].strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("-"):
            warnings.append(f"{no}행 '{line}': 옵션 줄은 검사하지 않습니다.")
            continue
        line = re.sub(r"\s+--hash=\S+", "", line)
        m = _REQ_LINE.match(line)
        if not m:
            warnings.append(f"{no}행 '{line}': 읽을 수 없는 줄입니다.")
            continue
        marker = (m.group("marker") or "").strip()
        if marker:
            applies, understood = eval_marker(marker)
            if not understood:
                warnings.append(f"{no}행 마커 '{marker}'를 해석하지 못해 적용하는 것으로 봅니다.")
            if not applies:
                continue
        spec = (m.group("spec") or "").strip()
        pin = re.fullmatch(r"==\s*([^\s,]+)", spec)
        key = normalize(m.group("name"))
        reqs[key] = {
            "name": m.group("name"),
            "version": pin.group(1) if pin else None,
            "spec": spec,
            "extras": {e.strip().lower() for e in (m.group("extras") or "").split(",") if e.strip()},
            "line": no,
        }
    return reqs, warnings


# ---------------------------------------------------------------- 설치 상태
def installed_distributions() -> dict[str, metadata.Distribution]:
    found: dict[str, metadata.Distribution] = {}
    for dist in metadata.distributions():
        name = dist.metadata.get("Name")
        if name:
            found.setdefault(normalize(name), dist)
    return found


_DEP_NAME = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")
_EXTRA_IN_MARKER = re.compile(r"""extra\s*==\s*["']([^"']+)["']""")


def dependency_closure(reqs: dict, installed: dict) -> set[str]:
    """requirements 의 패키지와, 설치된 메타데이터로 따라간 의존성 전체"""
    seen: set[str] = set()
    queue = [(k, set(v["extras"])) for k, v in reqs.items()]
    while queue:
        key, extras = queue.pop()
        if key in seen:
            continue
        seen.add(key)
        dist = installed.get(key)
        if dist is None:
            continue
        for dep in dist.requires or []:
            name_m = _DEP_NAME.match(dep)
            if not name_m:
                continue
            marker = dep.split(";", 1)[1] if ";" in dep else ""
            extra_m = _EXTRA_IN_MARKER.search(marker)
            if extra_m and normalize(extra_m.group(1)) not in {normalize(e) for e in extras}:
                continue
            dep_extras = set()
            bracket = re.match(r"^\s*[A-Za-z0-9._-]+\[([^\]]*)\]", dep)
            if bracket:
                dep_extras = {e.strip() for e in bracket.group(1).split(",") if e.strip()}
            queue.append((normalize(name_m.group(1)), dep_extras))
    return seen


def compare(reqs: dict, installed: dict) -> dict:
    missing, mismatch, unpinned = [], [], []
    for key, r in sorted(reqs.items()):
        if r["version"] is None:
            unpinned.append(r)
        dist = installed.get(key)
        if dist is None:
            missing.append(r)
        elif r["version"] is not None and dist.version != r["version"]:
            mismatch.append((r, dist.version))
    closure = dependency_closure(reqs, installed)
    extras = sorted(
        (installed[k].metadata["Name"], installed[k].version)
        for k in installed
        if k not in closure and k not in IGNORED_EXTRAS
    )
    return {"missing": missing, "mismatch": mismatch, "unpinned": unpinned, "extras": extras}


# ---------------------------------------------------------------- .env 이름 비교
_ENV_NAME = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=")


def env_names(path: Path) -> set[str]:
    names = set()
    for line in read_text(path).splitlines():
        m = _ENV_NAME.match(line)
        if m and not line.lstrip().startswith("#"):
            names.add(m.group(1))
    return names


# ---------------------------------------------------------------- 실행
def run_check(args) -> int:
    root = Path(args.root).resolve()
    problems: list[str] = []
    fixes: list[str] = []
    notes: list[str] = []

    print("== 신이비 환경 검사 ==")
    print(f"OS: {platform.system()} {platform.release()} / 파이썬: {platform.python_version()}")
    print(f"인터프리터: {sys.executable}")
    print(f"검사 폴더: {root}")
    print(f"가상환경 사용: {'예' if in_venv() else '아니오'}")

    if not args.no_venv and in_venv():
        expected = (root / ".venv").resolve()
        if Path(sys.prefix).resolve() != expected:
            notes.append(f"지금 가상환경({sys.prefix})이 저장소의 .venv 가 아닙니다.")

    # 1. 파이썬 버전
    want = args.python
    pv_file = root / ".python-version"
    if not want and pv_file.exists():
        pv_text = read_text(pv_file).strip()
        want = pv_text.splitlines()[0].strip() if pv_text else None
    if want:
        want_mm = ".".join(want.split(".")[:2])
        have_mm = f"{sys.version_info[0]}.{sys.version_info[1]}"
        if want_mm != have_mm:
            problems.append(f"파이썬 버전 불일치: 필요 {want_mm}, 현재 {have_mm}")
            if IS_WINDOWS:
                fixes.append(f"파이썬 {want_mm} 설치 후: rmdir /s /q .venv  →  py -{want_mm} -m venv .venv")
            else:
                fixes.append(f"파이썬 {want_mm} 설치 후: rm -rf .venv  →  python{want_mm} -m venv .venv")
            fixes.append(f"{cmd_python()} -m pip install -r requirements.txt")
    else:
        notes.append(".python-version 이 없어 파이썬 버전 검사를 건너뜁니다.")

    # 2. 패키지
    req_path = Path(args.requirements) if args.requirements else root / "requirements.txt"
    if not req_path.exists():
        print(f"\n[중단] {req_path} 가 없습니다.")
        return 2
    reqs, warns = parse_requirements(read_text(req_path))
    notes.extend(warns)
    result = compare(reqs, installed_distributions())

    for r in result["unpinned"]:
        problems.append(f"고정되지 않은 줄({r['line']}행): {r['name']}{r['spec']}  →  '==버전'으로 고정하세요")
    for r in result["missing"]:
        problems.append(f"누락: {r['name']}=={r['version']}")
    for r, have in result["mismatch"]:
        problems.append(f"버전 불일치: {r['name']} 필요 {r['version']}, 설치 {have}")
    if result["missing"] or result["mismatch"]:
        fixes.append(f"{cmd_python()} -m pip install -r requirements.txt")
    if result["extras"]:
        label = "참고" if args.allow_extra else "목록에 없는 패키지"
        for name, ver in result["extras"]:
            msg = f"{label}: {name}=={ver} (requirements.txt 에도, 그 의존성에도 없음)"
            (notes if args.allow_extra else problems).append(msg)
        if not args.allow_extra:
            fixes.append("필요한 패키지면 requirements.txt 에 '이름==버전'으로 추가해 커밋하고, 아니면 제거하세요:")
            for name, _ in result["extras"]:
                fixes.append(f"  {cmd_python()} -m pip uninstall {name}")

    # 3. .env 이름
    example, env = root / ".env.example", root / ".env"
    if example.exists() and env.exists():
        need = env_names(example)
        have = env_names(env)
        for n in sorted(need - have):
            problems.append(f".env 에 변수 이름 '{n}' 이 없습니다(.env.example 기준). 값은 출력하지 않습니다.")
            fixes.append(f".env 를 편집기로 열어 '{n}=값' 줄을 넣으세요(이름이 비슷한 다른 줄이 있으면 이름만 고치기).")
        for n in sorted(have - need):
            notes.append(f".env 에만 있는 변수 이름: '{n}' (.env.example 에 없음)")
    elif example.exists():
        notes.append(".env 가 없습니다. .env.example 을 복사해 .env 를 만들고 값을 직접 넣으세요.")

    # 출력
    print()
    if notes:
        print("[참고]")
        for n in notes:
            print(f"  - {n}")
    if problems:
        print("[문제]")
        for p in problems:
            print(f"  - {p}")
        print("[해결 명령] (이 도구는 직접 설치하지 않습니다)")
        for f in dict.fromkeys(fixes):
            print(f"  {f}")
        print("\n결과: 문제 있음")
        return 1
    print("결과: 문제 없음")
    return 0


def maybe_reexec(args, argv: list[str]) -> int | None:
    """가상환경 밖이면 저장소 .venv 의 파이썬으로 다시 실행한다."""
    if args.no_venv or in_venv() or os.environ.get(CHILD_FLAG):
        return None
    root = Path(args.root).resolve()
    py = venv_python(root)
    if not py.exists():
        print("[중단] 가상환경(.venv)이 없습니다. 먼저 만들어 주세요.")
        if IS_WINDOWS:
            print(r"  py -3.13 -m venv .venv  →  .venv\Scripts\python -m pip install -r requirements.txt")
        else:
            print("  python3.13 -m venv .venv  →  .venv/bin/python -m pip install -r requirements.txt")
        print("  (가상환경 없이 지금 파이썬을 검사하려면 --no-venv)")
        return 2
    env = dict(os.environ, **{CHILD_FLAG: "1"})
    return subprocess.call([str(py), str(Path(__file__).resolve()), *argv], env=env)


# ---------------------------------------------------------------- 자체 시험
def self_test() -> int:
    """파일 없이 비교 로직을 시험한다. 설치된 패키지 2개를 기준으로 가짜 requirements 를 만든다."""
    installed = installed_distributions()
    picks = [k for k in sorted(installed) if k not in IGNORED_EXTRAS][:2]
    ok = True

    def check(label, cond):
        nonlocal ok
        print(f"  [{'통과' if cond else '실패'}] {label}")
        ok = ok and cond

    print("== 자체 시험 ==")
    check("이름 정규화 (Foo_Bar.baz → foo-bar-baz)", normalize("Foo_Bar.baz") == "foo-bar-baz")
    env = {"sys_platform": "darwin", "platform_system": "Darwin", "os_name": "posix", "python_version": "3.13"}
    check("마커: mac 에서 sys_platform == 'win32' 는 제외", eval_marker('sys_platform == "win32"', env) == (False, True))
    check("마커: python_version >= '3.11' 적용", eval_marker('python_version >= "3.11"', env) == (True, True))
    check("마커: 해석 못 하는 식은 적용으로 처리", eval_marker('implementation_name == "cpython" or x', env) == (True, False))

    if len(picks) < 1:
        print("  설치된 패키지가 없어 비교 시험을 건너뜁니다.")
        return 0 if ok else 1
    lines = [f"{installed[k].metadata['Name']}=={installed[k].version}" for k in picks]
    lines.append("definitely-not-installed-pkg==0.0.1")
    if len(picks) > 1:
        lines[1] = f"{installed[picks[1]].metadata['Name']}==0.0.0rc999"
    lines.append("unpinned-example>=1.0")
    reqs, _ = parse_requirements("﻿" + "\r\n".join(lines) + "\r\n# 주석\r\n")
    res = compare(reqs, installed)
    check("BOM·CRLF 가 있는 requirements 읽기", len(reqs) == len(lines))
    check("누락 감지", any(r["name"] == "definitely-not-installed-pkg" for r in res["missing"]))
    if len(picks) > 1:
        check("버전 불일치 감지", any(r["version"] == "0.0.0rc999" for r, _ in res["mismatch"]))
    check("고정되지 않은 줄 감지", any(r["name"] == "unpinned-example" for r in res["unpinned"]))
    check("첫 패키지는 정상으로 판정", all(normalize(r["name"]) != picks[0] for r in res["missing"]) and
          all(normalize(r["name"]) != picks[0] for r, _ in res["mismatch"]))
    print(f"\n자체 시험 결과: {'모두 통과' if ok else '실패 있음'}")
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    setup_stdout()
    argv = list(sys.argv[1:] if argv is None else argv)
    p = argparse.ArgumentParser(description="신이비 개발 환경 검사(설치는 하지 않음)")
    p.add_argument("--root", default=".", help="저장소 루트(기본: 현재 폴더)")
    p.add_argument("--requirements", help="requirements 파일 경로(기본: <root>/requirements.txt)")
    p.add_argument("--python", help="필요한 파이썬 버전(예: 3.13). 없으면 <root>/.python-version")
    p.add_argument("--no-venv", action="store_true", help="가상환경으로 다시 실행하지 않고 지금 파이썬을 검사")
    p.add_argument("--allow-extra", action="store_true", help="목록에 없는 패키지를 문제가 아닌 참고로 표시")
    p.add_argument("--self-test", action="store_true", help="파일 없이 검사 로직만 시험")
    args = p.parse_args(argv)
    if args.self_test:
        return self_test()
    code = maybe_reexec(args, argv)
    if code is not None:
        return code
    return run_check(args)


if __name__ == "__main__":
    sys.exit(main())
