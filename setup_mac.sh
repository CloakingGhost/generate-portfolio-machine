#!/bin/sh
# mac에서 처음 한 번, 그리고 requirements.txt가 바뀌었을 때: sh setup_mac.sh
# 가상환경을 만들고 라이브러리를 설치한 뒤 점검한다. 키 값은 읽거나 출력하지 않는다.
cd "$(dirname "$0")" || exit 1

if ! command -v python3.13 >/dev/null 2>&1; then
  echo "Python 3.13이 없습니다. python.org에서 3.13을 설치한 뒤 다시 실행하세요."
  exit 1
fi

[ -d .venv ] || python3.13 -m venv .venv || exit 1
.venv/bin/python -m pip install -r requirements.txt || exit 1

[ -f .env ] || cp .env.example .env
.venv/bin/python tools/env_check.py || exit 1

# 커밋·push 전 검사 켜기 (CONTRIBUTING.md)
git config core.hooksPath .githooks && echo "git hooks를 켰습니다."
command -v gitleaks >/dev/null 2>&1 || echo "gitleaks가 없습니다. push 전에 설치하세요: brew install gitleaks"

echo ""
if grep -q '^OPENAI_API_KEY=.' .env; then
  echo "준비 끝. 실행: .venv/bin/python -m streamlit run app.py"
else
  echo "남은 일: open -e .env 로 열어 OPENAI_API_KEY= 뒤에 키를 넣고 저장하세요."
  echo "그다음 실행: .venv/bin/python -m streamlit run app.py"
fi
