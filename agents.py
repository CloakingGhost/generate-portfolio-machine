"""면접관 관점 에이전트. 진행자가 다음 질문자를 정하고, 관점마다 따로 묻는다.

기술력을 시험하지 않는다. 무슨 생각으로 어떻게 했는지를 떠올리게 한다.
같은 에이전트를 경험 카드(빈 부분 채우기)와 완성한 포트폴리오(예상 질문)에 함께 쓴다.
"""
import json

import llm
import schemas

# 억지 번역과 낯선 말을 막는다. 질문, 카드, 포트폴리오가 같이 쓴다.
PLAIN = "낯선 번역어를 만들지 않는다(예: '원시 집계'). 널리 쓰는 말이나 원래 용어를 그대로 쓰고, 어려우면 쉬운 말로 풀어 쓴다."

# 평가 가중치(합 100). 기술의 난이도가 아니라 '왜 그렇게 했는가'를 가장 크게 본다. 팀이 써 보고 조정한다.
WEIGHTS = {"문제 정의": 20, "판단 이유": 35, "직접 행동": 20, "결과 확인": 15, "일하는 방식": 10}

# name, wants(알고 싶은 것), rule(말투와 제약), criteria(이 사람이 채워 주는 평가 항목), guide(무엇을, 틀, 예시)
AGENTS = {
    "planner": {
        "name": "기획자",
        "wants": "문제를 어떻게 발견하고 정의했는지, 누구의 어떤 불편이었는지, 왜 생겼다고 봤는지(원인), 무엇을 알아봤는지, 자료는 어디서 얻었는지",
        "rule": "기술 용어를 모르는 사람처럼 쉬운 말로만 묻는다.",
        "criteria": ["문제 정의"],
        "guide": ("누가 어떤 불편을 겪었고, 그걸 어떻게 알았는지", "___가 ___ 때문에 불편했다. ___를 보고 알았다",
                  "알림을 받는 사람이 같은 알림을 두 번 받았다. 문의 글을 보고 알았다"),
    },
    "senior": {
        "name": "선배 개발자",
        "wants": "구성과 흐름(아키텍처, 파이프라인)을 어떻게 짰는지, 왜 그 방식과 기술을 골랐는지, 버린 대안, 막힌 곳을 어떻게 풀었는지",
        "rule": "정답이나 지식을 시험하지 않는다. 구성, 선택과 이유를 묻고 수치는 묻지 않는다.",
        "criteria": ["판단 이유", "직접 행동"],
        "guide": ("무엇을 어떤 흐름으로 만들었고, 왜 그 방법을 골랐는지", "___ → ___ 순서로 구성했다. ___ 대신 ___를 고른 이유는 ___",
                  "요청 → 보낸 기록 확인 → 발송 순서로 바꿨다. 큐를 새로 두는 대신 기록 표를 고른 건 가장 적게 바꿀 수 있어서"),
    },
    "number": {
        "name": "수치 담당",
        "wants": "그래서 얼마나인지: 비용, 시간, 횟수, 사용자 수, 바뀌기 전과 후의 크기, 무엇으로 쟀는지",
        "rule": "전과 후의 크기를 한 질문에 함께 묻는다. 크기와 측정만 묻는다.",
        "criteria": ["결과 확인"],
        "guide": ("바뀌기 전과 후의 크기와 확인한 방법. 대략 값 가능, 안 쟀으면 '안 잼'", "___가 ___ → ___. ___로 확인했다",
                  "알림 100건 중 중복 20건 → 0건. 같은 상황을 다시 만들어 세었다"),
    },
    "people": {
        "name": "인사·대표",
        "wants": "다른 사람이나 다른 역할과 어떻게 소통했는지, 문제가 생기면 어떻게 처리하는지, AI를 어떻게 쓰고 결과를 어떻게 확인하는지, 일하는 방식",
        "rule": "성격을 평가하는 말투를 쓰지 않는다. 반드시 (1) 다른 사람과의 소통 (2) 문제가 생겼을 때의 대응 (3) AI에게 맡긴 일과 직접 확인한 일, 셋 중 하나의 구체적인 장면을 묻는다. 기술의 구성과 수치는 묻지 않는다.",
        "criteria": ["일하는 방식"],
        "guide": ("그때 누구와 어떻게 맞췄는지, AI에게 무엇을 맡기고 무엇을 직접 확인했는지", "___ 상황에서 나는 ___ 했다. AI에게는 ___를 맡기고 ___는 직접 확인했다",
                  "디자이너와 의견이 달라 화면을 두 가지로 만들어 같이 비교했다. AI 초안은 직접 눌러 보고 확인했다"),
    },
}
# 인사·대표가 묻는 장면. 맡기면 기술 확인 질문으로 흐르므로 코드가 차례로 정한다.
SCENES = ["AI에게 무엇을 맡기고, 나온 것을 직접 어떻게 확인했는지",
          "다른 사람이나 다른 역할과 어떻게 설명하고 맞췄는지(함께한 사람이 있었는지부터 물어도 된다)",
          "문제가 생기거나 의견이 갈렸을 때 어떻게 했는지"]
