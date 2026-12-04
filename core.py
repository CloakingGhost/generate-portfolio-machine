"""세 기능(공고 분석, 경험 질문기, 포트폴리오)의 프롬프트와 코드 검사.

LLM이 만들고, 코드가 검사하고(번호·인용·숫자 대조, 완성 판정), 사람이 화면에서 고친다.
요구사항 원문: plan/프롬프트/00_요구사항.md
"""
import json
import re
import uuid
from concurrent.futures import ThreadPoolExecutor

import llm
import schemas

NCS = json.loads((llm.ROOT / "data" / "ncs.json").read_text(encoding="utf-8-sig"))


def _criteria():
    """수행준거 ID -> '능력단위 > 요소 | 문장'. JSON의 키 이름에 덜 의존하도록 읽는다."""
    out = {}
    for unit in NCS["units"]:
        for ei, el in enumerate(unit["elements"], 1):
            el_name = el.get("element_name") or el.get("name", "")
            for ci, c in enumerate(el.get("criteria", []), 1):
                if isinstance(c, str):
                    cid, text = f"{unit['unit_code']}.{ei}.{ci}", c
                else:
                    cid = c.get("id") or c.get("criterion_id") or c.get("code") or f"{unit['unit_code']}.{ei}.{ci}"
                    text = c.get("text") or c.get("sentence") or c.get("criterion", "")
                out[cid] = f"{unit['unit_name']} > {el_name} | {text}"
    return out


CRITERIA = _criteria()

# ---------- 카드 구조와 완성 기준 ----------
# 포트폴리오 덩어리(원인·과정·결과)에 필요한 것에서 거꾸로 정했다. 숫자는 필수가 아니다.
SLOTS = {"problem": "문제 상황", "role": "내 역할", "causes": "원인", "actions": "과정(내 행동)",
         "results": "결과", "lessons": "배운 점"}
REQUIRED = {"problem": 1, "role": 1, "causes": 1, "actions": 2, "results": 1}  # lessons는 선택
GAEJOSIK = "모든 항목은 개조식으로 쓴다: 한 줄에 한 가지, 명사형 종결(~함, ~확인, ~결정), 마침표 없음, 40자 안팎."


def missing_slots(card):
    """필요한 개수를 못 채운 칸. 물어볼 순서대로 돌려준다."""
    return [k for k, n in REQUIRED.items() if len(card[k]) < n]


def _norm(s):
    return re.sub(r"[\s*`\"'“”‘’·\-]+", "", s or "")


def mask(text):
    """URL, 이메일, 키 모양 문자열을 가리고, 첫 제목 앞의 짧은 진행 메시지를 버린다."""
    text = re.sub(r"https?://[^\s)\]]+", "[배포 URL]", text)
    text = re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+|sk-[A-Za-z0-9_-]{10,}", "[민감정보 제외]", text)
    start = re.search(r"^\s*(#{1,4}\s*(경험|프로젝트)|1\.\s*\*\*)", text, re.M)
    # 직접 입력한 글이 잘리지 않도록, 앞부분이 짧을 때만 버린다.
    return text[start.start():] if start and text[:start.start()].count("\n") <= 6 else text


# ---------- (A) 공고 분석 ----------
def extract_job(text, images=()):
    system = """너의 일: 채용 공고에서 포지션, 담당업무, 지원자격, 필수요건, 우대사항을 구분해 뽑는다. 공고마다 구조와 제목이 다르니 뜻으로 판단한다.
- eligibility(지원자격): 학력, 경력 연수, 병역, 근무 조건처럼 직무 능력이 아닌 조건
- requirements(필수요건): 직무를 하려면 반드시 필요한 능력, 기술, 경험. "자격요건"에 섞여 있어도 직무 능력이면 여기에 넣는다.
- preferred(우대사항): 있으면 좋은 것. 필수요건과 섞지 않는다.
표나 이미지에서 읽기 어려운 부분은 추측하지 말고 unreadable_parts에 적는다. 공고에 없는 내용을 덧붙이지 않는다."""
    return llm.call("L1", system, f"[공고 본문 또는 첨부 이미지]\n{text}", schemas.Job,
                    model=llm.LARGE if images else llm.SMALL, images=images)


