"""Portfolio writing with card-line provenance and interview questions across experiences."""
from collections import Counter
import json
import re

from pydantic import BaseModel

import agents
import core
import llm

FIELDS = ("causes", "process", "results")
LABELS = {"causes": "원인", "process": "과정", "results": "결과"}
PORTFOLIO_FORMS = {
    "product": ("제품 시연형", [("사용자가 경험한 변화", "results"), ("해결할 불편", "causes"), ("내가 구현한 기능", "process")],
                "제품을 써 보는 독자를 상상한다. 제목과 flow에서 사용자 입장의 작동 장면을 먼저 그린다. 결과는 확인된 사용 경험, 과정은 내가 구현한 기능을 중심으로 쓴다."),
    "decision": ("기술 의사결정형", [("문제와 제약", "causes"), ("선택과 근거", "process"), ("검증과 결과", "results")],
                 "기술 리뷰를 읽는 개발자를 상상한다. 원인에는 제약, 과정에는 실제로 고려한 대안과 선택 근거, 결과에는 검증 방법과 관찰을 우선한다."),
    "team": ("협업·기여형", [("내 역할과 협업", "process"), ("팀이 마주한 문제", "causes"), ("함께 확인한 변화", "results")],
             "공동 작업에서 개인 기여를 알고 싶은 독자를 상상한다. 제목과 과정에 직접 맡은 범위를 명확히 하고, 기록에서 확인한 협업 결정과 함께 확인한 변화를 우선한다."),
}
NUMBER = re.compile(r"(?<!\d)[+-]?\d[\d,]*(?:\.\d+)?\s*(?:%p|%|퍼센트|배|초|분|시간|일|주|개월|년|명|개|건|회|원|ms|msec|MB|GB|TPS|RPS)?", re.I)
PRAISE = re.compile(r"탁월|혁신적|획기적|압도적|독보적|완벽|성공적|최고의|뛰어난")
POLITE = re.compile(r"(?:다|요|죠|습니다|니다|어요|해요)[.!?…]*$")
NOUN_END = re.compile(r"(?:함|음|임|됨|춤|냄|앎|만듦|[가-힣]+(?:었음|했음)|개선|도입|확인|수정|설계|구현|적용|분리|검증|감소|완료|제거|관찰|판단|선택|결정|발생|부족|일치|증가|정리|교체|단축|실행|중단|해결|비교|추가|공유)$")


class SourcedLine(BaseModel):
    text: str
    sources: list[str]


class SourcedBlock(BaseModel):
    title: str
    flow: list[str]
    causes: list[SourcedLine]
    process: list[SourcedLine]
    results: list[SourcedLine]


class InterviewTurn(BaseModel):
    agent: str
    question: str
    lines: list[str]


class CrossInterview(BaseModel):
    turns: list[InterviewTurn]


def _source_table(card):
    return {f"{key}.{i+1}": {"field": label, "text": text}
            for key, label in core.SLOTS.items() for i, text in enumerate(card.get(key, []))
            if text and not text.startswith(core.HINDSIGHT_MARK) and text not in card.get("ai_delegated", [])}


def _numbers(text):
    return {m.group().replace(",", "").replace(" ", "").lower() for m in NUMBER.finditer(text)}


def _normalized(text):
    return re.sub(r"[^가-힣a-z0-9]", "", text.lower())


def auditable_block(card, block):
    """Build a representation for the UI from original card strings. Pure, also handles legacy copies."""
    table = _source_table(card)
    source_ids = block.get("source_ids", {})
    counts = Counter(_normalized(line) for field in FIELDS for line in block[field] if line != "(보완 필요)")
    audit = {}
    for field in FIELDS:
        audit[field] = []
        for i, line in enumerate(block[field]):
            if line == "(보완 필요)":
                audit[field].append({"sources": [], "notes": ["카드에 이 부분의 기록이 더 필요해."]})
                continue
            ids = source_ids.get(field, [])
            if i < len(ids):
                sources = [table[ref] for ref in dict.fromkeys(ids[i]) if ref in table]
            else:
                # A legacy summary has no source mapping. Only attach exact matches.
                sources = [row for row in table.values() if _normalized(line) == _normalized(row["text"])]
            notes = []
            if not sources:
                notes.append("이 문장과 연결된 카드 원문을 확인해 줘.")
            numbers = set().union(*(_numbers(row["text"]) for row in sources))
            missing = sorted(_numbers(line) - numbers)
            if missing:
                notes.append("원문에서 확인할 수 없는 숫자·단위 · " + ", ".join(missing))
            if counts[_normalized(line)] > 1:
                notes.append("같은 문장이 이 경험에 두 번 이상 나와.")
            if len(line) > 40:
                notes.append("40자가 넘는 문장이야. 두 가지 행동이 섞였는지 살펴봐.")
            if POLITE.search(line):
                notes.append("문장 끝을 ‘확인함’처럼 명사형으로 다듬어 봐.")
            elif not NOUN_END.search(line.rstrip(" .")):
                notes.append("명사형으로 끝나는지 확인해 줘.")
            if words := PRAISE.findall(line):
                notes.append("평가를 담은 표현을 구체적인 행동으로 바꿔 봐 · " + ", ".join(dict.fromkeys(words)))
            audit[field].append({"sources": sources, "notes": notes})
    return {**block, "audit": audit}