HINDSIGHT = "그때 생각하지 못했다면 '지금 생각하면 ___' 라고 써도 돼요. 한 일이 아니라 돌아본 점으로 따로 적어요."

TONE = """면접처럼 몰아붙이지 않고, 함께 돌아보며 생각하게 돕는다. 질문은 하나만, 한 문장(길어도 두 문장), 80자 안팎의 쉬운 존댓말.
말하지 않은 사실, 하지 않은 일(예: 카드에 없는 배포)을 했다고 전제하지 않는다. 필요하면 그런 일이 있었는지부터 묻는다.
"(돌아보며)"로 시작하는 내용은 하지 않은 일이다. 한 것처럼 묻지 않고, 지금이라면 어떻게 할지로 묻는다.
이미 물었던 것은 답을 못 들었어도 다시 묻지 않는다.
"AI가 한 일"은 사용자가 한 일이 아니다. 사용자가 그 내용을 했거나 보았거나 기억한다고 전제하지 않는다. 필요하면 직접 확인한 적이 있는지부터 묻는다."""


def requirement_lines(reqs, decomposition):
    """질문의 기준이 되는 공고 요건과 그 요건에서 듣고 싶어 하는 관점."""
    by_req = {x["req_id"]: x for x in decomposition}
    lines = []
    for r in reqs:
        item = by_req.get(r["id"], {})
        if item.get("type") != "지원조건":
            lines.append(f"{r['id']}: {r['text']} (듣고 싶어 하는 관점: {', '.join(item.get('angles', [])) or '정해지지 않음'})")
    return "\n".join(lines)


def _history(card):
    return [{"누가": AGENTS.get(t.get("agent"), {}).get("name", "질문"), "질문": t["question"], "답": t["answer"]}
            for t in card["qa"]]


def _weakest(card, exclude=()):
    """코드가 고를 때: 가중치 대비 가장 비어 있고 덜 물어본 관점."""
    levels = {t["criterion"]: t["level"] for t in card.get("thinking", [])}
    asked = [t.get("agent") for t in card["qa"]]

    def gap(key):
        missing = sum(WEIGHTS[c] * (2 - levels.get(c, 0)) / 2 for c in AGENTS[key]["criteria"])
        return missing / (1 + asked.count(key))

    return max((k for k in AGENTS if k not in exclude), key=gap)


