"""세 기능(공고 분석, 경험 질문기, 포트폴리오)의 프롬프트와 코드 검사.

LLM이 만들고, 코드가 검사하고(번호·인용·숫자 대조, 완성 판정), 사람이 화면에서 고친다.
요구사항 원문: plan/프롬프트/00_요구사항.md
"""
import json
import re
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed

import agents
import llm
import ncs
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
def extract_profile(experience, review_handoff=False):
    system = """너의 일: 경험 원문에서 프로젝트 기본정보를 뽑는다.
원문에 없는 값, "기록 없음", "No records"는 null. 추정이라고 표시된 내용은 값으로 쓰지 않는다. mode는 solo 또는 team.
role에는 사용자가 직접 했거나 설계·승인한 일만 요약한다. 기간은 YYYY.MM이며 날짜를 짐작하지 않는다."""
    user = f"[경험 원문]\n{experience}"
    if review_handoff:
        system += """\n원문을 그대로 카드에 담아도 되는지 모든 경험의 항목과 제목을 함께 검토한다.
safe_to_copy는 다음 조건이 모두 맞을 때만 true. 잘 모르겠으면 false.
- 실명, 연락처, 계정 ID, 키·비밀번호, 비공개 주소·내부 정보가 남아 있지 않다.
- 한 경험은 한 문제와 이어진 행동이다. 사용자가 직접 한 일과 AI나 팀원이 대신 한 일이 구분되었다.
- 직접 하지 않은 일·짐작한 결과·회고를 실제 행동이나 성과 칸에 담지 않았다.
- 양식 설명이나 지시문이 내용에 들어 있지 않고 각 항목을 짧은 원문 그대로 기록할 수 있다."""
        return llm.call("village_L3_handoff", system, user, schemas.HandoffProfile)
    return llm.call("L3", system, user, schemas.Profile)


# The first handoff prompt already asks for these exact fields, in order.
# Only skip L4 when every episode unambiguously follows that contract.
HANDOFF_FIELDS = {
    "문제 상황": "problem", "내 역할": "role", "원인": "causes", "과정": "actions",
    "선택과 이유": "decisions", "결과·확인": "results", "일하는 방식": "collab",
    "배운 점": "lessons", "AI가 한 일": "ai_delegated", "근거 발화": "source_quotes",
    "이어지는 경험": "related",
}
EPISODE_HEADING = re.compile(r"^###[ \t]+경험[ \t]*(\d+)[ \t]*[:：][ \t]*(.+?)[ \t]*$", re.M)
HANDOFF_FIELD = re.compile(r"^[-*][ \t]+(?:\*\*)?(" + "|".join(HANDOFF_FIELDS) + r")(?:\*\*)?[ \t]*[:：](?:\*\*)?[ \t]*")
EMPTY_FIELD = re.compile(r"[(\[ ]*(?:기록\s*없음|없음|모름|미기록|해당\s*없음)[)\] .]*", re.I)


def handoff_cards(text):
    headings = list(EPISODE_HEADING.finditer(text))
    if not 1 <= len(headings) <= 7 or text.count("### 경험") != len(headings):
        return None
    # The model also reviews names and attribution at the profile step.
    # Explicit personal identifiers should always take the regular redaction path.
    if re.search(r"(?<!\d)(?:01[016789][- .]?\d{3,4}[- .]?\d{4}|\d{6}[- ]?[1-8]\d{6})(?!\d)", text):
        return None
    preamble = text[:headings[0].start()].strip()
    if preamble:
        lines = [line.strip() for line in preamble.splitlines() if line.strip()]
        profile_line = r"[-*] (?:\*\*)?(소속|프로젝트 주제|개인 또는 팀|팀 인원|기간(?:\([^)]*\))?|내 담당)(?:\*\*)?[:：]"
        if lines[0] != "### 프로젝트 기본정보" or any(not re.match(profile_line, line) for line in lines[1:]):
            return None
    cards = []
    for i, heading in enumerate(headings):
        title = heading[2].strip(" *")
        if int(heading[1]) != i+1 or not title or len(title) > 80:
            return None
        fields = {}
        key = None
        end = headings[i+1].start() if i+1 < len(headings) else len(text)
        for raw in text[heading.end():end].splitlines():
            line = raw.strip()
            if not line:
                continue
            label = HANDOFF_FIELD.match(line)
            if label:
                key = HANDOFF_FIELDS[label[1]]
                if key in fields:
                    return None
                fields[key] = []
                line = line[label.end():].strip()
            elif not key or re.match(r"^(?:#|```|[-*]\s+[^:：]{1,25}[:：])", line):
                return None
            line = re.sub(r"^(?:[-*•]|\d+[.)])\s+", "", line).strip()
            if line and not EMPTY_FIELD.fullmatch(line):
                fields[key].append(line)
        if list(fields) != list(HANDOFF_FIELDS.values()):
            return None
        related = " ".join(fields.pop("related"))
        if related and not re.fullmatch(r"(?:경험|번|및|[0-9 ,·/])+[.]?", related):
            return None
        quotes = fields.pop("source_quotes")
        if any(len(lines) > 4 or any(len(line) > 200 for line in lines) for lines in fields.values()):
            return None
        if not fields["problem"] or not fields["actions"]:
            return None
        # User quotes sometimes include a date outside the quotes. Keep only
        # the literal quoted passage. Ambiguous quote formats go through L4.
        source_quotes = []
        for line in quotes:
            pieces = re.findall(r'"([^"\n]+)"|“([^”\n]+)”', line)
            if not pieces:
                return None
            source_quotes.extend(a or b for a, b in pieces)
        if not 2 <= len(source_quotes) <= 4:
            return None
        cards.append(dict(fields, title=title, source_quotes=source_quotes))
    return cards


