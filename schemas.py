"""LLM 출력 형식. strict 구조화 출력이라 모든 칸이 필수이고 비면 빈 값이나 None이다."""
from typing import Literal

from pydantic import BaseModel


class Job(BaseModel):  # L1
    position: str
    duties: list[str]
    eligibility: list[str]
    requirements: list[str]
    preferred: list[str]
    unreadable_parts: list[str]


class Candidates(BaseModel):  # L2a: 요건 하나를 행동으로 풀고 살펴볼 곳을 고른다
    type: Literal["수행", "도구", "지식", "태도", "지원조건"]
    actions: list[str]
    element_ids: list[str]
    keywords: list[str]
    core_terms: list[str]
    angles: list[str]  # 이 요건을 낸 회사가 듣고 싶어 하는 관점(비용, 속도, 권한 관리 등)


class LinkReview(BaseModel):  # 반박(objection)을 먼저 쓰고 남길지 정한다
    item_id: str
    objection: str
    keep: bool
    grade: Literal["직접", "부분", "인접"]


class Verified(BaseModel):  # L2b: 탈락 검증과 채점 기준
    reviews: list[LinkReview]
    level1: str
    level2: str
    level3: str
    gap_note: str


class Profile(BaseModel):  # L3
    org: str | None
    topic: str | None
    mode: str | None
    team_size: int | None
    period_start: str | None
    period_end: str | None
    role: str | None


class Experience(BaseModel):  # L4: 경험 줄기 하나
    title: str
    problem: list[str]
    role: list[str]
    causes: list[str]
    actions: list[str]
    decisions: list[str]
    results: list[str]
    collab: list[str]
    lessons: list[str]
    ai_delegated: list[str]
    architecture: list[str]  # 그림을 그릴 때 참고할 구성 요소와 데이터 흐름
    source_quotes: list[str]


class Experiences(BaseModel):
    experiences: list[Experience]


class Score(BaseModel):  # L5: 경험을 채점한다 (카드 한 장씩, 요건마다 한 줄)
    req_id: str
    item_id: str | None
    score: int
    quote: str
    reason: str
    check: str


class Thinking(BaseModel):  # L5: 어떤 생각으로 했는가. 점수는 코드가 가중치로 계산한다
    criterion: Literal["문제 정의", "판단 이유", "직접 행동", "결과 확인", "일하는 방식"]
    level: int
    quote: str
    missing: str


class Scores(BaseModel):
    scores: list[Score]
    thinking: list[Thinking]


class Route(BaseModel):  # L6a: 진행자
    agent: Literal["planner", "senior", "number", "people"]
    req_id: str | None
    angle: str
    follow_up: bool
    why: str


class Question(BaseModel):  # L6b: 관점 에이전트
    question: str
    think_about: list[str]
    basis_quote: str | None


class AddItem(BaseModel):
    slot: Literal["problem", "role", "causes", "actions", "decisions", "results", "collab", "lessons"]
    text: str


class Review(BaseModel):  # L7: 답변에서 확인된 사실을 칸별로 정리
    feedback: str
    add_items: list[AddItem]


class Handoff(BaseModel):  # L9: 작업했던 AI에게 넘길 인터뷰의 재료
    gist: str
    find_in_session: list[str]
    ask_user: list[str]


class Block(BaseModel):  # L8: 포트폴리오 섹션 하나. 그림은 사용자가 직접 그려 올린다.
    title: str
    causes: list[str]
    process: list[str]
    results: list[str]


class Skill(BaseModel):
    text: str   # "~할 수 있습니다"
    quote: str  # 근거가 된 카드의 한 줄 그대로


class Proficiency(BaseModel):  # L8p
    items: list[Skill]


class Script(BaseModel):  # L10: 두괄식 면접용 1분 대본. 핵심 키워드는 **볼드**
    text: str


class MockQuestion(BaseModel):  # L11: 예상 면접 질문 하나 (구어체)
    question: str


class MockJudge(BaseModel):  # L12: 같은 면접관이 더 파고들지
    insufficient: bool
    reason: str


class MockReview(BaseModel):
    intent: str   # 이 질문으로 알고 싶었던 것
    improve: str  # 답변에 더하면 좋은 것


class MockFeedback(BaseModel):  # L13: 면접이 끝난 뒤 질문마다
    items: list[MockReview]
