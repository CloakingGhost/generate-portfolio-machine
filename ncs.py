"""NCS 두 세분류(07.05 인공지능서비스구현, 07.07 생성형AI엔지니어링)를 항목 단위로 읽는다.

AI는 항목 ID만 고르고, 위치와 원문은 여기서 꺼낸다. 그래서 근거 문장을 지어낼 수 없다.
ID 모양: 05-04.1.2(수행준거) · 05-04.1.K2(지식) · .S1(기술) · .A1(태도) · 05-04.C7(적용범위)
"""
import json
import re

import llm

FILES = {"05": "ncs05.json", "07": "ncs07.json"}
MAX_HITS_PER_WORD = 25  # 이보다 많이 걸리는 낱말은 아무 정보가 없다.

ITEMS = {}      # 항목 ID -> {file, unit, element, level, field, text}
ELEMENTS = {}   # 요소 ID -> {file, unit, element, level, ids}


def _with_subs(item):
    subs = item.get("sub_items")
    return f"{item['text']}({', '.join(subs)})" if subs else item["text"]


def _load():
    for tag, name in FILES.items():
        data = json.loads((llm.ROOT / "data" / name).read_text(encoding="utf-8-sig"))
        for un, unit in enumerate(data["units"], 1):
            base = {"file": tag, "unit": unit["unit_name"], "level": unit["level"]}
            for el in unit["elements"]:
                key = f"{tag}-{un:02d}.{el['element_no']}"
                meta = {**base, "element": el["element_name"]}
                ids = []

                def add(item_id, field, text):
                    ITEMS[item_id] = {**meta, "field": field, "text": text}
                    ids.append(item_id)

                for i, c in enumerate(el["criteria"], 1):
                    add(f"{key}.{i}", "수행준거", c["text"])
                for field, mark, name_ in (("knowledge", "K", "지식"), ("skills", "S", "기술"), ("attitudes", "A", "태도")):
                    for i, x in enumerate(el.get(field, []), 1):
                        add(f"{key}.{mark}{i}", name_, _with_subs(x))
                ELEMENTS[key] = {**meta, "ids": ids}
            for i, text in enumerate(unit.get("scope", {}).get("considerations", []), 1):
                ITEMS[f"{tag}-{un:02d}.C{i}"] = {**base, "element": "", "field": "적용범위",
                                                 "text": text if isinstance(text, str) else _with_subs(text)}


_load()


def clean_id(text):
    """모델이 '[05-06.1]'처럼 괄호나 설명을 붙여 돌려줘도 ID만 꺼낸다."""
    m = re.search(r"\d{2}-\d{2}(?:\.[A-Z]?\d+)+", text or "")
    return m.group(0) if m else ""


def label(item_id):
    """사람이 읽는 위치와 원문."""
    x = ITEMS[item_id]
    where = f"07.{x['file']} {x['unit']}(수준 {x['level']})" + (f" > {x['element']}" if x["element"] else "")
    return f"{where} · {x['field']} | {x['text']}"


def catalog():
    """1차 후보 고르기에 주는 목록: 요소마다 수행준거와 지식·기술."""
    out = []
    for key, el in ELEMENTS.items():
        crit = " / ".join(ITEMS[i]["text"] for i in el["ids"] if ITEMS[i]["field"] == "수행준거")
        extra = ", ".join(ITEMS[i]["text"] for i in el["ids"] if ITEMS[i]["field"] in ("지식", "기술"))
        out.append(f"[{key}] 07.{el['file']} 수준{el['level']} {el['unit']} > {el['element']}\n"
                   f"  준거: {crit}\n  지식·기술: {extra}")
    return "\n".join(out)


def search(keywords, limit=12):
    """낱말이 글자 그대로 나오는 항목. 요소 선택에서 놓친 지식·적용범위(RAG, Docker 등)를 잡는다."""
    scores = {}
    for word in keywords:
        word = word.strip()
        if len(word) < 2:
            continue
        # 영어 낱말은 다른 낱말의 일부(storage 속 rag)를 걸러낸다.
        pattern = rf"(?<![A-Za-z]){re.escape(word)}(?![A-Za-z])" if word.isascii() else re.escape(word)
        found = [i for i, x in ITEMS.items() if re.search(pattern, x["text"], re.I)]
        if len(found) <= MAX_HITS_PER_WORD:
            for i in found:
                scores[i] = scores.get(i, 0) + 1 / len(found)
    return sorted(scores, key=scores.get, reverse=True)[:limit]