def route(card, reqs, decomposition, forced=None, missing=(), remaining=9):
    """진행자: 다음에 누가, 어느 요건의 어떤 관점으로 물을지 정한다. 질문 문장은 만들지 않는다."""
    people = "\n".join(f"- {k}: {a['name']}. {a['wants']}" for k, a in AGENTS.items())
    system = f"""너의 일: 면접관 네 사람의 진행자. 대화와 카드, 공고 요건을 보고 다음에 누가 무엇을 물을지만 정한다. 질문 문장은 쓰지 않는다.
{people}
1. 직전 답에 더 들어갈 거리(이유가 빠짐, 근거가 흐림, 크기를 말하지 않음)가 있으면 같은 사람이 이어서 묻거나, 그 답을 이어받아 다른 사람이 묻는다. 이때 follow_up은 true.
2. 그렇지 않으면 공고 요건이 듣고 싶어 하는 관점 중 카드에 아직 없는 것을 먼저 고른다.
3. req_id는 이 경험과 가장 관련 있는 요건 하나. 관련 있는 요건이 없으면 null.
4. 완성에 필요한데 빈 칸이 있으면 그것을 들을 수 있는 사람을 우선한다.
5. 이미 물었던 내용은 답을 못 들었어도 다시 묻게 하지 않는다. 카드에 없는 일을 요구하는 요건은 고르지 않는다.
6. angle은 이번에 들을 관점 한 낱말에서 몇 낱말(예: 비용, 속도, 권한 관리, 문제 발견, 소통).
7. why는 사용자에게 보여 줄 '이 질문을 하는 이유' 한 줄. 평가하는 말을 쓰지 않는다."""
    thinking = [{"항목": t["criterion"], "수준(0~2)": t["level"], "없는 것": t["missing"]} for t in card.get("thinking", [])]
    user = (f"[공고 요건]\n{requirement_lines(reqs, decomposition)}\n[카드] {_card(card)}\n"
            f"[평가에서 비어 있는 것] {json.dumps(thinking, ensure_ascii=False)}\n"
            f"[완성에 필요한데 빈 칸] {', '.join(missing) or '없음'}\n"
            f"[지금까지 대화] {json.dumps(_history(card), ensure_ascii=False)}")
    if forced:
        user += f"\n[지정] 사용자가 {forced}({AGENTS[forced]['name']})의 질문을 골랐다. agent는 반드시 {forced}."
    res = llm.call("L6a", system, user, schemas.Route)
    # 코드 검사: 사용자가 고른 사람이 우선.
    # 그 밖에는 같은 사람이 세 번 연달아 묻지 않고, 아직 안 물은 사람이 있으면 앞사람은 바로 이어 묻기만 할 수 있다.
    asked = [t.get("agent") for t in card["qa"]]
    pick = res["agent"]
    waiting = [k for k in AGENTS if k not in asked]
    returns_early = waiting and pick in asked and pick != asked[-1]
    if forced:
        res["agent"] = forced
    # 남은 횟수가 아직 안 물은 사람 수만큼이면, 네 관점을 모두 듣도록 그 사람들 차례로 한다.
    elif returns_early or asked[-2:] == [pick] * 2 or (pick not in waiting and len(waiting) >= remaining > 0):
        only_waiting = returns_early or len(waiting) >= remaining
        res["agent"] = _weakest(card, exclude=tuple(asked) if only_waiting and waiting else (pick,))
        res["follow_up"] = False
        res["angle"] = AGENTS[res["agent"]]["criteria"][0]
        res["why"] = f"{AGENTS[res['agent']]['name']} 관점의 이야기를 아직 못 들어서 여쭤봐요"
    last = card["qa"][-1] if card["qa"] else {}
    if not last.get("agent") or last["answer"] == "(넘어감)":
        res["follow_up"] = False  # 이어받을 답이 없다.
    if res["req_id"] not in {r["id"] for r in reqs}:
        res["req_id"] = None
    return res


def _card(card):
    keys = ("title", "problem", "role", "causes", "actions", "decisions", "results", "collab", "lessons")
    content = {k: card.get(k, []) for k in keys}
    content["AI가 한 일(사용자가 한 일이 아님)"] = card.get("ai_delegated", [])
    return json.dumps(content, ensure_ascii=False)


def _question(key, context):
    a = AGENTS[key]
    system = f"""너의 일: 너는 '{a['name']}' 관점의 면접관이다. 알고 싶은 것: {a['wants']}.
{a['rule']}
{TONE}
{PLAIN}
think_about: 답을 떠올리는 데 도움이 되는 다른 생각거리 2~3개를 짧은 질문으로 쓴다(예: 비용도 고려했나요, 사용자마다 권한이 달랐나요). 사실로 단정하지 않는다.
basis_quote에는 질문이 기대는 구절을 입력에서 그대로 옮기고, 없으면 null."""
    return llm.call(f"L6b_{key}", system, context, schemas.Question)


