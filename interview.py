"""예상 면접의 진행 규칙. AI를 부르지 않는다(질문 문장과 '답이 부족한가' 판단만 agents가 AI로 만든다).

- 관점 에이전트 4개 중 2개를 무작위로 뽑고, 먼저 뽑힌 사람부터 묻는다.
- 두 사람 합계 최소 3번, 최대 5번. 두 사람 모두 최소 1번 묻는다.
- 답이 부족하면 같은 사람이 더 구체적으로 이어 묻는다(연달아 최대 MAX_STREAK번).
- 중도에 그만둘 수 있고, 그때까지 답한 것만 평가한다.
"""
import random

import agents

MIN_TURNS, MAX_TURNS = 3, 5
MAX_STREAK = 3  # 한 사람이 연달아 묻는 최대 횟수(처음 질문 + 이어 묻기 2번)


def pick_pair(rng=random):
    """[먼저 물을 사람, 다음 사람]."""
    return rng.sample(list(agents.AGENTS), 2)


def _streak(asked):
    n = 0
    for a in reversed(asked):
        if a != asked[-1]:
            break
        n += 1
    return n


def next_asker(pair, turns, follow_up=False):
    """다음에 물을 사람. None이면 면접이 끝난다.

    turns: 지금까지 답한 차례 [{"agent": ...}]. follow_up: 직전 답이 부족해 같은 사람이 더 물을 만한가.
    """
    asked = [t["agent"] for t in turns]
    if len(asked) >= MAX_TURNS:
        return None
    if not asked:
        return pair[0]
    last = asked[-1]
    other = pair[1] if last == pair[0] else pair[0]
    if not follow_up and all(a in asked for a in pair) and len(asked) >= MIN_TURNS:
        return None
    if other not in asked and MAX_TURNS - len(asked) <= 1:
        return other  # 마지막 한 번은 아직 묻지 않은 사람에게 준다.
    if follow_up and _streak(asked) < MAX_STREAK:
        return last
    return other


def new(rng=random):
    """면접 상태. current는 지금 답을 기다리는 질문."""
    return {"pair": pick_pair(rng), "turns": [], "current": None, "done": False, "feedback": None}


def answered(state):
    """평가할 차례: 답한 것만. 중도에 그만둔 질문은 넣지 않는다."""
    return [t for t in state["turns"] if t.get("answer", "").strip()]


def quit_(state):
    state["current"], state["done"] = None, True