def decompose(reqs):
    """필수요건을 NCS 수행준거로 분해한다. 점수는 매기지 않는다."""
    listing = "\n".join(f"{k} | {v}" for k, v in CRITERIA.items())
    system = f"""너의 일: 공고의 필수요건마다 그 일을 해내는 데 해당하는 NCS 수행준거를 1~3개 고른다. 점수는 매기지 않는다.
1. criterion_ids는 아래 목록의 ID만 쓴다.
2. 요건이 말하는 행동이 목록에 없으면 criterion_ids를 비우고 ncs_gap을 true로, gap_note에 이유를 한 줄 쓴다.
3. 분야만 비슷한 수행준거를 억지로 고르지 않는다. 특히 RAG, 에이전트, 화면 개발, 배포처럼 목록에 없는 기술은 gap으로 둔다.

[NCS 수행준거 목록: 생성형AI엔지니어링]
{listing}"""
    user = "[필수요건]\n" + "\n".join(f"{r['id']}: {r['text']}" for r in reqs)
    items = llm.call("L2", system, user, schemas.Decomposition, model=llm.LARGE)["items"]
    for item in items:
        item["criterion_ids"] = [c for c in item["criterion_ids"] if c in CRITERIA][:3]
        item["ncs_gap"] = not item["criterion_ids"]
    return items


# ---------- (B) 경험 질문기 ----------
def extract_profile(experience):
    system = """너의 일: 경험 원문에서 프로젝트 기본정보를 뽑는다.
원문에 없는 값, "기록 없음", "No records"는 null. 추정이라고 표시된 내용은 값으로 쓰지 않는다. mode는 solo 또는 team.
role에는 사용자가 직접 했거나 설계·승인한 일만 요약한다. 기간은 YYYY.MM이며 날짜를 짐작하지 않는다."""
    return llm.call("L3", system, f"[경험 원문]\n{experience}", schemas.Profile)


def extract_experiences(experience, profile):
    """원문을 경험 줄기 단위 카드로 만든다. 아직 점수는 없다."""
    system = f"""너의 일: 경험 원문을 '경험 줄기' 단위로 정리한다. 줄기 하나는 [문제 상황 → 원인 → 내 행동 → 결과]가 이어지는 한 가지 일이다.
- 원문에 "### 경험" 제목이 있으면 제목 하나가 줄기 하나다. 번호 항목만 있으면 여러 항목에 흩어진 같은 일을 하나로 모은다.
- 설정값 선택처럼 문제와 이어지지 않는 결정 나열은 줄기로 만들지 않는다.
- role: 이 줄기에서 사용자가 직접 맡은 범위. actions: 사용자가 요청·판단·지시·확인한 일을 순서대로, 선택 이유가 있으면 함께.
- AI가 대신 한 일은 actions에 넣지 말고 ai_delegated에 넣는다.
- 느려짐·오류 같은 문제 증상은 problem이다. results에는 손쓴 뒤 달라진 것만 넣는다.
- 원문에 없으면 빈 배열로 둔다. 그럴듯하게 채우지 않는다. 결정만 있고 결과가 없으면 results는 빈 배열.
- source_quotes: 이 줄기의 근거가 되는 원문 구절 2~4개를 글자 그대로 옮긴다.
- title은 "무엇이 문제였고 무엇을 했는지" 30자 안팎. 줄기는 중요한 것부터 최대 7개.
{GAEJOSIK}"""
    user = f"[프로젝트 기본정보]\n{json.dumps(profile, ensure_ascii=False)}\n\n[경험 원문]\n{experience}"
    cards = llm.call("L4", system, user, schemas.Experiences, model=llm.LARGE)["experiences"]
    for c in cards:
        c["source_quotes"] = [q for q in c["source_quotes"] if _norm(q) in _norm(experience)]
        c.update(id=uuid.uuid4().hex[:8], qa=[], matches=[], rev=0, edited=False)
    return cards


def card_text(card):
    """점수 근거로 인용할 수 있는 글: 카드 항목, 원문 인용, 사용자의 답변."""
    lines = [x for k in SLOTS for x in card[k]] + card["source_quotes"] + [t["answer"] for t in card["qa"]]
    return "\n".join(lines)


