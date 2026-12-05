"""Village actions reuse the interviewer's scoring, questions and portfolio logic."""
import re
import secrets
from difflib import SequenceMatcher

import agents
import core
import llm
from ui.portfolio_view import to_markdown
from portfolio_rules import PORTFOLIO_FORMS, auditable_block, make_audited_block, whole_interview

COACHES = {"planner": "record", "senior": "workshop", "number": "field", "people": "link"}
PROFILE_FIELDS = ("org", "topic", "mode", "team_size", "period_start", "period_end", "role")
MAX_QUESTIONS = 5


class JourneyError(Exception):
    def __init__(self, message, status=422):
        self.status = status
        super().__init__(message)


def short_text(value, label, limit):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise JourneyError(f"{label} 내용을 확인해 줘.")
    return value.strip()


def strings(values, label, count=80, length=2000):
    if not isinstance(values, list) or len(values) > count:
        raise JourneyError(f"{label} 목록을 확인해 줘.")
    return [short_text(v, label, length) for v in values]


def clear_portfolio(s):
    s.update(blocks=[], portfolio_ids=[], portfolio_format=None, interview={})


def configure_requirements(s, lines, confirmed=True):
    reqs = [{"id": f"R{i}", "text": line} for i, line in enumerate(lines, 1)]
    decomposition = core.decompose(reqs) if reqs and confirmed else []
    if reqs and confirmed and s["cards"]:
        core.score_cards(s["cards"], reqs, decomposition)
    s.update(reqs=reqs, decomposition=decomposition, confirmed=confirmed, question=None)
    clear_portfolio(s)
    template = (llm.ROOT / "data/pre_prompt.txt").read_text(encoding="utf-8")
    s["prompt"] = (template + "\n\n## 이번에 지원할 공고\n" + s["job"]["position"] + "\n"
                   + "\n".join("- " + line for line in lines)
                   + "\n이 요건과 관련된 경험을 먼저 찾아줘. 공고는 검색 기준으로만 쓰고, 내 경험의 근거는 이 대화에서 찾아줘.")


def new_journey(job, career, recommendation, cards, projects=()):
    s = dict(posting_id=secrets.token_hex(16), job=job, career=career, cards=cards, profile=None, pending=False,
             projects=list(projects), suggested_project_id=None, profile_project_id=None,
             report={}, question=None, from_duties=not job["requirements"], **recommendation)
    for c in cards:
        c.update(qa=[], matches=[], checks=[], top=0, total=0, process=None, fit="다시 채점 필요")
    configure_requirements(s, job["requirements"] or job["duties"])
    return s


EVIDENCE_FIELDS = ("id", "title", "project_id", "source_quotes", "ai_delegated", "edited", *core.SLOTS)


def library_record(card):
    return {key: card[key] for key in EVIDENCE_FIELDS if key in card}


def restore_library(state, library):
    """Project evidence is shared. Questions, scores and portfolios belong to each posting."""
    state["projects"] = library["projects"]
    old = {c["id"]: c for c in state["cards"]}
    cards, changed = [], []
    for entry in library["cards"]:
        c = old.pop(entry["id"], None)
        if c is None:
            c = dict(entry, qa=[], rev=0, matches=[], checks=[], top=0, total=0, process=None, fit="다시 채점 필요")
            changed.append(c)
        elif library_record(c) != entry:
            c.update(entry, rev=c.get("rev", 0)+1)
            changed.append(c)
        cards.append(c)
    affected = set(old) | {c["id"] for c in changed}
    if state["question"] and state["question"]["card"] in affected:
        state["question"] = None
    if affected.intersection(state["portfolio_ids"]):
        clear_portfolio(state)
    if changed and state["reqs"]:
        core.score_cards(changed, state["reqs"], state["decomposition"])
    state["cards"] = cards