def extract_experiences(experience, profile, reviewed_cards=None):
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
- source_quotes: 이 줄기의 근거가 되는 원문 구절 2~4개를 글자 그대로 옮긴다.
- title은 "무엇이 문제였고 무엇을 했는지" 30자 안팎. 줄기는 중요한 것부터 최대 7개.
{PLAIN}
{GAEJOSIK}"""
    user = f"[프로젝트 기본정보]\n{json.dumps(profile, ensure_ascii=False)}\n\n[경험 원문]\n{experience}"
    cards = reviewed_cards
    if cards is None:
        cards = llm.call("L4", system, user, schemas.Experiences, model=llm.LARGE)["experiences"]
    for c in cards:
        c["source_quotes"] = [q for q in c["source_quotes"] if _norm(q) in _norm(experience)]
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


def score_cards(cards, reqs, decomposition, on_scored=None):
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
        pending = {pool.submit(one, card): i for i, card in enumerate(cards)}
        results = [None] * len(cards)
        for done, future in enumerate(as_completed(pending), 1):
            results[pending[future]] = future.result()
            if on_scored:
                on_scored(done, len(cards))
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
def make_block(card, reqs, decomposition):
    system = f"""너의 일: 경험 카드 한 장을 포트폴리오 한 덩어리로 만든다: 제목, 그림 단계, 원인 3, 과정 3, 결과 3.
1. 카드에 있는 내용만 쓴다. 사실, 숫자, 고유명사를 새로 만들지 않는다.
2. 원인·과정·결과가 3개보다 적으면 있는 만큼만 쓴다. 같은 말을 나눠 채우지 않는다.
3. flow는 그림에 쓸 단계 이름 3~5개. 첫 칸은 문제 상황, 마지막 칸은 해결된 상태. 한 칸 15자 안팎.
4. 제목은 무엇을 해서 무엇이 달라졌는지 40자 이내.
5. 읽는 사람은 수십 장을 훑는다. 핵심 설명만 쓴다.
6. 과정(process)은 "무엇을 함 — 그렇게 한 이유" 모양으로 쓴다. 이유가 카드에 없으면 한 일만 쓴다.
7. [공고가 듣고 싶어 하는 관점]에 맞는 내용을 먼저 고른다. 카드에 없는 관점은 만들지 않는다.
8. "{HINDSIGHT_MARK}"로 시작하는 줄은 한 일이 아니므로 원인·과정·결과에 쓰지 않는다.
9. AI가 한 일을 사용자가 한 일처럼 쓰지 않는다.
{PLAIN}
{GAEJOSIK}"""
    ids = {m["req_id"] for m in card["matches"]}
    matched = [r["text"] for r in reqs if r["id"] in ids]
    angles = sorted({a for x in decomposition if x["req_id"] in ids for a in x.get("angles", [])})
    content = {"title": card["title"], **{k: card.get(k, []) for k in SLOTS}}
    user = f"[관련 요건] {matched}\n[공고가 듣고 싶어 하는 관점] {angles}\n[카드] {json.dumps(content, ensure_ascii=False)}"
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
