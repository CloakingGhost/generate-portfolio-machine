# 작업 규칙

## 역할과 담당 폴더

| 담당 | 범위 | 폴더 |
| --- | --- | --- |
| 개발자 | 백엔드 전체, 화면이 쓰는 API | `backend/`, `app.py`, `tools/`, `tests/` |
| 디자이너 | 화면(UI) | `ui/`, `docs/frontend.md`의 산출물 폴더 |

상대 담당 폴더를 고쳐야 하면 먼저 말하고 PR에 적습니다.

## 브랜치

- `main`: 배포되는 브랜치. 직접 커밋·push하지 않고 PR로만 합칩니다.
- 이름: `type/short-name` (영어 소문자, 숫자, 하이픈). 예: `feat/portfolio-rules`, `fix/login-error`
- type: `feat` 기능, `fix` 버그, `refactor` 구조 변경, `docs` 문서, `test` 시험, `chore` 설정·도구
- 브랜치 하나에는 한 가지 일만 담고, 합친 뒤 지웁니다.

## 커밋 메시지

```
type(scope): 요약

왜 바꿨는지 (필요할 때)
```

- type은 브랜치와 같습니다. scope는 `question`, `job`, `portfolio`, `vault`, `ui`, `repo` 등.
- 요약은 한국어로 무엇이 달라지는지 씁니다. 한 커밋은 한 가지 변경입니다.

## worktree로 작업하기

브랜치마다 폴더를 따로 두면, 실행 중인 앱을 건드리지 않고 다른 일을 할 수 있습니다. 저장소 폴더의 **옆**에 `wt-<type>-<name>` 이름으로 만듭니다.

```sh
git fetch origin
git worktree add ../wt-feat-portfolio-rules -b feat/portfolio-rules origin/main
cd ../wt-feat-portfolio-rules
```

- `.env`, `.venv`, `data/app.db`는 Git에 없어서 worktree마다 따로입니다.
  - 가장 간단한 방법: `.env`를 두 폴더의 **부모 폴더**에 한 개 둡니다(앱이 부모 폴더의 `.env`도 읽습니다).
  - 가상환경: mac `sh setup_mac.sh`, Windows는 README의 설치 명령.
- 다 쓴 worktree: `git worktree remove ../wt-feat-portfolio-rules`

## PR

1. 브랜치 push → PR 작성 → 확인 → **Merge commit**으로 합칩니다.
2. 필수 검토자는 없지만, 상대 담당 폴더를 바꿨으면 알려 줍니다.
3. `main`에 합쳐지면 배포된 앱이 바로 바뀌고, 시험 계정과 카드가 지워질 수 있습니다.

## 검사 (hooks)

처음 한 번 켭니다(mac은 `setup_mac.sh`가 켜 줍니다).

```sh
git config core.hooksPath .githooks
```

| 시점 | 검사 |
| --- | --- |
| commit | `main` 직접 커밋, `.env`·DB·개인 자료, gitleaks(설치된 경우), 메시지 형식 |
| push | `main` 직접 push, 브랜치 이름, gitleaks 전체 기록(필수) |

gitleaks 설치: mac `brew install gitleaks`, Windows `winget install Gitleaks.Gitleaks`
직접 검사: `gitleaks git --redact .` (기록 전체), `gitleaks dir --redact .` (현재 파일. `.env`가 있으면 걸리는 것이 정상입니다)

hooks는 각자의 PC에서만 동작합니다. 켜지 않으면 검사되지 않습니다.

## 버전

- 버전은 Git 태그 `vMAJOR.MINOR.PATCH` 하나로 관리하고, 바뀐 점은 `CHANGELOG.md`에 적습니다.
- 코드를 `v2`, `final` 같은 폴더나 파일 이름으로 복사해 두지 않습니다. 이전 상태가 필요하면 태그와 커밋을 봅니다.
- 태그는 `main`에 합친 뒤 붙입니다: `git tag v0.2.0 && git push origin v0.2.0`

## 절대 올리지 않는 것

`.env`, API 키, `.streamlit/`, `data/*.db`, `data/cache/`, `data/demo/`, 개인 경험 원문, 채용 공고 원문 전체. 저장소는 **공개**입니다.