def snapshot(s):
    if not s:
        return {}
    public = {k: v for k, v in s.items() if k not in ("experience", "reviewed_handoff")}
    public["cards"] = [dict(c, missing=[core.SLOTS[k] for k in core.missing_slots(c)]) for c in s["cards"]]
    public["coverage"], public["coverage_skipped"] = core.coverage(s["cards"], s["reqs"], s["decomposition"])
    eligible = [c for c in s["cards"] if c.get("matches") and not core.missing_slots(c)]
    ranking = sorted(eligible, key=core.rank, reverse=True)
    public["recommended_ids"] = [c["id"] for c in ranking[:3]]
    by_id = {c["id"]: c for c in s["cards"]}
    public["blocks"] = [auditable_block(by_id[cid], block) if cid in by_id and "audit" not in block else block
                        for cid, block in zip(s["portfolio_ids"], s["blocks"])]
    form = PORTFOLIO_FORMS.get(s.get("portfolio_format"))
    public["portfolio_sections"] = form[1] if form else [("원인", "causes"), ("과정", "process"), ("결과", "results")]
    public["markdown"] = to_markdown(s["blocks"], sections=public["portfolio_sections"],
                                     title=f"{form[0]} 포트폴리오" if form else None) if s["blocks"] else ""
    return public


def card_by_id(s, cid):
    for c in s["cards"]:
        if c["id"] == cid:
            return c
    raise JourneyError("경험 가방에서 카드를 다시 골라 줘.")


def project_suggestion(s, profile):
    """Only propose a match when the topic itself agrees; the owner confirms it."""
    name = core._norm(profile.get("topic")).lower()
    if not name:
        return None
    candidates = [(SequenceMatcher(None, name, core._norm(item["profile"].get("topic")).lower()).ratio(), item["id"])
                  for item in s.get("projects", [])]
    return max(candidates)[1] if candidates and max(candidates)[0] >= .72 else None


# Templates are only used when a generated question repeats existing evidence.
# Each targets one field and can be used once, including previously skipped turns.
FOLLOW_UPS = {
    "problem": ("planner", "그 불편을 처음 발견한 장면을 떠올려 볼까요? 누구에게 어떤 일이 있었어요?"),
    "causes": ("planner", "그 문제가 왜 생겼는지 어떤 단서로 알아냈어요?"),
    "role": ("senior", "함께 만든 부분 중에서 본인이 맡은 범위를 어디까지로 정했어요?"),
    "actions": ("senior", "그다음에 직접 손으로 확인하거나 바꾼 일을 하나만 더 들려줄래요?"),
    "decisions": ("senior", "어떤 방법들을 비교했고, 최종 방법을 고른 이유는 무엇이었어요?"),
    "results": ("number", "바꾼 뒤에 어떤 차이를 확인했어요? 그때 어떻게 확인했는지도 궁금해요."),
    "collab": ("people", "다른 사람이나 AI에게 맡긴 부분은 어떻게 확인하고 조율했어요?"),
    "lessons": ("people", "지금 돌아보면 다음에 같은 일을 할 때 무엇을 다르게 해 보고 싶어요?"),
}
FIELD_HINTS = {
    "problem": r"누구.*불편|무슨 문제|어떤 문제",
    "causes": r"원인|왜 생겼",
    "role": r"어떤 역할|맡은 범위",
    "decisions": r"선택.*이유|고른 이유|왜.*골랐",
    "results": r"무엇이 달라|얼마나 달라|어떻게 측정|어떻게 확인했",
}


def guard_question(card, q, forced):
    previous = [core._norm(t["question"]) for t in card["qa"]]
    text = core._norm(q["question"])
    repeated = any(SequenceMatcher(None, text, seen).ratio() >= .78 for seen in previous)
    filled = [key for key, hint in FIELD_HINTS.items() if re.search(hint, q["question"]) and card.get(key)]
    if not repeated and not filled:
        return q
    gaps = [k for k in FOLLOW_UPS if len(card.get(k, [])) < core.REQUIRED.get(k, 1)]
    gaps.sort(key=lambda k: FOLLOW_UPS[k][0] != (forced or q["agent"]))
    for key in gaps:
        agent, wording = FOLLOW_UPS[key]
        if forced and agent != forced:
            continue
        if any(SequenceMatcher(None, core._norm(wording), seen).ratio() >= .78 for seen in previous):
            continue
        return {**q, "agent":agent, "question":wording, "why":f"카드에서 ‘{core.SLOTS[key]}’ 이야기를 조금 더 듣고 싶어요.",
                "angle":core.SLOTS[key], "follow_up":False, "think_about":[], "basis_quote":None}
    raise JourneyError("이미 답한 내용이 충분해. 다른 카드를 고르거나 기록 공방에서 정리해 보자.")