def ask(card, reqs, decomposition, forced=None, missing=(), remaining=9):
    plan = route(card, reqs, decomposition, forced, missing, remaining)
    req = next((r["text"] for r in reqs if r["id"] == plan["req_id"]), "없음")
    context = (f"[이번에 들을 관점] {plan['angle']}\n[관련 공고 요건] {req}\n"
               f"[직전 답을 이어서 묻기] {'예' if plan['follow_up'] else '아니오'}\n"
               f"[카드] {_card(card)}\n[지금까지 대화] {json.dumps(_history(card), ensure_ascii=False)}")
    if plan["agent"] == "people":
        scene = SCENES[sum(t.get("agent") == "people" for t in card["qa"]) % len(SCENES)]
        context += f"\n[이번에 물을 장면: 이것만 묻는다] {scene}"
        plan["angle"] = "일하는 방식"
    return {**plan, **_question(plan["agent"], context)}


def interview(block, reqs, decomposition):
    """완성한 포트폴리오 덩어리를 읽고, 관점마다 면접 예상 질문 하나씩."""
    text = json.dumps({k: block[k] for k in ("title", "causes", "process", "results")}, ensure_ascii=False)
    context = (f"[공고 요건]\n{requirement_lines(reqs, decomposition)}\n[지원자의 포트폴리오 한 덩어리] {text}\n"
               "이 덩어리를 읽고, 공고 요건에 비추어 면접에서 물을 질문 하나를 만든다. 문서에 이미 답이 있는 것은 묻지 않는다.")
    # 네 사람이 따로 만들면 같은 것을 묻는다. 차례로 만들며 앞사람의 질문을 알려 준다.
    out = []
    for key in AGENTS:
        said = " / ".join(x["question"] for x in out) or "없음"
        extra = f"\n[이번에 물을 장면: 이것만 묻는다] {SCENES[0]}" if key == "people" else ""
        out.append({"agent": key, **_question(key, f"{context}\n[다른 면접관이 이미 물은 것: 겹치지 않게] {said}{extra}")})
    return out


