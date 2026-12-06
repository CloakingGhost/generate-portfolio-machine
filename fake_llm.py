"""가짜 AI 응답. FAKE_LLM=on 이면 llm.call이 모델 대신 이것을 부른다(키 없이 화면 흐름 확인, 시험용).

모든 내용은 지어낸 것이다. 실제 사람의 경험, 실제 공고, 샘플 문서의 내용이 아니다.
"""
import json
import re

REQS = ["Python으로 REST API를 설계하고 개발한 경험", "DB 쿼리와 캐시로 응답 속도를 개선한 경험",
        "동료와 코드 리뷰로 협업한 경험"]

# 마지막 경험은 공고와 상관없어 걸러져야 한다(탈락 확인용).
REJECTED_TITLE = "동아리 MT 장소 투표를 정리함"
EXPERIENCES = [
    {"title": "열람실 좌석 조회가 느린 문제를 캐시로 줄임",
     "problem": ["시험 기간에 좌석 현황 화면이 열리기까지 8초가 걸려 학생들이 새로고침을 반복함"],
     "role": ["좌석 조회 API와 캐시 구성을 혼자 맡음"],
     "causes": ["좌석 120개의 상태를 요청마다 DB에서 하나씩 조회함"],
     "actions": ["요청별 처리 시간을 로그로 남겨 느린 구간을 찾음", "열람실 단위로 좌석 상태를 한 번에 읽는 쿼리로 바꿈",
                 "Redis에 열람실별 좌석 상태를 30초 동안 저장함"],
     "decisions": ["Redis 캐시를 고름: 좌석 상태는 30초 늦어도 문제가 없고 DB 부하를 줄여야 했음"],
     "results": ["좌석 현황 화면 응답 시간 8초 → 2초"],
     "collab": ["관리자 화면 담당 팀원과 캐시 갱신 주기를 30초로 맞춤"],
     "lessons": [], "ai_delegated": ["AI가 쿼리 실행 계획을 설명함"],
     "architecture": ["학생 화면 → 좌석 API: 열람실 번호 전달", "좌석 API → Redis: 좌석 상태 조회"]},
    {"title": "예약 API의 중복 예약을 트랜잭션으로 막음",
     "problem": ["같은 좌석에 두 명이 동시에 예약되는 오류 신고가 하루 3건씩 들어옴"],
     "role": ["예약 API를 FastAPI로 설계하고 개발함"],
     "causes": ["빈 좌석 확인과 예약 저장이 따로 실행되어 사이에 다른 요청이 끼어듦"],
     "actions": ["동시에 요청 두 개를 보내는 시험으로 오류를 다시 만듦", "좌석 행을 잠그고 확인과 저장을 한 트랜잭션으로 묶음"],
     "decisions": ["행 잠금을 고름: 큐를 새로 두는 것보다 바꿀 곳이 적었음"],
     "results": ["중복 예약 신고 3건 → 0건"],
     "collab": ["코드 리뷰에서 팀원이 짚은 잠금 순서를 반영함"],
     "lessons": [], "ai_delegated": [], "architecture": ["학생 화면 → 예약 API: 좌석 번호 전달", "예약 API → DB: 좌석 행 잠금"]},
    {"title": "로그인 API 오류 응답을 하나로 맞춤",
     "problem": ["화면마다 로그인 실패 메시지가 달라 사용자 문의가 이어짐"],
     "role": ["로그인 API의 오류 응답 형식을 맡음"],
     "causes": [],
     "actions": ["오류 응답 형식을 코드와 메시지 두 칸으로 정리함", "화면 담당 팀원에게 형식 문서를 공유함"],
     "decisions": [],
     "results": [],
     "collab": ["화면 담당 팀원과 메시지 문구를 함께 고름"],
     "lessons": [], "ai_delegated": [], "architecture": []},
    {"title": REJECTED_TITLE,
     "problem": ["동아리 MT 장소를 정하는 데 의견이 갈림"], "role": ["총무로 투표를 맡음"], "causes": [],
     "actions": ["설문으로 장소 투표를 받음"], "decisions": [], "results": ["장소를 정함"], "collab": [],
     "lessons": [], "ai_delegated": [], "architecture": []},
]


def _after(label, text):
    m = re.search(re.escape(label) + r"\s*(.+)", text)
    return m.group(1) if m else ""


def _card_json(user):
    return json.loads(_after("[카드]", user).split("\n")[0])


def _lines(user, label):
    return re.findall(r"^\[" + re.escape(label) + r"\] (.+)$", user, re.M)


def _score(user):
    title = _after("[경험 카드]", user).split("\n")[0]
    reqs = re.findall(r"^(R\d+): ", user, re.M)
    own = _lines(user, "과정(내 행동)")
    scores = [{"req_id": r, "item_id": None, "score": 0, "quote": "", "reason": "근거 없음", "check": ""} for r in reqs]
    if "MT" not in title and own and scores:
        scores[0].update(score=3 if _lines(user, "선택과 이유") else 2, quote=own[0], reason="직접 한 일과 이유가 있음")
        if len(scores) > 1:
            scores[1].update(score=2, quote=own[-1], reason="직접 한 일이 있음")
    slots = {"문제 정의": "문제 상황", "판단 이유": "선택과 이유", "직접 행동": "과정(내 행동)", "결과 확인": "결과",
             "일하는 방식": "일하는 방식"}
    thinking = []
    for crit, label in slots.items():
        found = [] if "MT" in title else _lines(user, label)
        thinking.append({"criterion": crit, "level": 2 if found else 0, "quote": found[0] if found else "",
                         "missing": "" if found else "더 적으면 좋음"})
    return {"scores": scores, "thinking": thinking}