def score_cards(cards, reqs, decomposition):
    """공고 요건에서 분해한 수행준거를 각 경험에 대입해 점수를 매긴다. 대상은 공고 문구가 아니라 경험이다."""
    rubric = []
    for r in reqs:
        item = next((x for x in decomposition if x["req_id"] == r["id"]), {"criterion_ids": []})
        crits = [f"  - {c} | {CRITERIA[c]}" for c in item["criterion_ids"]] or ["  - (NCS 미수록: 요건 문장으로 판단, criterion_id는 null)"]
        rubric.append(f"{r['id']}: {r['text']}\n" + "\n".join(crits))
    system = """너의 일: 사용자의 경험 카드 한 장이 평가 기준을 얼마나 충족하는지 채점한다. 평가 대상은 경험이다.
평가 기준의 요건마다 정확히 한 줄씩, 빠짐없이 답한다.
점수: 3=그 행동을 사용자가 직접 했고 결과나 확인이 카드에 있다 / 2=직접 했지만 결과나 확인이 없다 / 1=행동은 다르지만 업무 흐름이나 기술이 비슷하다 / 0=근거 없음.
1. 1점 이상이면 quote에 카드의 글 한 줄을 글자 그대로 옮긴다. 여러 줄을 합치거나 고치지 않는다. 0점이면 quote는 빈 문자열.
2. reason은 왜 그 점수인지 개조식 한 줄. 부족한 것이 있으면 무엇이 없는지 쓴다.
3. criterion_id는 그 요건 아래의 수행준거 중 가장 가까운 것 하나. 수행준거가 없는 요건이면 null.
4. 수행준거의 낱말이 카드에 없어도 하는 일이 같으면 점수를 준다. 억지로 연결하지는 않는다."""

    def one(card):
        user = "[평가 기준]\n" + "\n".join(rubric) + f"\n\n[경험 카드] {card['title']}\n{card_text(card)}"
        return llm.call("L5", system, user, schemas.Scores, model=llm.LARGE)["scores"]

    # 여러 장을 한 번에 채점시키면 작은 모델이 대부분을 빼먹는다. 한 장씩 동시에 부른다.
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(one, cards))
    req_ids = {r["id"] for r in reqs}
    for c, scores in zip(cards, results):
        text = _norm(card_text(c))
        best = {}
        for s in scores:
            if s["criterion_id"] not in CRITERIA:
                s["criterion_id"] = None
            ok = (s["req_id"] in req_ids and 1 <= s["score"] <= 3
                  and _norm(s["quote"]) and _norm(s["quote"]) in text)
            if ok and s["score"] > best.get(s["req_id"], {"score": 0})["score"]:
                best[s["req_id"]] = s
        c["matches"] = sorted(best.values(), key=lambda s: -s["score"])
        c["top"] = max((m["score"] for m in c["matches"]), default=0)
        c["total"] = sum(m["score"] for m in c["matches"])
        c["fit"] = {3: "직접 적합", 2: "인접 적합", 1: "인접 적합", 0: "공고와 연결 없음"}[c["top"]]


def merge_cards(vault, new_cards):
    """새로 뽑은 카드를 보관함에 합친다. 무엇이 어떻게 됐는지 돌려줘 화면에 알린다."""
    report = {"added": [], "updated": [], "kept": [], "excluded": []}
    fitting = sorted((c for c in new_cards if c["matches"]), key=lambda c: (c["top"], c["total"]), reverse=True)
    report["excluded"] = [c["title"] for c in new_cards if not c["matches"]] + [c["title"] for c in fitting[5:]]
    for card in fitting[:5]:
        old = next((i for i, v in enumerate(vault) if _norm(v["title"]) == _norm(card["title"])), None)
        if old is None:
            vault.append(card)
            report["added"].append(card["title"])
        elif vault[old]["qa"] or vault[old]["edited"]:
            report["kept"].append(card["title"])  # 사용자가 손댄 카드는 덮어쓰지 않는다.
        else:
            card["id"], card["rev"] = vault[old]["id"], vault[old]["rev"] + 1
            vault[old] = card
            report["updated"].append(card["title"])
    return report


STAGES = {  # 물을 대상 -> (단계, 초점). 무엇을 물을지는 코드가 정한다.
    "problem": ("1단계 사실", "그때 무슨 일이 있었고 무엇이 문제였나"),
    "role": ("1단계 사실", "그 일에서 직접 맡은 범위"),
    "causes": ("2단계 이유", "그 문제가 왜 생겼다고 판단했나(원인). 반드시 왜 생겼는지를 묻는다"),
    "actions": ("2단계 이유", "직접 무엇을 어떤 순서로 했고 왜 그 방법을 골랐나"),
    "results": ("3단계 결과", "손쓴 뒤 무엇이 달라졌고 어떻게 확인했나"),
    "numbers": ("수치 확인", "얼마나: 바뀌기 전과 후의 크기를 한 번에"),
}

