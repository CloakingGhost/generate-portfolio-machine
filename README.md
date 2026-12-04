# 경험 정리 프로토타입

채용 공고를 NCS 수행준거로 분해하고, 내 경험을 채점·질문으로 보완해 포트폴리오로 만드는 Streamlit 앱입니다.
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
| SHOW_NCS | off면 NCS 분해 화면 숨김 |