def handoff(card, question):
    """작업했던 AI 대화에 붙여 넣어 인터뷰를 받는 프롬프트. 사용자가 버튼을 눌렀을 때만 만든다.

    질문의 요지와 찾을 것만 AI가 쓰고, 진행 방법·민감정보·결과 형식은 코드가 고정한다.
    """
    agent = AGENTS[question["agent"]]
    system = f"""너의 일: 사용자가 면접 질문에 답하지 못해, 그 프로젝트를 함께 했던 AI에게 물어보려 한다. 인터뷰 재료를 만든다.
- gist: 이 질문이 알고 싶은 것을 처음 듣는 사람도 알 수 있게 1~2문장.
- find_in_session: 그때의 대화 기록에서 찾아 확인할 사실 2~4개(무슨 일이 있었나, 어떤 숫자나 파일을 봤나, 누가 했나).
- ask_user: 기록에는 없고 사용자 본인만 답할 수 있는 것 1~3개(왜 그랬는지, 무엇을 직접 확인했는지, 지금 생각).
- 질문이 AI가 한 일을 사용자가 한 것처럼 전제하면, 사용자가 그것을 맡겼는지, 직접 확인했는지를 묻는 것으로 바꾼다.
{PLAIN}"""
    user = (f"[질문] {question['question']}\n[묻는 사람] {agent['name']}: {agent['wants']}\n[관점] {question['angle']}\n"
            f"[카드] {_card(card)}")
    brief = llm.call("L9", system, user, schemas.Handoff)

    def bullets(lines, indent=""):
        return "\n".join(f"{indent}- {x}" for x in lines) or f"{indent}- (없음)"

    def nested(lines):
        return bullets(lines, "  ")

    return f"""너는 이 대화에서 나와 함께 작업한 AI야. 아래 질문에 내가 답할 수 있게 나를 인터뷰해 줘.
답을 대신 만들지 말고, 내가 기억을 떠올리게 도와줘.

## 받은 질문
- 질문: {question['question']}
- 묻는 사람의 관점: {agent['name']} ({question['angle']})
- 질문의 요지: {brief['gist']}

## 관련 경험
- 제목: {card['title']}
- 그때 내가 했던 말(대화에서 이 부분을 찾는 단서):
{nested(f'"{x}"' for x in card.get('source_quotes', []))}
- 네가 한 일로 정리돼 있는 것(내가 한 일이 아님):
{nested(card.get('ai_delegated', []))}

## 이 대화에서 네가 찾을 것
{bullets(brief['find_in_session'])}

## 내가 직접 답해야 하는 것
{bullets(brief['ask_user'])}

## 진행 방법
1. 먼저 "네가 찾을 것"을 이 대화 전체에서 찾아, 확인된 것만 3~6줄로 알려 줘. 그때 상황과 날짜를 붙이고, 내가 한 것과 네가 한 것을 나눠서.
2. 그다음 나에게 질문해. 한 번에 하나씩, 쉬운 말로. 번역한 말이나 낯선 용어 대신 대화에서 실제로 쓴 말을 쓰고, 어려운 말은 풀어 줘.
3. 몇 번 물을지는 내 답이 충분한지 보고 네가 정해. 충분하면 바로 정리하고, 내가 "그만"이라고 하면 거기서 정리해.
4. 답을 유도하거나 그럴듯하게 보태지 마. 내가 기억나지 않는다고 하면 "모름"으로 두고 넘어가.
5. 이 대화에 해당 내용이 없으면 없다고 말해. 지어내지 마. 내가 네 설명을 듣고 지금 이해한 것은 "지금 돌아보며 든 생각"에 넣어.

## 민감정보 (반드시 지켜)
- API 키, 토큰, 비밀번호, 주소 안의 비밀값, 계정 ID, 이메일, 전화번호, 실명(내 것과 남의 것)은 쓰지 마. 사람은 "팀원 A", "멘토"처럼 역할로 바꿔.
- 비공개 저장소 주소, 내부 문서 원문, 고객 데이터, 회사의 비공개 정보는 쓰지 마. 그 자리는 "[민감정보 제외]"로 바꿔.
- 보안 약점이나 아직 고치지 않은 취약점은 쓰지 마.
- 소스 코드는 붙이지 마(파일, 함수, 도구 이름은 괜찮아).

## 마지막 결과 형식
인터뷰가 끝나면 아래 모양을 **마크다운 코드 블록 하나**에 담아 줘. 내가 복사 버튼 한 번으로 가져갈 수 있게, 코드 블록 안에 다른 코드 블록은 넣지 마.
개조식 한 줄에 한 가지. 해당이 없으면 "(없음)".

```markdown
### 인터뷰 결과
#### 내가 한 일 (대화에서 확인)
- (내가 한 일) 근거: "내가 했던 말" (날짜)
#### 내가 인터뷰에서 답한 것
- 
#### 지금 돌아보며 든 생각
- 
#### AI가 한 일 (내 행동 아님)
- 
#### 확인하지 못한 것
- 
```"""


# ---------- 예상 면접 (포트폴리오 기준) ----------
SPOKEN = """실제 면접장에서 마주 보고 말로 묻듯 구어체 존댓말로 묻는다(예: "~하셨어요?", "~였나요?", "~말씀해 주실 수 있을까요?").
질문은 하나만, 한두 문장. 글로 쓴 문서 말투, 목록, 괄호 설명을 쓰지 않는다.
포트폴리오에 없는 일을 했다고 전제하지 않는다. 필요하면 그런 일이 있었는지부터 묻는다. 이미 물은 것은 다시 묻지 않는다."""


def portfolio_text(pf):
    """면접관이 읽을 포트폴리오. 화면에 보이는 문서와 같은 내용이다."""
    blocks = [{k: b[k] for k in ("title", "causes", "process", "results")} for b in pf.get("blocks", [])]
    return json.dumps({"project": pf.get("project", ""), "proficiency": pf.get("proficiency", []), "sections": blocks},
                      ensure_ascii=False)


