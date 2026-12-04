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


class Decomposed(BaseModel):  # L2: 분해만 한다. 점수는 없다.
    req_id: str
    criterion_ids: list[str]
    ncs_gap: bool
    gap_note: str | None


class Decomposition(BaseModel):
    items: list[Decomposed]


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
    results: list[str]
    lessons: list[str]
    ai_delegated: list[str]
    source_quotes: list[str]


class Experiences(BaseModel):
    experiences: list[Experience]


class Score(BaseModel):  # L5: 경험을 채점한다 (카드 한 장씩, 요건마다 한 줄)
    req_id: str
    criterion_id: str | None
    score: int
    quote: str
    reason: str


class Scores(BaseModel):
    scores: list[Score]


class Question(BaseModel):  # L6
    question: str
    basis_quote: str | None


class AddItem(BaseModel):
    slot: Literal["problem", "role", "causes", "actions", "results", "lessons"]
    text: str


class Review(BaseModel):  # L7: 답변에서 확인된 사실을 칸별로 정리
    needs_number: bool
    feedback: str
    add_items: list[AddItem]


class Block(BaseModel):  # L8
    title: str
    flow: list[str]
    causes: list[str]
    process: list[str]
    results: list[str]
