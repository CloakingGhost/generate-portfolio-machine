# AI 도구용 안내 (Claude Code, Codex, Cursor 등)

이 파일만 읽고 프로젝트를 설치, 실행, 확인할 수 있게 적었다. 사람용 설명은 `README.md`, 작업 규칙은 `CONTRIBUTING.md`.

## 프로젝트

- Python 3.13 + Streamlit. 진입점은 저장소 루트의 `app.py`. `python app.py`가 아니라 `python -m streamlit run app.py`.
- 데이터는 SQLite(`data/app.db`, 자동 생성). AI는 OpenAI API.
- 별도의 빌드, DB 서버, Node 설치가 필요 없다.

## 하지 말 것

- `.env`를 읽거나 출력하지 않는다. 있는지 확인할 때도 값은 보지 않는다. 키는 사용자가 직접 넣는다.
- `main`에 커밋하거나 push하지 않는다. push는 사용자가 요청할 때만 한다.
- `data/*.db`, `data/cache/`, `data/demo/`, `.streamlit/`를 커밋하지 않는다.

## 설치 (처음 한 번, requirements.txt가 바뀌었을 때)

mac / Linux (저장소 루트에서):

```sh
python3.13 --version
sh setup_mac.sh
```

Windows (PowerShell, 저장소 루트에서):

```powershell
py -3.13 --version
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
if (-not (Test-Path .env) -and -not (Test-Path ..\.env)) { Copy-Item .env.example .env }
git config core.hooksPath .githooks
```

## 설치 확인

| OS | 명령 |
| --- | --- |
| mac / Linux | `.venv/bin/python tools/env_check.py` |
| Windows | `.venv\Scripts\python tools\env_check.py` |

종료 코드 0이면 통과. `OPENAI_API_KEY` 값이 들어 있는지는 검사하지 않는다. 비어 있으면 사용자에게 `.env`에 직접 넣어 달라고 한다.

## 실행

| OS | 명령 |
| --- | --- |
| mac / Linux | `.venv/bin/python -m streamlit run app.py --server.headless true --server.port 8501` |
| Windows | `.venv\Scripts\python -m streamlit run app.py --server.headless true --server.port 8501` |

- 서버는 끝나지 않는 프로세스다. 백그라운드로 실행한다.
- 확인: `curl -s http://localhost:8501/_stcore/health` 의 응답이 `ok`.
- 화면: `http://localhost:8501`
- 8501이 사용 중이면 `--server.port 8502`.
- 종료: 실행한 프로세스를 멈춘다(터미널이면 Ctrl+C).
- 키 없이 화면 흐름만 볼 때: 환경변수 `FAKE_LLM=on`을 주고 실행한다. AI 대신 지어낸 응답(`fake_llm.py`)이 나오고 비용이 없다. 공고는 아무 캡처 이미지나 올리면 된다.

## 자주 나는 문제

| 증상 | 원인과 해결 |
| --- | --- |
| `python3.13: command not found` | Python 3.13 설치 필요(python.org) |
| `No module named streamlit` | 가상환경의 python을 쓰지 않았다. 위 표의 `.venv` 경로를 쓴다 |
| 로그인은 되는데 공고 읽기가 실패 | `.env`의 `OPENAI_API_KEY`가 비었거나 잘못됨. 사용자가 고친다 |
| 잡코리아 링크를 못 읽음 | 공고 화면을 캡처해 이미지로 올린다 |

## 시험

`tests/` 폴더가 있으면 AI 호출 없이(비용 없이) 돌아간다.

```sh
.venv/bin/python -m unittest discover -s tests          # mac / Linux
.venv\Scripts\python -m unittest discover -s tests      # Windows
```
