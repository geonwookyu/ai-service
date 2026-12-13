"""LLM 호출 한 곳으로 모으기. (담당: 백엔드 / 직접 작성)

규칙: LLM은 "문장"만 씁니다. 숫자는 예측 모델과 계산 코드가 만든 값만 넘겨 받아 인용합니다.
- 토큰 수, 비용, 걸린 시간을 llm_log 테이블에 기록합니다 (요청 1건당 비용 = 평가 A3).
- LLM 호출이 실패하거나 LLM_PROVIDER=demo 이면 None 을 돌려주고, 부르는 쪽이 정해진 문장 틀을 씁니다.
"""
import time

from app import config, db


def generate(system: str, user: str, purpose: str) -> str | None:
    if config.LLM_PROVIDER == "demo":
        return None

    start = time.time()
    try:
        from openai import OpenAI

        client = OpenAI(
            api_key=config.OPENAI_API_KEY or "not-needed-for-local",
            base_url=config.LLM_BASE_URL,
        )
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        # 모델마다 받는 옵션이 다름: 최신 GPT(5 이상)는 max_completion_tokens 만 받고 temperature 고정을 거부하기도 함
        # → 새 방식으로 먼저 부르고, 거부하면 옵션을 바꿔 다시 부름 (비용 폭주 방지를 위해 길이 제한은 항상 둠)
        attempts = [
            {"max_completion_tokens": 1500, "temperature": 0},
            {"max_completion_tokens": 1500},
            {"max_tokens": 500, "temperature": 0},
        ]
        resp, last_error = None, None
        for opts in attempts:
            try:
                resp = client.chat.completions.create(model=config.LLM_MODEL, messages=messages, **opts)
                break
            except Exception as e:  # 옵션 거부(400)면 다음 방식으로, 인증·연결 오류도 마지막에 함께 처리
                last_error = e
        if resp is None:
            raise last_error
        text = (resp.choices[0].message.content or "").strip() or None
        usage = resp.usage
        in_tok = getattr(usage, "prompt_tokens", 0) or 0
        out_tok = getattr(usage, "completion_tokens", 0) or 0
        cost = in_tok / 1000 * config.PRICE_INPUT_PER_1K_WON + out_tok / 1000 * config.PRICE_OUTPUT_PER_1K_WON
        db.log_llm(purpose=purpose, provider=config.LLM_PROVIDER, model=config.LLM_MODEL,
                   input_tokens=in_tok, output_tokens=out_tok, cost_won=round(cost, 3),
                   latency_ms=int((time.time() - start) * 1000), ok=1)
        return text
    except Exception as e:  # 오류 처리: 서비스는 멈추지 않고 정해진 문장 틀로 대체
        db.log_llm(purpose=purpose, provider=config.LLM_PROVIDER, model=config.LLM_MODEL,
                   input_tokens=0, output_tokens=0, cost_won=0,
                   latency_ms=int((time.time() - start) * 1000), ok=0)
        print(f"[LLM 오류] {e}")
        return None
