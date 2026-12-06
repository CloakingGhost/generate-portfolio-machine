"""세 기능(공고 분석, 경험 질문기, 포트폴리오)의 프롬프트와 코드 검사.

LLM이 만들고, 코드가 검사하고(번호·인용·숫자 대조, 완성 판정), 사람이 화면에서 고친다.
요구사항 원문: plan/프롬프트/00_요구사항.md
"""
import json
import re
import uuid
from concurrent.futures import ThreadPoolExecutor

import agents
import llm
import ncs
import portfolio_doc
import schemas

# ---------- 카드 구조와 완성 기준 ----------
# 포트폴리오 덩어리(원인·과정·결과)에 필요한 것에서 거꾸로 정했다. 숫자는 필수가 아니다.
SLOTS = {"problem": "문제 상황", "role": "내 역할", "causes": "원인", "actions": "과정(내 행동)",
         "decisions": "선택과 이유", "results": "결과", "collab": "일하는 방식", "lessons": "배운 점"}
REQUIRED = {"problem": 1, "role": 1, "causes": 1, "actions": 2, "decisions": 1, "results": 1}  # collab, lessons는 선택
PLAIN = agents.PLAIN
INTERVIEW_MARK = "### 인터뷰 결과"  # 작업했던 AI가 돌려주는 결과의 첫 줄(agents.handoff와 약속)
USER_ACT = re.compile("직접|맡|확인|검토|내가|골|고름|고르|선택|실행|채택|거절|요청|지시")
HINDSIGHT_MARK = "(돌아보며)"  # 당시에 한 일이 아니라 지금 생각한 것. 점수 근거로 쓰지 않는다.
GAEJOSIK = "모든 항목은 개조식으로 쓴다: 한 줄에 한 가지, 명사형 종결(~함, ~확인, ~결정), 마침표 없음, 40자 안팎."


def missing_slots(card):
    """필요한 개수를 못 채운 칸. 물어볼 순서대로 돌려준다."""
    return [k for k, n in REQUIRED.items() if len(card.get(k, [])) < n]


def split_ai(card):
    """AI가 주어이고 내가 한 행동이 없는 줄은 내 칸에서 빼 ai_delegated로 옮긴다(지우지 않는다)."""
    delegated = card.setdefault("ai_delegated", [])
    for key in SLOTS:
        keep = []
        for line in card.get(key, []):
            if re.match(r"AI(가|는)\s", line) and not USER_ACT.search(line):
                if line not in delegated:
                    delegated.append(line)
            else:
                keep.append(line)
        card[key] = keep


def redact(text):
    text = re.sub(r"https?://[^\s)\]]+", "[배포 URL]", text)
    return re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+|sk-[A-Za-z0-9_-]{10,}", "[민감정보 제외]", text)


def parse_interview(text):
    """인터뷰 결과를 (내가 한 일·답한 것, AI가 한 일, 돌아본 생각)으로 나눈다. 형식이 아니면 None."""
    parts = {"mine": [], "ai": [], "hindsight": [], "skip": []}
    current = None
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("####"):
            title = line.lstrip("# ")
            current = ("ai" if title.startswith("AI") else "hindsight" if "돌아보" in title
                       else "mine" if title.startswith("내가") else "skip")
        elif current and line and not line.startswith("```"):
            item = re.sub(r"^([-*•]|\d+\.)\s*", "", line).strip()
            if item and item.strip("() ") not in ("없음", "기록 없음", "모름"):
                parts[current].append(item)
    return (parts["mine"], parts["ai"], parts["hindsight"]) if current else None


def _norm(s):
    return re.sub(r"[\s*`\"'“”‘’·\-]+", "", s or "")


def mask(text):
    """URL, 이메일, 키 모양 문자열을 가리고, 첫 제목 앞의 짧은 진행 메시지를 버린다."""
    text = redact(text)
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


GRADES = {"직접": 0, "부분": 1, "인접": 2}
# 일의 종류를 말하는 낱말은 '콕 집은 기술'이 아니다. 모델이 넣어도 코드가 뺀다.
GENERIC_TERMS = re.compile(r"(웹|앱|모바일|프론트엔드|프런트엔드|백엔드|서버|화면|서비스|개발|배포|설계|구현|AI|인공지능| )+", re.I)


def _candidates(req):
    """1차: 요건을 행동으로 풀어쓰고 NCS에서 살펴볼 곳을 넓게 고른다. 판정은 다음 단계가 한다."""
    system = f"""너의 일: 채용 공고의 필수요건 한 줄을 보고 NCS에서 살펴볼 곳을 넓게 고른다. 여기서는 후보만 고르고 맞는지는 다음 단계가 판정한다.
1. type: 수행(해 본 행동·경험) / 도구(특정 언어·도구·플랫폼 사용) / 지식(이해·지식) / 태도(소통·협업·자세) / 지원조건(학력·전공·자격증·병역·제출물처럼 직무 능력이 아닌 것). 섞여 있으면 중심이 되는 것.
2. actions: 이 요건을 갖춘 사람이 실제로 하는 행동 2~4개. 요건에 없는 기술을 더하지 않는다.
3. element_ids: 아래 목록에서 그 행동이 있을 수 있는 요소 ID를 최대 6개. 서비스를 분석·설계·개발·테스트·이행하는 일은 07.05, 모델·데이터·프롬프트를 고르고 개선하고 검증하는 일은 07.07, 둘 다 해당하면 둘 다 고른다. 지원조건이면 비운다.
4. keywords: NCS 문서에서 글자로 찾아볼 기술 낱말 최대 6개(한국어와 영어 표기). '개발', '능력', 'AI'처럼 어디에나 있는 낱말은 넣지 않는다.
5. angles: 이 요건을 낸 회사가 면접에서 듣고 싶어 할 관점 1~3개. 요건의 낱말에서 읽는다. 예: 'MCP 최적화'→비용, 속도 / 'MCP 관리'→사용자별 권한 / 'MCP 서비스 배포'→운영, 장애 대응. 요건이 막연하면 문제 해결, 선택 이유처럼 일반 관점.
6. core_terms: 요건이 이름을 콕 집은 기술·도구·언어(예: RAG, Docker, Python, 에이전트)와 그 다른 표기. '백엔드', '화면', '서비스', '배포'처럼 일의 종류를 말하는 낱말은 넣지 않는다. 없으면 빈 배열.

[NCS 요소 목록]
{ncs.catalog()}"""
    return llm.call("L2a", system, f"[필수요건] {req['text']}", schemas.Candidates, model=llm.LARGE)


