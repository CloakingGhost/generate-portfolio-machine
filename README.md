# 경험 정리 프로토타입

채용 공고의 필수요건을 NCS(인공지능서비스구현, 생성형AI엔지니어링)와 연결하고, 내 경험을 네 관점(기획자, 선배 개발자, 수치 담당, 인사·대표)의 질문으로 구체화해 포트폴리오로 만드는 Streamlit 앱입니다.
평가는 기술의 난이도가 아니라 어떤 생각으로 했는지를 봅니다. 질문 로직은 `agents.py`에 있습니다.
정상 흐름 위주라 예외 처리는 최소입니다.

## 로컬 실행

    .venv\Scripts\python -m streamlit run app.py

키는 .env의 OPENAI_API_KEY를 읽습니다.

## 설정값 (.env 또는 Streamlit Secrets)

| 이름 | 뜻 |
| --- | --- |
| OPENAI_API_KEY | 필수 |
| APP_CODE | 초대 코드. 배포할 때 필수 |
| BUDGET_USD | AI 비용 한도(서버가 다시 시작되면 0부터) |
| MODEL_LARGE, MODEL_SMALL | 기본 gpt-6-luna |
| SHOW_NCS | off면 NCS 분석 화면 숨김 |