def make_audited_block(card, reqs, decomposition, format_key="product"):
    table = _source_table(card)
    relevant = {m["req_id"] for m in card.get("matches", [])}
    context = {"제목": card["title"], "카드 원문": table,
               "관련 공고 요건": [r["text"] for r in reqs if r["id"] in relevant],
               "관점": [x.get("angles", []) for x in decomposition if x["req_id"] in relevant]}
    rules = """경험 카드 한 장을 포트폴리오로 쓴다. 카드 원문에서 확인한 사실만 쓴다.
제목은 무엇을 해서 무엇이 달라졌는지 40자 이내, flow는 문제부터 해결까지 짧은 3~5단계다.
원인, 과정, 결과는 각 최대 3문장, 내용이 부족하면 적은 개수만 쓴다. 과정은 무엇을 했고 왜 골랐는지를 적는다.
각 문장에 근거가 되는 카드 원문의 키를 sources로 지정한다. 한 줄에 한 가지, 40자 안팎의 명사형 개조식.
원문에 없는 평가·숫자·단위·결과는 덧붙이지 않는다. AI에게 맡긴 일을 자신의 행동으로 쓰지 않는다."""
    rules += "\n" + PORTFOLIO_FORMS[format_key][2] + " 해당 관점의 근거가 없는 설명은 생략한다."
    draft = llm.call("village_L8", rules, json.dumps(context, ensure_ascii=False), SourcedBlock, model=llm.LARGE)
    labels = [s.replace('"', "'") for s in draft["flow"][:5]]
    nodes = " --> ".join(f'n{i}["{s}"]' for i, s in enumerate(labels))
    block = {"title": draft["title"], "visual": {"type": "mermaid", "code": "flowchart LR\n  " + nodes}, "source_ids": {}}
    for field in FIELDS:
        rows = [(row["text"].strip().rstrip(" ."), [ref for ref in row["sources"] if ref in table])
                for row in draft[field] if row["text"].strip()]
        # Only emit lines with a card reference. Preserve the three slots shown in the export.
        grounded = [row for row in rows if row[1]][:3]
        block[field] = [txt for txt, _ in grounded] + ["(보완 필요)"] * (3-len(grounded))
        block["source_ids"][field] = [ids for _, ids in grounded]
    result = auditable_block(card, block)
    for field in FIELDS:
        for i, row in enumerate(result["audit"][field]):
            if any(note.startswith("원문에서 확인할 수 없는 숫자") for note in row["notes"]):
                result[field][i] += " (수치 확인 필요)"
    return result


def whole_interview(blocks, reqs, decomposition):
    lines = {}
    for i, block in enumerate(blocks):
        for field in FIELDS:
            for j, text in enumerate(block[field]):
                if text and text != "(보완 필요)":
                    lines[f"{i+1}.{field}.{j+1}"] = {"index": i, "title": block["title"], "field": LABELS[field], "text": text}
    if len({row["index"] for row in lines.values()}) < 2:
        raise ValueError("두 경험의 원인·과정·결과를 먼저 채워 줘.")
    rules = """세 경험을 함께 읽고 네 코치가 한 번씩 물을 면접 질문을 만든다.
각 질문은 서로 다른 두 경험의 구체적인 기록을 연결한다. lines에는 질문의 근거로 쓴 줄 ID를 넣는다.
기획자는 문제 정의, 개발자는 대안 선택, 수치 담당은 결과 확인, 협업 담당은 소통·직접 확인을 묻는다.
질문마다 관련된 두 상황이 드러나야 한다. 실제로 기록한 내용만 전제로 삼고, 답이 이미 있는 질문은 피한다."""
    input_ = {"코치": {k: a["wants"] for k,a in agents.AGENTS.items()}, "공고 요건": agents.requirement_lines(reqs,decomposition), "경험 문장":lines}
    draft = llm.call("village_L10",rules,json.dumps(input_,ensure_ascii=False),CrossInterview)
    default_questions = {"planner":"두 경험에서 가장 먼저 풀 문제를 각각 어떻게 정했어요?",
                         "senior":"두 경험에서 고른 방법을 서로 바꾸어 적용한다면 어떤 제약이 생길까요?",
                         "number":"두 경험의 결과를 같은 기준으로 비교할 수 있을까요? 무엇으로 확인할 수 있나요?",
                         "people":"두 경험에서 직접 결정한 일과 동료나 AI에게 맡긴 일은 어떻게 달랐어요?"}
    turns = []
    for key, fallback in default_questions.items():
        turn = next((t for t in draft["turns"] if t["agent"] == key), {})
        refs = [lines[k] for k in dict.fromkeys(turn.get("lines", [])) if k in lines]
        valid = len({r["index"] for r in refs}) >= 2
        if not valid:
            refs = []
            # Favor each coach's own lens when the model omits cross-section references.
            field = {"planner":"원인","senior":"과정","number":"결과","people":"과정"}[key]
            by_order = sorted(lines.values(), key=lambda r:r["field"] != field)
            for row in by_order:
                if all(other["index"] != row["index"] for other in refs):
                    refs.append(row)
                if len(refs) == 2:
                    break
        question = turn.get("question") if valid else None
        turns.append({"agent": key, "question": question or fallback, "references": refs})
    return turns