def _verify(req, cand):
    """2차: 후보마다 틀릴 수 있는 이유를 쓰게 하고, 살아남은 것만 남긴다. 채점 기준도 여기서 만든다."""
    offered = []
    for key in list(dict.fromkeys(map(ncs.clean_id, cand["element_ids"])))[:6]:
        offered += ncs.ELEMENTS.get(key, {}).get("ids", [])
    offered += [i for i in ncs.search(cand["core_terms"] + cand["keywords"]) if i not in offered]
    # 여러 요소에 똑같이 반복되는 지식·기술 문장은 하나만 보여 준다.
    unique = {}
    for i in offered:
        unique.setdefault((ncs.ITEMS[i]["field"], ncs.ITEMS[i]["text"]), i)
    offered = list(unique.values())
    listing = "\n".join(f"{i} | {ncs.label(i)}" for i in offered) or "(후보 없음)"
    system = """너의 일: 후보 항목이 이 필수요건에 정말 맞는지 반박해 보고, 살아남은 것만 남긴다. 그다음 경험 채점 기준을 만든다.
여기서 판정하는 것은 '항목이 말하는 대상과 행동이 요건과 같은가'뿐이다. 누가 그 경험이 있는지는 판정하지 않는다. "안다고 해 본 것은 아니다", "실제 경험은 알 수 없다"는 탈락 이유가 아니다.
1. 후보 중 수행준거는 하나도 빠짐없이 reviews에 넣고, 지식·기술·태도·적용범위는 요건과 관련 있어 보이는 것만 넣는다. item_id는 후보 목록의 ID만 쓴다.
2. 후보마다 objection(이 연결이 틀릴 수 있는 이유)을 한 줄로 먼저 쓰고 keep을 정한다. 분야만 비슷하거나 낱말만 겹치고 하는 일이 다르면 keep=false.
3. grade: 직접=항목의 행동과 대상이 요건과 같다 / 부분=요건의 일부만 다룬다 / 인접=흐름은 비슷하지만 대상이나 기술이 다르다.
4. 요건이 콕 집은 기술(RAG, 컨테이너 등)이 이름으로 나오는 지식·기술·적용범위 항목은, 그 기술을 말하는 수행준거가 없으면 남긴다. 수행준거가 아니라는 표시는 코드가 따로 붙인다.
   일반적인 개발·설계 행동을 말하는 수행준거는 요건의 행동과 맞으면 남길 수 있다.
   태도 요건은 태도 항목을 본다. 남기는 것은 최대 4개. 억지로 남기지 않는다. 하나도 없어도 된다.
5. 수준 6~7 능력단위는 신입에게 높은 기준이다. 같은 내용이면 낮은 수준을 고른다.
6. level1~3: 신입의 경험을 채점할 기준을 한 줄씩. 남긴 항목이 있으면 그것과 요건에서, 없으면 요건 문장만으로 만든다.
   level1=관련 개념이나 도구를 알거나 접한 서술. level2=직접 한 행동과 산출물이 드러남. level3=제약이나 문제 상황에 대응하고, 판단 근거와 확인까지 드러남.
   요건에 없는 기술을 요구하지 않는다.
7. gap_note: 요건 중 후보 항목으로 설명되지 않는 부분 한 줄. 없으면 빈 문자열."""
    user = (f"[필수요건] {req['text']}\n[유형] {cand['type']}\n[풀어쓴 행동] {' / '.join(cand['actions'])}\n"
            f"[후보 항목]\n{listing}")
    return offered, llm.call("L2b", system, user, schemas.Verified, model=llm.LARGE)


def names_term(item_id, terms):
    """항목 문장이나 능력단위·요소 이름에 그 기술 이름이 글자로 나오는가."""
    x = ncs.ITEMS[item_id]
    text = _norm(f"{x['unit']} {x['element']} {x['text']}").lower()
    return any(_norm(t).lower() in text for t in terms if _norm(t))


def _decompose_one(req):
    cand = _candidates(req)
    cand["core_terms"] = [t for t in cand["core_terms"] if not GENERIC_TERMS.fullmatch(t.strip())]
    item = {"req_id": req["id"], "type": cand["type"], "actions": cand["actions"], "core_terms": cand["core_terms"], "angles": cand["angles"],
            "links": [], "rejected": [], "grade": "없음", "rubric": [], "gap_note": ""}
    if cand["type"] == "지원조건":
        return item  # 직무 능력이 아니므로 연결도 채점도 하지 않는다.
    offered, res = _verify(req, cand)
    seen, kept = set(), []
    for r in res["reviews"]:
        i = ncs.clean_id(r["item_id"])
        if i not in offered or i in seen:
            continue
        seen.add(i)
        if r["keep"]:
            kept.append({"id": i, "grade": r["grade"], "note": r["objection"]})
        else:
            item["rejected"].append({"id": i, "reason": r["objection"]})
    # 요건이 콕 집은 기술이 항목에 없으면, 모델이 뭐라 했든 '인접'까지만 인정한다.
    for k in kept:
        k["named"] = names_term(k["id"], cand["core_terms"])
        if cand["core_terms"] and not k["named"]:
            k["grade"] = "인접"
    # 기술 이름이 나오는 항목 > 연결 등급 > 수행준거 > 낮은 수준
    kept.sort(key=lambda k: (not k["named"], GRADES[k["grade"]], ncs.ITEMS[k["id"]]["field"] != "수행준거",
                             ncs.ITEMS[k["id"]]["level"]))
    item["links"] = kept[:4]
    item["grade"] = item["links"][0]["grade"] if item["links"] else "없음"
    item["rubric"] = [res["level1"], res["level2"], res["level3"]]
    item["gap_note"] = res["gap_note"]
    return item


def decompose(reqs):
    """필수요건마다 NCS를 두 번에 걸쳐 연결한다. 점수는 매기지 않는다."""
    with ThreadPoolExecutor(max_workers=6) as pool:
        return list(pool.map(_decompose_one, reqs))