def _mock_history(turns):
    return json.dumps([{"누가": AGENTS[t["agent"]]["name"], "질문": t["question"], "답": t.get("answer", "")}
                       for t in turns], ensure_ascii=False)


def mock_question(key, pf, reqs, decomposition, turns, follow_up=False):
    """예상 면접 질문 하나. follow_up이면 같은 사람이 직전 답을 더 구체적으로 묻는다."""
    a = AGENTS[key]
    if follow_up:
        task = "직전 질문에 대한 답이 네 관점에서 부족했다. 그 답에서 빠진 것을 더 구체적으로 이어 묻는다."
    else:
        task = ("네 관점에서 궁금한 것을 포트폴리오와 지금까지의 답에서 찾아 묻는다. "
                "공고가 듣고 싶어 하는 관점을 먼저 본다. 섹션 하나에만 갇히지 말고 필요하면 여러 섹션을 이어 묻는다.")
    if key == "people":
        task += f" 이번에 물을 장면: {SCENES[sum(t['agent'] == 'people' for t in turns) % len(SCENES)]}"
    system = f"""너의 일: 너는 '{a['name']}' 관점의 면접관이다. 알고 싶은 것: {a['wants']}.
{a['rule']}
{task}
{SPOKEN}
{PLAIN}"""
    user = (f"[공고 요건]\n{requirement_lines(reqs, decomposition)}\n[지원자의 포트폴리오] {portfolio_text(pf)}\n"
            f"[지금까지 면접] {_mock_history(turns)}")
    return llm.call(f"L11_{key}", system, user, schemas.MockQuestion)["question"]


def mock_judge(key, question, answer, pf):
    """같은 면접관이 이어서 더 물을 만큼 답이 부족한가. 묻는 횟수는 interview.next_asker가 정한다."""
    a = AGENTS[key]
    system = f"""너의 일: 너는 '{a['name']}' 관점의 면접관이다. 알고 싶은 것: {a['wants']}.
방금 들은 답이 네 관점에서 부족해 더 구체적으로 물어야 하는지만 정한다. 답이 옳은지 채점하지 않는다.
insufficient=true: 질문의 핵심(이유, 장면, 크기 등)이 빠졌거나 막연하다. reason은 무엇이 빠졌는지 한 줄."""
    user = f"[포트폴리오] {portfolio_text(pf)}\n[질문] {question}\n[답] {answer}"
    return llm.call(f"L12_{key}", system, user, schemas.MockJudge)


def mock_feedback(turns, pf, reqs, decomposition):
    """면접이 끝난 뒤 질문마다 질문 의도와 답변 보완점. 답한 차례만 받는다."""
    if not turns:
        return []
    system = f"""너의 일: 예상 면접의 질문마다 두 가지를 쓴다. 차례 수와 순서를 그대로 지킨다.
- intent: 이 면접관이 이 질문으로 알고 싶었던 것. 공고가 듣고 싶어 하는 관점과 이어서 한두 문장.
- improve: 답변에 더하면 좋은 것. 포트폴리오와 답에 있는 사실로 말할 수 있는 것을 먼저 짚고, 없는 사실은 지어내지 말고 "~를 떠올려 말해 보세요"처럼 쓴다. 한두 문장.
평가 점수나 합격·불합격 같은 말을 쓰지 않는다. 사용자에게 하는 말은 해요체로 쓴다.
{PLAIN}"""
    user = (f"[공고 요건]\n{requirement_lines(reqs, decomposition)}\n[포트폴리오] {portfolio_text(pf)}\n"
            f"[면접 차례] {_mock_history(turns)}")
    items = llm.call("L13", system, user, schemas.MockFeedback, model=llm.LARGE)["items"]
    blank = {"intent": "", "improve": ""}
    return [items[i] if i < len(items) else blank for i in range(len(turns))]  # 개수가 다르면 코드가 맞춘다.