# 답변 가이드: (무엇을 쓰나, 빈칸 틀, 예시). 사용자가 베끼지 않도록 예시는 다른 상황으로 둔다.
GUIDES = {
    "problem": ("그 일을 시작하게 만든 불편이나 이상한 점", "___ 상황에서 ___ 문제가 있었다",
                "알림을 켠 사용자에게 같은 알림이 두 번씩 갔다"),
    "role": ("전체 중에서 내가 책임진 부분. 팀원이나 AI가 한 것과 나눠서", "___ 중에서 ___ 부분을 내가 맡았다 (혼자 / ___명 중)",
             "3명 중에서 알림 보내는 서버 부분을 내가 맡았다"),
    "causes": ("왜 그런 문제가 생겼다고 봤는지. 추측이면 추측이라고 쓰기", "___ 때문이라고 판단했다. ___를 보고 알았다",
               "재시도할 때 보낸 기록을 확인하지 않아서라고 판단했다. 로그에 같은 요청이 두 번 있었다"),
    "actions": ("내가 직접 한 판단, 작업, 확인을 순서대로", "먼저 ___ 했고, 그다음 ___ 했다. ___라서 그 방법을 골랐다",
                "먼저 로그를 확인했고, 그다음 보낸 기록을 저장하게 고쳤다. 가장 적게 바꿀 수 있어서 골랐다"),
    "results": ("손쓴 뒤 달라진 것과 확인한 방법. 아직 못 풀었으면 '아직 해결 전'", "___ 한 뒤 ___ 되었다. ___로 확인했다",
                "고친 뒤 중복 알림이 사라졌다. 같은 상황을 다시 만들어 확인했다"),
    "numbers": ("바뀌기 전과 후의 크기. 대략 값도 괜찮고, 재지 않았으면 '안 잼'", "___이 ___일 때 ___ → ___일 때 ___",
                "알림 100건 중 중복이 20건 → 고친 뒤 0건"),
}

SLOT_RULES = """problem=무엇이 문제였나(바뀌기 전 상태와 수치, 느려짐·오류 같은 증상 포함), role=내가 맡은 범위,
causes=왜 그런 문제가 생겼나(행동과 결과는 넣지 않음), actions=내가 한 판단·작업·확인,
results=문제를 풀려고 손쓴 뒤 달라진 것과 확인한 것(문제 증상은 여기가 아니라 problem), lessons=배운 점"""


def next_target(card):
    """수치가 빠졌으면 한 번만 되묻고, 아니면 빈 칸 중 아직 적게 물어본 칸을 고른다."""
    asked = [t["slot"] for t in card["qa"]]
    if card["qa"] and card["qa"][-1].get("needs_number") and "numbers" not in asked:
        return "numbers"
    return min(missing_slots(card), key=asked.count)


def ask(card, profile):
    slot = next_target(card)
    stage, focus = STAGES[slot]
    system = """너의 일: 사용자가 자기 경험을 떠올리도록 돕는 질문을 딱 하나 만든다. 면접관이 아니라 함께 돌아보는 진행자다.
질문 하나, 열린 질문, 두 문장 이내의 쉬운 존댓말. 말하지 않은 사실을 전제로 묻지 않는다.
반드시 [초점]에 대해서만 묻는다. 이전 답변의 내용을 빌려 구체적으로 묻되 같은 것을 다시 묻지 않는다.
초점이 '얼마나'이면 바뀌기 전과 후의 크기를 한 질문에 함께 묻는다.
basis_quote에는 질문이 기대는 카드 구절을 그대로 옮기고, 없으면 null."""
    history = [{"question": t["question"], "answer": t["answer"]} for t in card["qa"]]
    user = (f"[단계] {stage}\n[초점] {focus}\n[기본정보] {json.dumps(profile, ensure_ascii=False)}\n"
            f"[카드] {card_text(card)}\n[이전 질문과 답] {json.dumps(history, ensure_ascii=False)}")
    return {"slot": slot, "stage": stage, **llm.call("L6", system, user, schemas.Question)}