def link_flags(item):
    """사람이 확인해야 할 점. 코드가 판정한다."""
    if item["type"] == "지원조건":
        return []
    if not item["links"]:
        return ["NCS 근거 없음 · 요건 문장으로 채점"]
    found = [ncs.ITEMS[k["id"]] for k in item["links"]]
    flags = []
    if item.get("core_terms") and not any(k["named"] for k in item["links"]):
        flags.append(f"NCS 연결 항목에 기술 이름 없음: {', '.join(item['core_terms'])}")
    if not any(x["field"] == "수행준거" for x in found):
        flags.append("수행준거 근거 아님")
    if all(x["level"] >= 6 for x in found):
        flags.append("수준 6~7 참고용")
    if item["grade"] == "인접":
        flags.append("인접 연결만 있음")
    return flags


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
- role: 이 줄기에서 사용자가 직접 맡은 범위. actions: 사용자가 요청·판단·지시·확인한 일을 순서대로.
- decisions: 무엇을 왜 골랐는지(구성, 방식, 기술, 버린 대안). "무엇을 고름: 이유" 모양.
- collab: 사용자가 한 것만. 다른 사람과 맞춘 방식, 문제가 생겼을 때의 대응, AI에게 무엇을 맡겼고 사용자가 무엇을 직접 확인했는지. AI가 주어인 일("AI가 대조함")은 ai_delegated에 넣는다.
- 원문에 "(AI 분석)", "(AI 확인)"처럼 표시된 내용은 그 표시를 줄 끝에 그대로 남긴다.
- 읽는 사람은 수십 장을 훑는다. 칸마다 핵심만 최대 4줄.
- AI가 대신 한 일은 actions에 넣지 말고 ai_delegated에 넣는다.
- 느려짐·오류 같은 문제 증상은 problem이다. results에는 손쓴 뒤 달라진 것만 넣는다.
- 원문에 없으면 빈 배열로 둔다. 그럴듯하게 채우지 않는다. 결정만 있고 결과가 없으면 results는 빈 배열.
- architecture: 사용자가 그림을 그릴 때 참고할 구성 요소와 데이터 흐름. "출발 → 도착: 오가는 것" 모양(예: "화면 → 서버: 질문 전달"). 원문에 구성 요소나 흐름이 나올 때만 쓰고, 없으면 빈 배열.
- source_quotes: 이 줄기의 근거가 되는 원문 구절 2~4개를 글자 그대로 옮긴다.
- title은 "무엇이 문제였고 무엇을 했는지" 30자 안팎. 줄기는 중요한 것부터 최대 7개.
{PLAIN}
{GAEJOSIK}"""
    user = f"[프로젝트 기본정보]\n{json.dumps(profile, ensure_ascii=False)}\n\n[경험 원문]\n{experience}"
    cards = llm.call("L4", system, user, schemas.Experiences, model=llm.LARGE)["experiences"]
    for c in cards:
        c["source_quotes"] = [q for q in c["source_quotes"] if _norm(q) in _norm(experience)]
        c["architecture"] = [x for x in c["architecture"] if x.strip("() ") not in ("", "기록 없음", "없음")]
        split_ai(c)
        c.update(id=uuid.uuid4().hex[:8], qa=[], matches=[], checks=[], rev=0, edited=False)
    return cards


def card_text(card):
    """점수 근거로 인용할 수 있는 글: 카드 항목, 원문 인용, 사용자의 답변."""
    lines = [x for k in SLOTS for x in card.get(k, [])] + card["source_quotes"] + [t["answer"] for t in card["qa"]]
    return "\n".join(lines)


def _evidence(card):
    """채점 근거가 될 수 있는 줄: (전체, 직접 한 일). 돌아보며 한 생각과 남이 한 일이 섞일 수 있는 원문 인용은 뺀다."""
    every = [x for k in SLOTS for x in card.get(k, []) if not x.startswith(HINDSIGHT_MARK)]
    own = [x for k in ("role", "causes", "actions", "decisions", "results", "collab")
           for x in card.get(k, []) if not x.startswith(HINDSIGHT_MARK) and "(AI " not in x]
    return _norm("\n".join(every)), _norm("\n".join(own))


def _quoted(quote, *pools):
    """인용 가운데 카드에 실제로 있는 한 줄을 돌려준다. 앞의 pool부터 찾는다. 없으면 빈 문자열.

    모델은 여러 줄을 ' / '로 잇거나 [칸 이름]을 붙여 보내기도 해서 나눠서 본다.
    """
    parts = [re.sub(r"^\s*\[[^\]]*\]\s*", "", p).strip(" \"'") for p in re.split(r"\s+/\s+|\n|…|\.\.\.", quote or "")]
    for pool_ in pools:
        for part in parts:
            if len(_norm(part)) >= 4 and _norm(part) in pool_:
                return part
    return ""


def thinking_score(items):
    """가중치 합. 수준 0·1·2를 0·절반·전부로 친다."""
    return round(sum(agents.WEIGHTS[t["criterion"]] * t["level"] / 2 for t in items))


def score_cards(cards, reqs, decomposition):
    """경험을 두 가지로 본다: 공고 요건에 맞는가(요건별 0~3), 어떤 생각으로 했는가(가중치 0~100)."""
    by_req = {x["req_id"]: x for x in decomposition}
    scored = [r for r in reqs if by_req.get(r["id"], {}).get("type") != "지원조건"]
    rubric = []
    for r in scored:
        item = by_req.get(r["id"], {"links": [], "rubric": []})
        lines = [f"{r['id']}: {r['text']}"]
        if item.get("core_terms"):
            lines.append(f"  핵심 기술: {', '.join(item['core_terms'])}")
        lines += [f"  {n}점 기준: {t}" for n, t in enumerate(item["rubric"], 1)]
        lines += [f"  - {k['id']} | {ncs.label(k['id'])}" for k in item["links"]] or ["  - (NCS 근거 없음: item_id는 null)"]
        rubric.append("\n".join(lines))
    system = """너의 일: 사용자의 경험 카드 한 장을 채점한다. 평가 대상은 경험이다. 두 가지를 따로 본다.

