"""LLM 호출 한 곳. 성공한 응답은 data/cache에 저장해 같은 입력은 다시 과금하지 않는다."""
import base64
import hashlib
import json
import os
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

ROOT = Path(__file__).parent
# 키 파일은 복사하지 않고 상위 폴더의 .env를 그대로 읽는다. 앱 폴더에 .env가 있으면 그쪽이 먼저다.
load_dotenv(ROOT / ".env")
load_dotenv(ROOT.parent / ".env")

CACHE = ROOT / "data" / "cache"
# 프로토타입은 두 자리 모두 작은 모델. 당일 $60 크레딧을 받으면 .env의 MODEL_LARGE만 바꾼다.
LARGE = os.getenv("MODEL_LARGE", "gpt-6-luna")
SMALL = os.getenv("MODEL_SMALL", "gpt-6-luna")
# 100만 토큰당 (입력, 출력) 달러. plan/구현계획.md 4장 값.
PRICE = {"gpt-6-luna": (0.10, 0.50), "gpt-6.2-sol": (2.0, 10.0)}

COMMON = """너는 취업 준비자의 경험 정리를 돕는 서비스의 한 단계다.
- 반드시 지정된 JSON 형식으로만 답한다.
- 입력에 없는 사실, 숫자, 고유명사를 만들지 않는다. 모르면 빈 값으로 둔다.
- "인용" 필드에는 입력 원문의 구절을 글자 그대로 옮긴다. 고치거나 요약하지 않는다.
- 이메일, 전화번호, 실명, 키 같은 민감정보는 출력하지 않는다.
- 한국어로 쓴다.
"""


def call(task, system, user, schema, model=SMALL, images=()):
    """schema(pydantic)로 응답을 받아 dict로 돌려준다. images는 (mime, bytes) 목록."""
    if os.getenv("FAKE_LLM") == "on":  # 키 없이 화면 흐름을 확인할 때. 지어낸 응답이고 비용이 없다.
        import fake_llm
        return fake_llm.respond(task, system, user, schema)
    content = [{"type": "input_text", "text": user}]
    for mime, data in images:
        url = f"data:{mime};base64,{base64.b64encode(data).decode()}"
        content.append({"type": "input_image", "image_url": url})

    key = hashlib.sha256(json.dumps([model, system, content, schema.__name__]).encode()).hexdigest()[:24]
    path = CACHE / f"{task}_{key}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))["output"]

    limit = float(os.getenv("BUDGET_USD") or 0)  # 0이면 한도 없음. 팀원에게 열 때 설정한다.
    if limit and total_cost() >= limit:
        raise RuntimeError(f"설정한 비용 한도 ${limit}에 도달해 AI 호출을 멈췄습니다.")
    extra = {"reasoning": {"effort": "low"}} if "luna" in model else {}
    res = OpenAI().responses.parse(
        model=model,
        input=[{"role": "system", "content": COMMON + "\n" + system},
               {"role": "user", "content": content}],
        text_format=schema,
        **extra,
    )
    out = res.output_parsed.model_dump()
    pin, pout = PRICE.get(model, (0, 0))
    cost = (res.usage.input_tokens * pin + res.usage.output_tokens * pout) / 1_000_000
    CACHE.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"output": out, "model": model, "cost": cost,
                                "in": res.usage.input_tokens, "out": res.usage.output_tokens},
                               ensure_ascii=False), encoding="utf-8")
    return out


def total_cost():
    """지금까지 실제로 호출한 비용의 합(캐시 파일 기준 추정)."""
    return sum(json.loads(p.read_text(encoding="utf-8"))["cost"] for p in CACHE.glob("*.json"))
