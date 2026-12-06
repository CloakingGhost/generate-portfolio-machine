"""시험용 지어낸 자료. 실제 사람의 경험이나 샘플 문서의 내용이 아니다."""
import io

from PIL import Image, ImageDraw


def picture(w=900, h=420):
    img = Image.new("RGB", (w, h), "white")
    d = ImageDraw.Draw(img)
    for i, x in enumerate((60, 360, 660)):
        d.rectangle([x, 160, x + 180, 260], outline="black", width=3)
        if i:
            d.line([x - 120, 210, x, 210], fill="black", width=3)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def card(**over):
    c = {
        "id": "c1", "title": "열람실 좌석 조회가 느린 문제를 캐시로 줄임",
        "problem": ["시험 기간에 열람실 좌석 현황 화면이 열리기까지 8초가 걸려 학생들이 새로고침을 반복함"],
        "role": ["좌석 조회 API와 캐시 구성을 혼자 맡음"],
        "causes": ["좌석 120개의 상태를 요청마다 DB에서 하나씩 조회함", "같은 열람실을 여러 명이 동시에 열어 같은 조회가 겹침"],
        "actions": ["느린 구간을 찾으려고 요청별 처리 시간을 로그로 남김", "열람실 단위로 좌석 상태를 한 번에 읽는 쿼리로 바꿈",
                    "Redis에 열람실별 좌석 상태를 30초 동안 저장함"],
        "decisions": ["Redis 캐시를 고름: 좌석 상태는 30초 늦어도 문제가 없고 DB 부하를 줄여야 했음"],
        "results": ["좌석 현황 화면 응답 시간 8초 → 2초", "시험 기간 동안 DB 연결 수 초과 오류가 다시 나지 않음"],
        "collab": ["관리자 화면 담당 팀원과 캐시 갱신 주기를 30초로 맞춤"],
        "lessons": ["(돌아보며) 처음부터 조회 횟수를 셌으면 더 빨리 찾았을 것"],
        "ai_delegated": ["AI가 쿼리 실행 계획을 설명함"],
        "architecture": ["학생 화면 → 좌석 API: 열람실 번호 전달", "좌석 API → Redis: 좌석 상태 조회", "Redis에 없으면 좌석 API → DB"],
        "source_quotes": [], "qa": [], "matches": [], "checks": [], "rev": 0, "edited": False,
    }
    c.update(over)
    return c


SECTION = {
    "title": "열람실 단위 조회와 `Redis` 캐시로 좌석 현황 응답 시간 8초 → 2초 단축",
    "causes": [
        "시험 기간에 좌석 현황 화면이 열리기까지 8초가 걸려 학생들이 새로고침을 반복하고 서버 부하가 더 커짐",
        "좌석 120개의 상태를 요청마다 DB에서 하나씩 조회하는 구조라 요청 하나에 쿼리가 좌석 수만큼 실행됨",
        "같은 열람실을 여러 명이 동시에 열면 똑같은 조회가 겹쳐 DB 연결 수 초과 오류가 반복해서 발생함",
    ],
    "process": [
        "느린 구간을 찾으려고 요청별 처리 시간을 로그로 남겨 좌석 상태 조회 구간이 대부분을 차지함을 확인",
        "열람실 단위로 좌석 상태를 한 번에 읽는 쿼리로 바꿔 요청 하나에 쿼리가 한 번만 실행되게 함",
        "좌석 상태는 30초 늦어도 문제가 없어 `seat_status:{room_id}` 키로 Redis에 30초 동안 저장하는 방식을 고름",
        "관리자 화면 담당 팀원과 캐시 갱신 주기를 30초로 맞추고 좌석 반납 시 캐시를 지우는 순서를 정함",
    ],
    "results": [
        "좌석 현황 화면 응답 시간 8초 → 2초 (75% 단축)",
        "시험 기간 동안 DB 연결 수 초과 오류가 다시 나지 않음을 운영 로그로 확인",
    ],
}


def doc(images=True, sections=3):
    pic = picture() if images else None
    secs = []
    for n in range(sections):
        s = dict(SECTION, image=pic if n == 1 else None)
        secs.append(s)
    return {
        "title": "포트폴리오",
        "proficiency": [
            "요청별 처리 시간을 기록해 느린 구간을 찾고 쿼리 구조를 바꿔 응답 시간을 줄일 수 있습니다",
            "데이터가 늦어도 되는 정도를 따져 Redis 캐시의 저장 시간과 지우는 시점을 정할 수 있습니다",
            "함께 쓰는 설정값을 다른 화면 담당자와 맞추고 바뀐 결과를 운영 로그로 확인할 수 있습니다",
        ],
        "project": "학교 열람실 좌석 예약 서비스 (팀 프로젝트)",
        "project_image": pic,
        "sections": secs,
    }