[1. scores: 공고 요건 적합] 평가 기준의 요건마다 정확히 한 줄씩, 빠짐없이 답한다.
점수: 0=증거 없음 / 1=관련 개념이나 도구를 알거나 접한 서술만 있음 / 2=사용자가 직접 수행함 / 3=직접 수행했고, 왜 그렇게 했는지(판단)와 결과 확인까지 드러남.
기술의 난이도나 지식의 양으로 점수를 올리거나 내리지 않는다. 요건마다 적힌 기준은 무엇이 관련 있는 행동인지 볼 때 참고한다.
1. 본인이 했다는 서술이 없는 것, 팀이 한 것, AI가 제안하거나 대신 한 것((AI 분석), (AI 확인) 표시 줄 포함)은 점수에 넣지 않는다. 그런 부분이 요건과 관련 있으면 check에 무엇을 확인해야 하는지 한 줄로 쓰고, 없으면 check는 빈 문자열.
2. NCS 항목과 점수 기준은 잣대일 뿐 경험이 아니다. 거기 적힌 내용을 사용자가 한 것으로 여기지 않는다.
3. 1점 이상이면 quote에 근거가 되는 카드의 한 줄(또는 그 일부)을 글자 그대로 옮긴다. 여러 줄을 잇지 않는다. 0점이면 빈 문자열.
4. reason은 왜 그 점수인지 개조식 한 줄.
5. item_id는 그 요건 아래 NCS 항목 중 가장 가까운 것 하나. 없으면 null.
6. NCS의 낱말이 카드에 없어도 하는 일이 같으면 점수를 준다. 억지로 연결하지는 않는다.
7. 요건에 '핵심 기술'이 있으면, 그 기술(또는 그 기술에 속하는 도구)을 썼다는 서술이 카드에 있어야 2점 이상이다. 비슷한 것을 만든 서술만 있으면 최대 1점.