def skip(card, question):
    """넘어간 질문도 1번으로 센다."""
    card["qa"].append({"slot": question["slot"], "question": question["question"], "answer": "(넘어감)",
                       "needs_number": False, "feedback": "", "added": []})
    card["rev"] += 1


def review(card, question, answer):
    """답변에서 확인된 사실은 어느 칸의 것이든 반영한다. 통과·탈락 판정은 하지 않는다."""
    system = f"""너의 일: 답변에서 확인된 사실을 카드 항목으로 정리한다. 질문한 것과 다른 내용을 답해도 사실이면 맞는 칸에 넣는다.
{SLOT_RULES}
한 내용은 한 칸에만 넣는다. 카드에 이미 있는 내용과 답변에 없는 내용은 넣지 않는다.
짧은 답(예: "96개 0.2초")은 질문의 뜻을 붙여 완전한 한 줄로 쓴다.
"잘 모르겠다" 같은 말, 대상이 드러나지 않는 막연한 말, 서비스에게 하는 요청이나 지시는 넣지 않는다.
needs_number: 늘었다·줄었다·느려졌다·빨라졌다 같은 변화를 말했는데 전과 후의 수치가 하나라도 빠졌으면 true.
feedback: 답을 평가하지 말고, 더 적으면 좋은 것 한 가지를 쉬운 말 한 줄로 쓴다.
{GAEJOSIK}"""
    slot = question["slot"]
    user = (f"[질문의 초점] {STAGES[slot][1]}\n[카드에 이미 있는 항목] {json.dumps({k: card[k] for k in SLOTS}, ensure_ascii=False)}\n"
            f"[질문] {question['question']}\n[답변] {answer}")
    res = llm.call("L7", system, user, schemas.Review)
    # 숫자는 이번 질문·답변이나 카드에 이미 있던 것만 허용한다.
    numbers = set(re.findall(r"\d+", " ".join([answer, question["question"], card_text(card)])))
    added = []
    for item in res["add_items"]:
        key, line = item["slot"], item["text"]
        existing = {_norm(x) for k in SLOTS for x in card[k]}
        if set(re.findall(r"\d+", line)) <= numbers and _norm(line) not in existing:
            card[key].append(line)
            added.append(f"{SLOTS[key]}: {line}")
    card["qa"].append({"slot": slot, "question": question["question"], "answer": answer,
                       "needs_number": res["needs_number"], "feedback": res["feedback"], "added": added})
    card["rev"] += 1


# ---------- (C) 포트폴리오 ----------
def make_block(card, reqs):
    system = f"""너의 일: 경험 카드 한 장을 포트폴리오 한 덩어리로 만든다: 제목, 그림 단계, 원인 3, 과정 3, 결과 3.
1. 카드에 있는 내용만 쓴다. 사실, 숫자, 고유명사를 새로 만들지 않는다.
2. 원인·과정·결과가 3개보다 적으면 있는 만큼만 쓴다. 같은 말을 나눠 채우지 않는다.
3. flow는 그림에 쓸 단계 이름 3~5개. 첫 칸은 문제 상황, 마지막 칸은 해결된 상태. 한 칸 15자 안팎.
4. 제목은 무엇을 해서 무엇이 달라졌는지 40자 이내.
{GAEJOSIK}"""
    matched = [r["text"] for r in reqs if r["id"] in {m["req_id"] for m in card["matches"]}]
    user = f"[관련 요건] {matched}\n[카드] {json.dumps({k: card[k] for k in ('title', *SLOTS)}, ensure_ascii=False)}"
    block = llm.call("L8", system, user, schemas.Block, model=llm.LARGE)
    # mermaid 문법을 모델에 맡기면 깨질 수 있어 그림 코드는 앱이 만든다.
    labels = [x.replace('"', "'") for x in block.pop("flow")[:5]]
    nodes = " --> ".join(f'n{i}["{x}"]' for i, x in enumerate(labels))
    block["visual"] = {"type": "mermaid", "code": f"flowchart LR\n  {nodes}"}
    source = set(re.findall(r"\d+", card_text(card)))
    for key in ("causes", "process", "results"):
        items = [x.rstrip(" .") for x in block[key]]
        items = (items + ["(보완 필요)"] * 3)[:3]
        block[key] = [t if set(re.findall(r"\d+", t)) <= source else f"{t} (확인 필요)" for t in items]
    return block
