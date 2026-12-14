"""개발자 보기: 공고 요건을 NCS에 어떻게 연결했고 경험 카드를 왜 그 점수로 봤는지, 저장된 값을 표시용으로 바꾼다.

새로 계산하거나 AI를 부르지 않는다. 화면(Streamlit)을 쓰지 않아 AI 없이 시험할 수 있다.
없는 값은 MISSING으로 둔다. 예전 저장본에는 trace, thinking 같은 칸이 없을 수 있다.
탈락한 경험은 저장되지 않으므로 여기에도 나타나지 않는다(core.select_cards 참고).
"""
import agents
import core
import ncs

MISSING = "(저장 안 됨)"
ON_VALUES = ("on", "1", "true")
LEVELS = ["없음", "조금", "드러남"]


def enabled(env_value, query_value, shared=False):
    """환경변수 DEV_TOOLS가 on·1·true이거나 주소에 ?dev=1이 있을 때만 토글을 보여 준다.

    배포(공유) 모드에서는 누구나 주소를 바꿀 수 있으므로 ?dev=1을 무시하고 환경변수만 본다.
    """
    if (env_value or "").strip().lower() in ON_VALUES:
        return True
    return not shared and (query_value or "").strip() == "1"


def _text(value):
    if value is None or value == "" or value == []:
        return MISSING
    return ", ".join(map(str, value)) if isinstance(value, (list, tuple)) else str(value)


def _item(item_id):
    """(분야, 수준, 사람이 읽는 위치와 문장). 지금 NCS에 없는 ID여도 깨지지 않는다."""
    x = ncs.ITEMS.get(item_id or "")
    if not x:
        return MISSING, MISSING, f"{item_id or MISSING} (NCS에서 찾지 못함)"
    return x["field"], str(x["level"]), ncs.label(item_id)


def _named(value):
    return MISSING if value is None else ("있음" if value else "없음")


def _flags(item):
    # 예전 저장본에 칸이 빠져 있어도 판정할 수 있게 채워서 넘긴다.
    safe = {"type": item.get("type", ""), "grade": item.get("grade", "없음"), "core_terms": item.get("core_terms") or [],
            "links": [{**k, "named": bool(k.get("named"))} for k in item.get("links") or []]}
    try:
        return core.link_flags(safe)
    except KeyError:
        return ["(판정 못 함: 저장된 NCS 항목을 지금 NCS에서 찾지 못했어요)"]


def requirement_view(req, item):
    """공고 요건 하나 → 표시용 데이터. item은 decomposition의 그 요건 결과(없으면 None)."""
    item = item or {}
    view = {"id": req["id"], "text": req["text"], "type": item.get("type") or MISSING,
            "skipped": item.get("type") == "지원조건"}
    if view["skipped"]:
        view["note"] = "지원조건이라 연결·채점 안 함"
        return view
    links = item.get("links")
    view.update(
        actions=_text(item.get("actions")), core_terms=_text(item.get("core_terms")), angles=_text(item.get("angles")),
        grade=item.get("grade") or MISSING,
        links=[{"항목": k.get("id", MISSING), "분야": f, "수준": lv, "문장": label, "등급": k.get("grade") or MISSING,
                "AI가 먼저 쓴 반박": k.get("note") or MISSING, "기술 이름 포함": _named(k.get("named"))}
               for k in links or [] for f, lv, label in [_item(k.get("id"))]],
        links_saved=links is not None,
        rejected=[{"항목": r.get("id", MISSING), "문장": _item(r.get("id"))[2], "제외 이유": r.get("reason") or MISSING}
                  for r in item.get("rejected") or []],
        rubric=[f"{n}점: {t}" for n, t in enumerate(item.get("rubric") or [], 1)] or [MISSING],
        gap_note=item.get("gap_note") or ("(없음)" if "gap_note" in item else MISSING),
        flags=_flags(item) if item else [MISSING],
        trace=None,
    )
    if trace := item.get("trace"):
        kept = trace.get("kept") or []
        view["trace"] = {
            "element_ids": _text(trace.get("element_ids")), "keywords": _text(trace.get("keywords")),
            "summary": (f"후보 {trace.get('offered', MISSING)}개 제시 → AI 판정 {trace.get('judged', MISSING)}개 → "
                        f"남김 {len(kept)}개 → 연결 {len(links or [])}개"),
            "kept": [{"항목": k.get("id", MISSING), "문장": _item(k.get("id"))[2], "등급": k.get("grade") or MISSING,
                      "기술 이름 포함": _named(k.get("named")), "AI가 먼저 쓴 반박": k.get("note") or MISSING,
                      "4개 제한으로 잘림": "예" if k.get("cut") else "아니요"} for k in kept],
        }
    return view


def requirement_views(reqs, decomposition):
    by_req = {x.get("req_id"): x for x in decomposition or []}
    return [requirement_view(r, by_req.get(r["id"])) for r in reqs or []]


def card_view(card, reqs):
    """경험 카드 하나 → 표시용 데이터. 저장된 카드만 받는다(탈락한 경험은 저장되지 않는다)."""
    req_text = {r["id"]: r["text"] for r in reqs or []}
    process = card.get("process")
    thinking = card.get("thinking")
    rows = []
    for t in thinking or []:
        weight = agents.WEIGHTS.get(t.get("criterion"))
        level = t.get("level")
        ok = isinstance(weight, int) and isinstance(level, int)
        rows.append({"항목": t.get("criterion") or MISSING, "가중치": _text(weight),
                     "수준": f"{level} ({LEVELS[level]})" if isinstance(level, int) and 0 <= level <= 2 else _text(level),
                     "환산 점수": f"{weight * level / 2:g}" if ok else MISSING,
                     "인용": t.get("quote") or "-", "더 있으면 좋은 것": t.get("missing") or "-"})
    return {
        "id": card.get("id", MISSING), "title": card.get("title") or MISSING,
        "top": _text(card.get("top")), "total": _text(card.get("total")), "fit": _text(card.get("fit")),
        "process": MISSING if process is None else f"{process}/100",
        "matches": [{"점수": _text(m.get("score")),
                     "요건": f"{m.get('req_id', MISSING)} {req_text.get(m.get('req_id'), '')}".strip(),
                     "기준 NCS 항목": _item(m["item_id"])[2] if m.get("item_id") else "NCS 항목 없이 요건 기준",
                     "인용한 줄": m.get("quote") or MISSING, "이유": m.get("reason") or MISSING}
                    for m in card.get("matches") or []],
        "checks": [{"요건": f"{x.get('req_id', MISSING)} {req_text.get(x.get('req_id'), '')}".strip(),
                    "확인할 점": x.get("note") or MISSING} for x in card.get("checks") or []],
        "thinking": rows, "thinking_saved": thinking is not None,
        "ai_delegated": list(card.get("ai_delegated") or []),
    }