[2. thinking: 어떤 생각으로 했는가] 요건과 상관없이 아래 다섯 항목을 모두, 한 줄씩 답한다. level 0=없음, 1=언급은 있으나 구체적이지 않음, 2=구체적으로 드러남.
- 문제 정의: 누구의 어떤 문제였고 어떻게 알았는지
- 판단 이유: 왜 그 방식·구성·기술을 골랐는지, 무엇과 견줬는지. 2는 고른 것과 그 이유(제약이나 견준 대안)가 함께 있을 때만. 한 일의 목적만 있으면 1
- 직접 행동: 본인이 무엇을 어떤 순서로 했는지
- 결과 확인: 무엇이 달라졌고 어떻게 확인했는지. 숫자가 없어도 확인 방법이 구체적이면 2
- 일하는 방식: 소통, 문제가 생겼을 때의 대응, AI를 쓰고 확인한 방식
quote는 level이 1 이상이면 카드의 한 줄 그대로(여러 줄을 잇지 않는다), missing은 2가 아니면 무엇이 더 있으면 좋은지 한 줄."""

    def one(card):
        body = "\n".join(f"[{label}] {x}" for k, label in SLOTS.items() for x in card.get(k, [])
                         if not x.startswith(HINDSIGHT_MARK))
        delegated = " / ".join(card.get("ai_delegated", [])) or "없음"
        user = ("[평가 기준]\n" + ("\n".join(rubric) or "(채점할 요건 없음: scores는 빈 배열)") +
                f"\n\n[경험 카드] {card['title']}\n{body}\n\n[AI가 대신 한 일: 점수에 넣지 않음] {delegated}")
        return llm.call("L5", system, user, schemas.Scores, model=llm.LARGE)

    # 여러 장을 한 번에 채점시키면 작은 모델이 대부분을 빼먹는다. 한 장씩 동시에 부른다.
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(one, cards))
    req_ids = {r["id"] for r in scored}
    for c, result in zip(cards, results):
        every, own = _evidence(c)
        best, checks = {}, {}
        for s in result["scores"]:
            req = s["req_id"]
            if req not in req_ids:
                continue
            if s["check"].strip():
                checks[req] = s["check"].strip()
            s["item_id"] = ncs.clean_id(s["item_id"])
            if s["item_id"] not in {k["id"] for k in by_req.get(req, {}).get("links", [])}:
                s["item_id"] = None
            s["quote"] = _quoted(s["quote"], own, every)
            if not (1 <= s["score"] <= 3 and s["quote"]):
                continue  # 인용이 카드에 없으면 버린다.
            if s["score"] >= 2 and _norm(s["quote"]) not in own:
                s["score"], s["reason"] = 1, s["reason"] + " (직접 한 일을 적은 줄이 아니라 1점)"
            if s["score"] > best.get(req, {"score": 0})["score"]:
                best[req] = s
        thinking = {}
        for t in result["thinking"]:
            pool_ = every if t["criterion"] == "문제 정의" else own
            t["quote"] = _quoted(t["quote"], pool_)
            t["level"] = max(0, min(2, t["level"])) if t["quote"] else 0
            if t["criterion"] == "판단 이유" and t["level"] == 2 and not [x for x in c.get("decisions", []) if not x.startswith(HINDSIGHT_MARK)]:
                t["level"], t["missing"] = 1, "무엇을 두고 왜 골랐는지(견준 방법이나 제약)"
            thinking[t["criterion"]] = t
        c["thinking"] = [thinking.get(k, {"criterion": k, "level": 0, "quote": "", "missing": ""}) for k in agents.WEIGHTS]
        c["process"] = thinking_score(c["thinking"])
        c["matches"] = sorted(best.values(), key=lambda s: -s["score"])
        c["checks"] = [{"req_id": k, "note": v} for k, v in checks.items()]
        c["top"] = max((m["score"] for m in c["matches"]), default=0)
        c["total"] = sum(m["score"] for m in c["matches"])
        c["fit"] = {3: "직접 수행+판단", 2: "직접 수행", 1: "접한 수준", 0: "공고와 연결 없음"}[c["top"]]


def rank(card):
    """정렬 기준: 공고에 가장 맞는 정도 → 생각이 드러난 정도 → 연결 합."""
    return (card["top"], card.get("process") or 0, card["total"])


def coverage(cards, reqs, decomposition):
    """요건별 최고점. 분모를 함께 보여 주려고 채점에서 뺀 요건 수도 돌려준다."""
    kinds = {x["req_id"]: x["type"] for x in decomposition}
    rows = []
    for r in reqs:
        if kinds.get(r["id"]) == "지원조건":
            continue
        hits = [(m["score"], c["title"]) for c in cards for m in c["matches"] if m["req_id"] == r["id"]]
        score, title = max(hits, key=lambda h: h[0], default=(0, ""))
        rows.append({"id": r["id"], "text": r["text"], "score": score, "card": title})
    return rows, len(reqs) - len(rows)


def merge_cards(vault, new_cards):
    """새로 뽑은 카드를 보관함에 합친다. 무엇이 어떻게 됐는지 돌려줘 화면에 알린다."""
    report = {"added": [], "updated": [], "kept": [], "excluded": []}
    fitting = sorted((c for c in new_cards if c["matches"]), key=rank, reverse=True)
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


def select_cards(new_cards, limit=5):
    """공고와 연결 근거가 있는 경험만 점수 순으로 남긴다.

    탈락한 경험은 돌려주지 않는다. 화면, 저장, 안내 어디에도 제목이나 개수를 남기지 않기 위해서다.
    """
    return sorted((c for c in new_cards if c["matches"]), key=rank, reverse=True)[:limit]


def select_cards(new_cards, limit=5):
    """공고와 연결 근거가 있는 경험만 점수 순으로 남긴다.

    탈락한 경험은 돌려주지 않는다. 화면, 저장, 안내 어디에도 제목이나 개수를 남기지 않기 위해서다.
    """
    return sorted((c for c in new_cards if c["matches"]), key=rank, reverse=True)[:limit]


SLOT_RULES = """problem=누구의 무엇이 문제였나(바뀌기 전 상태, 느려짐·오류 같은 증상, 어떻게 알았는지), role=내가 맡은 범위,
causes=왜 그런 문제가 생겼나, actions=내가 한 작업·확인(순서), decisions=무엇을 왜 골랐나(구성, 방식, 기술, 버린 대안),
results=손쓴 뒤 달라진 것과 확인 방법, collab=소통·문제 대응·AI를 쓰고 확인한 방식, lessons=배운 점과 돌아보며 든 생각"""


def skip(card, question):
    """넘어간 질문도 1번으로 센다."""
    card["qa"].append({"agent": question["agent"], "question": question["question"], "answer": "(넘어감)",
                       "feedback": "", "added": []})
    card["rev"] += 1


def review(card, question, answer):
    """답변에서 확인된 사실은 어느 칸의 것이든 반영한다. 통과·탈락 판정은 하지 않는다.

    작업했던 AI의 인터뷰 결과를 붙여 넣으면, AI가 한 일과 돌아본 생각은 코드가 먼저 갈라낸다.
    """
    answer = redact(answer)
    interview = parse_interview(answer) if INTERVIEW_MARK in answer else None
    mine, ai_lines, hindsight = interview or ([answer], [], [])
    system = f"""너의 일: 답변에서 확인된 사실을 카드 항목으로 정리한다. 질문한 것과 다른 내용을 답해도 사실이면 맞는 칸에 넣는다.
{SLOT_RULES}
한 내용은 한 칸에만 넣는다. 카드에 이미 있는 내용과 답변에 없는 내용은 넣지 않는다.
읽는 사람은 수십 장을 훑는다. 핵심만 짧게 줄이고, 한 칸에 최대 2줄만 더한다.
그때 하지 않았고 지금 생각한 것("지금 생각하면", "다음엔", "해 보진 않았지만")은 반드시 lessons에 "{HINDSIGHT_MARK} "로 시작해 넣는다. 한 일처럼 쓰지 않는다.
짧은 답(예: "96개 0.2초")은 질문의 뜻을 붙여 완전한 한 줄로 쓴다.
"잘 모르겠다" 같은 말, 대상이 드러나지 않는 막연한 말, 서비스에게 하는 요청이나 지시는 넣지 않는다.
AI가 주어인 일은 넣지 않는다. 답변에 근거 인용("...")과 날짜가 붙어 있으면 빼고 사실만 정리한다.
{PLAIN}
feedback: 답을 평가하지 말고, 더 적으면 좋은 것 한 가지를 쉬운 말 한 줄로 쓴다.
{GAEJOSIK}"""
    user = (f"[카드에 이미 있는 항목] {json.dumps({k: card.get(k, []) for k in SLOTS}, ensure_ascii=False)}\n"
            f"[질문] {question['question']}\n[답변] " + "\n".join(mine))
    res = llm.call("L7", system, user, schemas.Review) if mine else {"feedback": "", "add_items": []}
    # 숫자는 이번 질문·답변이나 카드에 이미 있던 것만 허용한다.
    numbers = set(re.findall(r"\d+", " ".join([answer, question["question"], card_text(card)])))
    added = []
    for item in res["add_items"]:
        key, line = item["slot"], item["text"]
        existing = {_norm(x) for k in SLOTS for x in card.get(k, [])}
        if set(re.findall(r"\d+", line)) <= numbers and _norm(line) not in existing:
            card.setdefault(key, []).append(line)
            added.append(f"{SLOTS[key]}: {line}")
    for line in hindsight:
        line = f"{HINDSIGHT_MARK} {line}"
        if line not in card.setdefault("lessons", []):
            card["lessons"].append(line)
            added.append(f"{SLOTS['lessons']}: {line}")
    for line in ai_lines:
        if line not in card.setdefault("ai_delegated", []):
            card["ai_delegated"].append(line)
    split_ai(card)
    card["qa"].append({"agent": question["agent"], "question": question["question"], "answer": answer,
                       "feedback": res["feedback"], "added": added})
    card["rev"] += 1


# ---------- (C) 포트폴리오 ----------
# 문장 길이는 PDF 글꼴 폭으로 잰다(portfolio_doc). 숫자는 카드에 있는 것만, 비율은 코드가 계산·검산한다.
BLOCK_KEYS = {"causes": "문제 원인", "process": "해결 과정", "results": "결과"}
NUM = re.compile(r"\d+(?:[.,]\d+)*")
PAIR = re.compile(r"(\d+(?:\.\d+)?)\s*([A-Za-z가-힣%]*)\s*(?:→|->|⇒)\s*(\d+(?:\.\d+)?)\s*([A-Za-z가-힣%]*)")
PERCENT = re.compile(r"(\d+(?:\.\d+)?)\s*%")
TIME_UNITS = ("ms", "초", "분", "시간", "일")
IDENT = re.compile(r"(?<![\w`])([A-Za-z_][\w.]*\(\)|[A-Za-z_][A-Za-z0-9]*(?:_[A-Za-z0-9]+)+|[a-z]{2,}[A-Z][a-z]\w*)(?![\w`(])")
BLOCK_RULES = f"""1. 카드에 있는 내용만 쓴다. 사실, 숫자, 고유명사를 새로 만들지 않는다. 카드에 없는 숫자는 쓰지 않는다.
2. 비율(%)은 직접 계산해 쓰지 않는다. 바뀐 숫자는 카드에 있는 그대로 "전 → 후" 모양으로 쓴다(비율은 프로그램이 계산해 붙인다). 카드에 비율이 적혀 있으면 옮겨도 된다(프로그램이 검산한다).
3. title(섹션 제목): 무엇을 어떻게 해서(How) 무엇이 달라졌는지(Result)를 한 줄로. 모양 예: "<한 방법>으로 <대상>의 <문제> 해결", "<한 방법>으로 <지표> <전> → <후> 개선". 카드에 결과가 없으면 How만 쓰고 결과를 지어내지 않는다.
4. causes(문제 원인): 무엇이 문제였고 왜 생겼는지. process(해결 과정): 사용자가 한 일을 순서대로, 한 일과 그렇게 한 이유나 방법을 한 문장에. results(결과): 손쓴 뒤 달라진 것과 확인한 방법.
5. 개수는 정하지 않는다. 카드에 있는 만큼 쓴다(보통 2~4개). 같은 말을 나눠 개수를 채우지 않고, 같은 일을 말하는 짧은 사실 둘은 한 문장으로 합친다.
6. 문장 길이: 한 항목은 한 문장, 한국어 65~110자. 짧으면 같은 일에 대해 카드에 있는 대상, 이유, 방법, 확인 방법을 더 가져와 붙인다. 카드에 없는 내용으로 늘리지 않는다.
7. 개조식으로 끝낸다(~함, ~확인, ~결정). 마침표와 번호는 붙이지 않는다.
8. 코드에 그대로 쓰는 식별자(함수, 설정 키, 테이블·컬럼 이름, 쿼리 구문)는 `백틱`으로 감싼다. 제품·기술 이름(Redis, FastAPI 등)은 감싸지 않는다.
9. [공고가 듣고 싶어 하는 관점]에 맞는 내용을 먼저 고른다. 카드에 없는 관점은 만들지 않는다.
10. "{HINDSIGHT_MARK}" 줄은 한 일이 아니므로 쓰지 않는다. AI가 한 일을 사용자가 한 일처럼 쓰지 않는다.
{PLAIN}"""


def numbers(text):
    return {n.replace(",", "") for n in NUM.findall(portfolio_doc.plain(text or ""))}


def _fmt_pct(p):
    p = abs(p)
    r = round(p) if p >= 1 else round(p, 1)
    return f"{r:g}", abs(p - r) >= 0.05  # (글자, 반올림했는가)


def check_ratio(line, add=False, fix=True):
    """'전 → 후' 숫자 쌍이 하나 있으면 비율을 계산한다. 적힌 비율이 1%p 넘게 다르면 고친다.

    돌려주는 값: (줄, 안내, 코드가 계산·검산한 숫자). add=True면 비율이 없을 때 붙인다.
    """
    pairs = [m for m in PAIR.finditer(line)
             if "%" not in m.group(2) + m.group(4) and float(m.group(1)) > 0
             and (not m.group(2) or m.group(4).startswith(m.group(2)))]
    if len(pairs) != 1:
        return line, [], set()
    m = pairs[0]
    a, b = float(m.group(1)), float(m.group(3))
    if a == b:
        return line, [], set()
    p = (b - a) / a * 100
    pct, rounded = _fmt_pct(p)
    unit = m.group(2) or m.group(4)
    word = "증가" if p > 0 else "단축" if unit.startswith(TIME_UNITS) else "감소"
    shown = [x for x in PERCENT.finditer(line) if x.end() <= m.start() or x.start() >= m.end()]
    base = f"{m.group(1)} → {m.group(3)}"
    if shown:
        given = shown[0]
        if abs(float(given.group(1)) - abs(p)) <= 1:
            return line, [], {given.group(1)}
        if not fix:
            return line, [f"비율이 맞지 않습니다: {given.group(1)}%가 아니라 약 {pct}%입니다({base} 기준)."], set()
        about = "약 " if rounded and not line[:given.start()].rstrip().endswith("약") else ""
        line = line[:given.start()] + f"{about}{pct}%" + line[given.end():]
        return line, [f"비율을 고쳤습니다: {given.group(1)}% → {pct}% ({base} 기준)."], {pct}
    if add:  # 바뀐 숫자 바로 뒤에 붙인다: "8초 → 2초(75% 단축)로", 줄 끝이면 "8초 → 2초 (75% 단축)"
        pos = m.end(3) + len(m.group(2) or m.group(4))
        gap = " " if pos == len(line) or line[pos].isspace() else ""
        return f"{line[:pos]}{gap}({'약 ' if rounded else ''}{pct}% {word}){line[pos:]}", [], {pct}
    return line, [], set()


def mark_code(text):
    """snake_case, camelCase, 함수() 모양은 인라인 코드로 감싼다. 이미 감싼 것은 그대로 둔다."""
    out = []
    for s, code in portfolio_doc.runs(text):
        out.append(f"`{s}`" if code else IDENT.sub(r"`\1`", s))
    return "".join(out)


def _clean(text):
    text = re.sub(r"^\s*([-*•◦·]|\d+[.)])\s+", "", text or "").strip().rstrip(" .")
    return mark_code(text)


def _facts(card):
    """포트폴리오에 쓸 수 있는 카드 내용. 돌아보며 한 생각은 뺀다."""
    content = {"제목": card["title"]}
    for k, label in SLOTS.items():
        lines = [x for x in card.get(k, []) if not x.startswith(HINDSIGHT_MARK)]
        if lines:
            content[label] = lines
    if card.get("ai_delegated"):
        content["AI가 한 일(사용자가 한 일로 쓰지 않음)"] = card["ai_delegated"]
    return content


def has_result(card):
    return any(not x.startswith(HINDSIGHT_MARK) for x in card.get("results", []))


def check_block(raw, card, fix=True):
    """모델이 쓴 섹션을 다듬고 문제를 찾는다. (섹션, 문제 목록, 안내).

    문제: 카드에 없는 숫자, 줄 폭 2/3 미만. fix=False(사람이 고친 글)면 비율을 고치지 않고 알리기만 한다.
    """
    allowed = numbers(card_text(card)) | numbers(card["title"])
    block = {"title": _clean(raw["title"]), "causes": [], "process": [], "results": []}
    problems, notes = [], []
    title, tnotes, ok = check_ratio(block["title"], fix=fix)
    block["title"], notes = title, notes + tnotes
    if bad := sorted(numbers(title) - allowed - ok):
        problems.append({"key": "title", "index": 0, "text": title, "issue": f"카드에 없는 숫자 {', '.join(bad)}"})
    for key, label in BLOCK_KEYS.items():
        if key == "results" and fix and not has_result(card):
            continue  # 카드에 결과가 없으면 결과를 쓰지 않는다.
        seen = set()
        for raw_line in raw.get(key, []):
            line = _clean(raw_line)
            if not line or _norm(line) in seen:
                continue
            seen.add(_norm(line))
            line, rnotes, ok = check_ratio(line, add=key == "results" and fix, fix=fix)
            notes += rnotes
            i = len(block[key])
            block[key].append(line)
            if bad := sorted(numbers(line) - allowed - ok):
                problems.append({"key": key, "index": i, "text": line, "issue": f"카드에 없는 숫자 {', '.join(bad)}"})
            elif portfolio_doc.is_short(line):
                problems.append({"key": key, "index": i, "text": line,
                                 "issue": f"짧음: 줄 폭의 {portfolio_doc.fill(line):.0%} (2/3 이상 필요)"})
    return block, problems, notes


def _finish(block, problems, notes, card):
    """다시 쓴 뒤에도 남은 문제. 숫자가 틀린 문장은 빼고, 짧은 문장은 두고 사용자에게 알린다."""
    drop = set()
    for p in problems:
        label = BLOCK_KEYS.get(p["key"], "제목")
        if p["issue"].startswith("카드에 없는 숫자"):
            if p["key"] == "title":
                block["title"] = _clean(card["title"])
                notes.append(f"제목에 {p['issue']}가 있어 카드 제목을 썼습니다.")
            else:
                drop.add((p["key"], p["index"]))
                notes.append(f"{label}: {p['issue']}가 있어 '{portfolio_doc.plain(p['text'])}' 문장을 뺐습니다. "
                             "맞는 숫자라면 카드에 적어 주세요.")
        else:
            notes.append(f"{label} {p['index'] + 1}번 문장이 짧습니다(줄 폭의 {portfolio_doc.fill(p['text']):.0%}). "
                         "카드에 이 일의 이유, 방법, 확인한 것을 더 적으면 길어집니다.")
    for key in BLOCK_KEYS:
        block[key] = [x for i, x in enumerate(block[key]) if (key, i) not in drop]
    if not has_result(card):
        notes.append("카드에 결과가 없어 결과 항목을 비웠습니다. 손쓴 뒤 달라진 점을 카드에 적으면 제목과 결과가 생깁니다.")
    for key, label in BLOCK_KEYS.items():
        if not block[key] and (key != "results" or has_result(card)):
            notes.append(f"{label}에 쓸 내용이 없습니다. 카드에 더 적어 주세요.")
    block["notes"] = notes
    return block


def make_block(card, reqs, decomposition):
    """카드 한 장 → 섹션 하나. 짧거나 숫자가 틀린 문장이 있으면 카드 사실만으로 한 번 다시 쓰게 한다."""
    ids = {m["req_id"] for m in card["matches"]}
    matched = [r["text"] for r in reqs if r["id"] in ids]
    angles = sorted({a for x in decomposition if x["req_id"] in ids for a in x.get("angles", [])})
    no_result = "" if has_result(card) else "\n[주의] 이 카드에는 결과가 없다. results는 빈 배열, 제목은 How만 쓴다."
    user = (f"[관련 요건] {matched}\n[공고가 듣고 싶어 하는 관점] {angles}\n"
            f"[카드] {json.dumps(_facts(card), ensure_ascii=False)}{no_result}")
    system = f"너의 일: 경험 카드 한 장으로 포트폴리오 섹션 하나를 쓴다: 제목, 문제 원인, 해결 과정, 결과.\n{BLOCK_RULES}"
    block, problems, notes = check_block(llm.call("L8", system, user, schemas.Block, model=llm.LARGE), card)
    if problems:
        fix_system = ("너의 일: 앞서 쓴 포트폴리오 섹션에서 [고칠 점]이 있는 항목만 고쳐 섹션 전체를 다시 낸다. "
                      "문제없는 항목은 글자 그대로 둔다. 카드에 사실이 없어 늘릴 수 없으면 그대로 두고, 숫자가 틀린 항목은 숫자를 뺀다.\n"
                      + BLOCK_RULES)
        todo = "\n".join(f"- {BLOCK_KEYS.get(p['key'], '제목')} {p['index'] + 1}번: {p['issue']} / \"{p['text']}\"" for p in problems)
        prev = {k: block[k] for k in ("title", *BLOCK_KEYS)}
        again = llm.call("L8b", fix_system, f"{user}\n\n[앞서 쓴 섹션] {json.dumps(prev, ensure_ascii=False)}\n[고칠 점]\n{todo}",
                         schemas.Block, model=llm.LARGE)
        block, problems, more = check_block(again, card)
        notes += more
    block = _finish(block, problems, notes, card)
    block["card_id"] = card["id"]
    block["architecture"] = list(card.get("architecture", []))
    return block


def recheck_block(block, card):
    """사람이 고친 섹션. 고치지 않고 확인할 점만 다시 알린다."""
    checked, problems, notes = check_block(block, card, fix=False)
    out = [f"{BLOCK_KEYS.get(p['key'], '제목')} {p['index'] + 1}번: {p['issue']}" for p in problems]
    return checked, out + notes


def make_proficiency(cards):
    """'~할 수 있습니다' 목록. 사용자가 직접 한 일을 적은 카드 줄을 근거로 인용한 것만 남긴다."""
    system = f"""너의 일: 경험 카드들을 근거로 포트폴리오 맨 앞의 'Proficiency'(할 수 있는 일) 목록을 쓴다.
