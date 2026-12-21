# 경험 정리 (신이비)

- 페이지 : https://generate-portfolio-machine-kbbgkmrf839jfgymzwg65c.streamlit.app/

채용 공고의 필수요건을 NCS(인공지능서비스구현, 생성형AI엔지니어링)와 연결하고, 내 경험을 네 관점(기획자, 선배 개발자, 수치 담당, 인사·대표)의 질문으로 구체화해 포트폴리오로 만드는 Streamlit 앱입니다.
평가는 기술의 난이도가 아니라 어떤 생각으로 했는지를 봅니다.

- AI 도구로 실행하려면: [AGENTS.md](AGENTS.md)를 읽게 하세요.
- 작업 규칙(브랜치, 커밋, worktree, PR): [CONTRIBUTING.md](CONTRIBUTING.md)
- 바뀐 점: [CHANGELOG.md](CHANGELOG.md)

## 준비물

- Python **3.13**
- OpenAI API 키 (저장소에 없습니다. 각자 준비하거나 안전한 방법으로 받습니다)

## mac에서 실행

```sh
git clone https://github.com/CloakingGhost/generate-portfolio-machine.git
cd generate-portfolio-machine
sh setup_mac.sh                                   # 가상환경, 라이브러리, .env, 점검, git hooks
open -e .env                                      # OPENAI_API_KEY= 뒤에 키를 넣고 저장 (상위 폴더 .env를 쓰면 생략)
.venv/bin/python -m streamlit run app.py
```

## Windows에서 실행 (PowerShell)

```powershell
git clone https://github.com/CloakingGhost/generate-portfolio-machine.git
cd generate-portfolio-machine
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
if (-not (Test-Path .env) -and -not (Test-Path ..\.env)) { Copy-Item .env.example .env }
notepad .env                                      # OPENAI_API_KEY= 뒤에 키를 넣고 저장 (상위 폴더 .env를 쓰면 생략)
git config core.hooksPath .githooks
.venv\Scripts\python -m streamlit run app.py
```

브라우저에서 `http://localhost:8501`이 열립니다. 종료는 터미널에서 Ctrl+C.

## 설치 점검

| OS | 명령 |
| --- | --- |
| mac | `.venv/bin/python tools/env_check.py` |
| Windows | `.venv\Scripts\python tools\env_check.py` |

`결과: 문제 없음`이면 정상입니다.

## 설정값 (.env 또는 Streamlit Secrets)

| 이름 | 뜻 |
| --- | --- |
| OPENAI_API_KEY | 필수 |
| BUDGET_USD | AI 비용 한도(서버가 다시 시작되면 0부터). 외부에 공개할 때는 이 값이 AI 비용 한도입니다 |
| MODEL_LARGE, MODEL_SMALL | 기본 gpt-6-luna |
| SHOW_NCS | off면 NCS 분석 화면 숨김 |

`.env`와 키는 커밋하거나 채팅에 붙여 넣지 않습니다.