def _block(user):
    c = _card_json(user)
    why = c.get("선택과 이유", [""])[0]
    return {"title": c["제목"],
            "causes": [f"{p} 문제가 있었고 원인을 살펴보니 {x}" for p in c.get("문제 상황", [])[:1] for x in c.get("원인", [])],
            "process": [f"{x}, 이 방식을 고른 까닭은 {why.split(':')[-1].strip()}" if why else x for x in c.get("과정(내 행동)", [])],
            "results": [f"{x}로 달라진 것을 같은 조건에서 다시 실행해 확인함" for x in c.get("결과", [])]}


def _script(user):
    c = _card_json(user)
    lines = c.get("결과", []) + c.get("문제 상황", []) + c.get("원인", []) + c.get("과정(내 행동)", []) + c.get("선택과 이유", [])
    head = f"결론부터 말씀드리면, **{c['제목']}** 경험이 있습니다."
    text = head
    for i, x in enumerate(lines):
        sentence = (f" **{x}**" if i == 0 else f" {x}") + " 했습니다."
        if len(re.sub(r"\s|\*\*", "", text + sentence)) > 340:
            break
        text += sentence
    while len(re.sub(r"\s|\*\*", "", text)) < 280:
        text += " 그때 무엇을 왜 했는지 한 번 더 짚으며 직접 확인했습니다."
    return {"text": text}


def respond(task, system, user, schema):
    if task == "L1":
        return {"position": "신입 백엔드 개발자", "duties": ["예약 서비스 API 개발"], "eligibility": ["학력 무관"],
                "requirements": list(REQS), "preferred": ["Redis 사용 경험"], "unreadable_parts": []}
    if task == "L2a":
        return {"type": "수행", "actions": ["API를 설계함", "응답 속도를 잼"], "element_ids": [], "keywords": [],
                "core_terms": [], "angles": ["속도", "선택 이유"]}
    if task == "L2b":
        return {"reviews": [], "level1": "관련 개념을 앎", "level2": "직접 개발함", "level3": "판단 이유와 확인까지 있음",
                "gap_note": ""}
    if task == "L3":
        return {"org": "학교 팀 프로젝트", "topic": "열람실 좌석 예약 서비스", "mode": "team", "team_size": 4,
                "period_start": None, "period_end": None, "role": "백엔드 API"}
    if task == "L4":
        return {"experiences": [dict(x, source_quotes=[]) for x in json.loads(json.dumps(EXPERIENCES))]}
    if task == "L5":
        return _score(user)
    if task == "L6a":
        return {"agent": "senior", "req_id": "R1", "angle": "선택 이유", "follow_up": False, "why": "고른 이유를 들으려고요"}
    if task.startswith("L6b"):
        return {"question": "그 방법을 고르기 전에 어떤 다른 방법을 견줘 보셨어요?", "think_about": ["비용도 따졌나요"],
                "basis_quote": None}
    if task == "L7":
        card = json.loads(_after("[카드에 이미 있는 항목]", user).split("\n")[0])
        empty = [k for k in ("causes", "decisions", "results", "actions") if not card.get(k)]
        answer = _after("[답변]", user).strip()[:80]
        return {"feedback": "확인한 방법을 더 적으면 좋아요", "add_items": [{"slot": (empty or ["actions"])[0], "text": answer}]}
    if task in ("L8", "L8b"):
        return _block(user)
    if task == "L8p":
        cards = [json.loads(x) for x in re.findall(r"^\[카드 \d+\] (.+)$", user, re.M)]
        return {"items": [{"text": f"{c['과정(내 행동)'][0]} 같은 방법으로 비슷한 문제를 직접 풀 수 있습니다", "quote": c["과정(내 행동)"][0]}
                          for c in cards if c.get("과정(내 행동)")]}
    if task == "L9":
        return {"gist": "고른 이유를 알고 싶어요", "find_in_session": ["견준 방법"], "ask_user": ["왜 골랐는지"]}
    if task in ("L10", "L10b"):
        return _script(user)
    if task.startswith("L11"):
        n = len(json.loads(_after("[지금까지 면접]", user)))
        return {"question": f"{n + 1}번째로 여쭤볼게요. 포트폴리오에 쓴 일 중에 가장 고민이 많았던 선택은 뭐였고, 왜 그렇게 하셨어요?"}
    if task.startswith("L12"):
        answer = _after("[답]", user)
        return {"insufficient": len(answer) < 40, "reason": "이유가 짧아요"}
    if task == "L13":
        n = len(json.loads(_after("[면접 차례]", user)))
        return {"items": [{"intent": "선택의 이유를 스스로 설명할 수 있는지 보려는 질문이에요.",
                           "improve": "견준 다른 방법과 버린 까닭을 한 문장 더 말해 보세요."} for _ in range(n)]}
    raise KeyError(f"가짜 응답이 없는 작업: {task}")