def mutate(s, action, p, on_progress=None):
    if not s:
        raise JourneyError("먼저 게시판에서 공고를 읽어 줘.")
    reqs, dec = s["reqs"], s["decomposition"]
    if action == "requirements":
        lines = strings(p.get("lines"), "필수 요건")
        if not lines:
            raise JourneyError("준비할 요건을 한 가지 이상 적어 줘.")
        if not s["confirmed"] or lines != [r["text"] for r in reqs]:
            configure_requirements(s, lines)
            s["from_duties"] = lines == s["job"]["duties"] and not s["job"]["requirements"]
        return
    if not s["confirmed"] or not reqs:
        raise JourneyError("게시판에서 준비할 요건을 한 줄 이상 확인해 줘.")
    if action == "profile":
        text = core.mask(short_text(p.get("text"), "프로젝트 경험", 120000))
        structured = core.handoff_cards(text) is not None
        profile = core.extract_profile(text, review_handoff=structured)
        reviewed_handoff = profile.pop("safe_to_copy", False)
        s.update(experience=text, profile=profile, pending=True, reviewed_handoff=reviewed_handoff,
                 suggested_project_id=project_suggestion(s, profile), profile_project_id=None)
    elif action == "cards":
        if not s["pending"]:
            raise JourneyError("먼저 프로젝트 경험을 가져와 줘.")
        profile = p.get("profile")
        if not isinstance(profile, dict):
            raise JourneyError("프로젝트 기본 정보를 확인해 줘.")
        values = {}
        for k in PROFILE_FIELDS:
            v = profile.get(k)
            if v is not None and not isinstance(v, (str, int)):
                raise JourneyError("프로젝트 기본 정보를 확인해 줘.")
            values[k] = str(v).strip()[:2000] if v is not None else ""
        projects = s.setdefault("projects", [])
        project_id = p.get("project_id")
        if project_id:
            project = next((it for it in projects if it["id"] == project_id), None)
            if not project:
                raise JourneyError("목록에서 프로젝트를 다시 골라 줘.")
            project["profile"] = values
        else:
            project_id = secrets.token_hex(10)
            projects.append({"id": project_id, "profile": values})
        if on_progress:
            on_progress("extracting", 0, 0)
        original = {k: str(s["profile"][k]).strip() if s["profile"].get(k) is not None else "" for k in PROFILE_FIELDS}
        prepared = core.handoff_cards(s["experience"]) if s.get("reviewed_handoff") and values == original else None
        new = core.extract_experiences(s["experience"], values, reviewed_cards=prepared)
        if new:
            def scoring(done, total):
                if on_progress:
                    on_progress("scoring", done, total)
            scoring(0, len(new))
            core.score_cards(new, reqs, dec, on_scored=scoring)
        if on_progress:
            on_progress("saving", len(new), len(new))
        for c in new:
            c["project_id"] = project_id
        # Identically titled incidents in different projects need separate evidence.
        vault = [c for c in s["cards"] if c.get("project_id") == project_id]
        # Use the existing title/edited-card merge rules on every matching card.
        # Recommendation is limited in the UI; the library retains all passed cards.
        report = {"added": [], "kept": [], "updated": [], "excluded": []}
        for item in sorted(new, key=core.rank, reverse=True):
            for group, titles in core.merge_cards(vault, [item]).items():
                report[group].extend(titles)
        other = [c for c in s["cards"] if c.get("project_id") != project_id]
        s["cards"] = other + vault
        s["profile_project_id"] = project_id
        s.update(profile=values, report=report, pending=False)
        if report["updated"]:
            s["question"] = None
            clear_portfolio(s)
    elif action == "ask":
        c = card_by_id(s, p.get("card_id"))
        forced = p.get("agent") or None
        if forced is not None and (not isinstance(forced, str) or forced not in COACHES):
            raise JourneyError("코치를 다시 골라 줘.")
        q = s["question"]
        if q and q["card"] == c["id"] and (not forced or q["agent"] == forced):
            return
        remaining = MAX_QUESTIONS - len(c["qa"])
        if remaining <= 0:
            raise JourneyError("이 카드는 다섯 번의 대화를 마쳤어. 더 떠오른 내용은 카드에 직접 적어 줘.")
        question = agents.ask(c, reqs, dec, forced, [core.SLOTS[k] for k in core.missing_slots(c)], remaining)
        question = guard_question(c, question, forced)
        agent = question["agent"]
        s["question"] = dict(question, id=secrets.token_hex(12), card=c["id"],
                             coach=COACHES[agent], guide=agents.AGENTS[agent]["guide"])
    elif action in ("handoff", "answer", "skip"):
        q = s["question"]
        if not q or p.get("question_id") != q["id"]:
            raise JourneyError("이미 바뀐 질문이야. 현재 질문을 다시 열어 줘.", 409)
        c = card_by_id(s, q["card"])
        if action == "handoff":
            if not q.get("handoff"):
                q["handoff"] = agents.handoff(c, q)
            return
        if action == "answer":
            core.review(c, q, short_text(p.get("answer"), "답변", 60000))
            core.score_cards([c], reqs, dec)
            if c["id"] in s["portfolio_ids"]:
                clear_portfolio(s)
        else:
            core.skip(c, q)
        s["question"] = None
    elif action in ("edit", "delete"):
        c = card_by_id(s, p.get("card_id"))
        if action == "edit":
            slots = p.get("slots")
            if not isinstance(slots, dict) or slots.keys() - core.SLOTS.keys():
                raise JourneyError("카드 항목을 확인해 줘.")
            c["title"] = short_text(p.get("title"), "카드 제목", 300)
            for key, values in slots.items():
                c[key] = strings(values, core.SLOTS[key])
            c.update(edited=True, rev=c["rev"] + 1)
            core.split_ai(c)
            core.score_cards([c], reqs, dec)
        else:
            s["cards"].remove(c)
        if s["question"] and s["question"]["card"] == c["id"]:
            s["question"] = None
        if c["id"] in s["portfolio_ids"]:
            clear_portfolio(s)
    elif action == "portfolio":
        ids = strings(p.get("card_ids"), "카드", 3, 100)
        if len(set(ids)) != 3:
            raise JourneyError("서로 다른 카드 세 장을 골라 줘.")
        chosen = [card_by_id(s, cid) for cid in ids]
        format_key = p.get("format", s.get("portfolio_format") or "product")
        if not isinstance(format_key, str) or format_key not in PORTFOLIO_FORMS:
            raise JourneyError("제본대에서 포트폴리오 형식을 다시 골라 줘.")
        if ids == s["portfolio_ids"] and s["blocks"] and ("format" not in p or format_key == s.get("portfolio_format")):
            return
        if any(not c.get("matches") or core.missing_slots(c) for c in chosen):
            raise JourneyError("이번 공고와 연결된 완성 카드 세 장을 골라 줘. 빈 항목은 공방에서 보완할 수 있어.")
        blocks = [make_audited_block(c, reqs, dec, format_key) for c in chosen]
        s.update(blocks=blocks, portfolio_ids=ids, portfolio_format=format_key, interview={})
    elif action == "interview":
        if len(s["blocks"]) != 3:
            raise JourneyError("숲속 제본소에서 포트폴리오를 먼저 완성해 줘.")
        if "all" not in s["interview"]:
            try:
                s["interview"] = {"all": whole_interview(snapshot(s)["blocks"], reqs, dec)}
            except ValueError as e:
                raise JourneyError(str(e)) from e
    else:
        raise JourneyError("요청한 기능을 찾을 수 없어.", 404)