1. 항목마다 카드에서 사용자가 직접 한 일을 적은 한 줄을 근거로 삼고, quote에 그 줄을 글자 그대로 옮긴다. 근거 줄이 없는 능력은 쓰지 않는다.
2. text는 "<기술이나 방법>으로 <무엇>을 <어떻게> 할 수 있습니다." 모양 한 문장. 카드에 있는 기술 이름과 행동만 쓴다. 숫자는 쓰지 않는다.
3. 서로 겹치지 않게 3~8개. 한 카드에서 최대 3개.
4. AI가 한 일과 "{HINDSIGHT_MARK}" 줄은 근거로 쓰지 않는다.
{PLAIN}"""
    user = "\n\n".join(f"[카드 {n}] {json.dumps(_facts(c), ensure_ascii=False)}" for n, c in enumerate(cards, 1))
    res = llm.call("L8p", system, user, schemas.Proficiency, model=llm.LARGE)
    return check_proficiency(res["items"], cards)


def check_proficiency(items, cards):
    pools = [_evidence(c)[1] for c in cards]
    allowed = set().union(*(numbers(card_text(c)) for c in cards)) if cards else set()
    out, seen = [], set()
    for it in items:
        text = _clean(it["text"])
        if not text.endswith("수 있습니다") or not _quoted(it["quote"], *pools):
            continue  # "~할 수 있습니다" 모양이 아니거나 근거가 카드에 없으면 뺀다.
        if numbers(text) - allowed or _norm(text) in seen:
            continue
        seen.add(_norm(text))
        out.append(text + ".")
    return out[:8]


def document(pf, images):
    """화면에서 정한 값으로 PDF·마크다운에 넣을 문서를 만든다. images: {"project" 또는 카드 id: bytes}."""
    return {"title": pf.get("title") or "포트폴리오", "proficiency": pf.get("proficiency", []),
            "project": pf.get("project", ""), "project_image": images.get("project"),
            "sections": [{**{k: b[k] for k in ("title", *BLOCK_KEYS)}, "image": images.get(b.get("card_id"))}
                         for b in pf.get("blocks", [])]}


# ---------- 두괄식 면접용 1분 대본 ----------
# 소리 내어 읽으면 1분 안팎인 길이(공백과 ** 표시를 뺀 글자 수). 한국어는 초당 4.5~6자 정도로 읽는다.
SCRIPT_MIN, SCRIPT_MAX = 260, 360
SCRIPT_GUIDE = "두 번 이상 소리 내어 읽으며 정말 내가 그랬는지, 경험을 증명하는 내용이 있는지 확인해 주세요."
BOLD = re.compile(r"\*\*(.+?)\*\*")
SCRIPT_RULES = f"""1. 두괄식: 첫 문장에서 결론(무엇을 해서 무엇이 달라졌는지)을 말한다. 카드에 결과가 없으면 무엇을 했는지를 결론으로 말한다. 그다음 문제 상황 → 원인 → 내가 한 일과 그렇게 한 이유 → 결과와 확인한 방법 순서로 잇는다.
2. 길이: 소리 내어 1분. 공백을 빼고 {SCRIPT_MIN + 20}~{SCRIPT_MAX - 20}자.
3. 구어체: 면접에서 말하듯 "~했습니다"로 끝나는 짧은 문장. 개조식, 목록, 제목, 인사말, 안내문을 넣지 않는다.
4. 카드에 사용자가 쓴 기술 용어(영어 포함)는 그대로 쓴다. 우리말로 억지로 바꾸지 않는다.
5. 외우기 쉽게 핵심 키워드 3~6개를 **볼드**로 감싼다(기술 이름, 바뀐 숫자, 판단의 이유).
6. [공고가 듣고 싶어 하는 관점]에 맞는 내용을 먼저, 더 길게 말한다. 카드에 없는 관점은 만들지 않는다.
7. 카드에 있는 사실과 숫자만 쓴다. 비율을 계산해 넣지 않는다.
8. "{HINDSIGHT_MARK}" 줄은 한 일이 아니므로 쓰지 않는다. AI가 한 일을 사용자가 한 일처럼 말하지 않는다.
{PLAIN}"""


def script_len(text):
    return len(re.sub(r"\s|\*\*", "", text or ""))


def _sentences(text):
    return [x for x in re.split(r"(?<=[.!?])\s+|\n+", text.strip()) if x.strip()]


def check_script(text, card):
    """(다듬은 대본, 문제 목록). 카드에 없는 숫자가 든 문장은 뺀다. 길이와 볼드는 문제로 알린다."""
    allowed = numbers(card_text(card)) | numbers(card["title"])
    kept, problems = [], []
    for s in _sentences(text):
        if bad := sorted(numbers(s) - allowed):
            problems.append(f"카드에 없는 숫자 {', '.join(bad)}가 든 문장을 뺐습니다")
            continue
        kept.append(s.strip())
    out = " ".join(kept)
    n = script_len(out)
    if n < SCRIPT_MIN:
        problems.append(f"짧음: {n}자 ({SCRIPT_MIN}~{SCRIPT_MAX}자 필요)")
    elif n > SCRIPT_MAX:
        problems.append(f"김: {n}자 ({SCRIPT_MIN}~{SCRIPT_MAX}자 필요)")
    if len(BOLD.findall(out)) < 2:
        problems.append("핵심 키워드 볼드가 2개보다 적음")
    return out, problems


def make_script(card, reqs, decomposition):
    """카드 한 장 → 1분 대본. 문제가 있으면 한 번 고쳐 쓰게 하고, 남은 문제는 notes로 알린다."""
    ids = {m["req_id"] for m in card["matches"]}
    matched = [r["text"] for r in reqs if r["id"] in ids]
    angles = sorted({a for x in decomposition if x["req_id"] in ids for a in x.get("angles", [])})
    user = (f"[관련 요건] {matched}\n[공고가 듣고 싶어 하는 관점] {angles}\n"
            f"[카드] {json.dumps(_facts(card), ensure_ascii=False)}")
    system = f"너의 일: 경험 카드 한 장으로 면접에서 말할 두괄식 1분 대본을 쓴다.\n{SCRIPT_RULES}"
    text, problems = check_script(llm.call("L10", system, user, schemas.Script, model=llm.LARGE)["text"], card)
    if problems:
        fix = ("너의 일: 앞서 쓴 1분 대본을 [고칠 점]에 맞게 고쳐 전체를 다시 낸다. 카드에 사실이 없으면 늘리지 말고 그대로 둔다.\n"
               + SCRIPT_RULES)
        todo = "\n".join(f"- {p}" for p in problems)
        again = llm.call("L10b", fix, f"{user}\n\n[앞서 쓴 대본] {text}\n[고칠 점]\n{todo}", schemas.Script, model=llm.LARGE)
        text, problems = check_script(again["text"], card)
    return {"card_id": card["id"], "rev": card["rev"], "text": text, "chars": script_len(text), "notes": problems}
