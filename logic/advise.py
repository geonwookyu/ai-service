"""구매 수량 계산 (계산 규칙 = 코드). LLM은 여기서 숫자를 만들지 않습니다.

담당: (미정)   코드 출처: 직접 작성

입력: 예측 결과(ml.predict), 현재 재고, 주간 사용량
출력: 구매 수량(kg), 예상 비용(원), 이유 목록, 신뢰도
규칙 값(보관 한도, 상승 기준 등)은 logic/rules.yaml 에서 바꿉니다.

지금 들어 있는 규칙은 "예시"입니다. 담당자가 팀과 상의해서 고치세요.
"""
from pathlib import Path

import yaml

RULES_PATH = Path(__file__).resolve().parent / "rules.yaml"


def load_rules() -> dict:
    with open(RULES_PATH, encoding="utf-8") as f:
        return yaml.safe_load(f)


def calc_quantity(prediction: dict, stock_kg: float, weekly_usage_kg: float, rules: dict | None = None) -> dict:
    r = rules or load_rules()
    daily = weekly_usage_kg / 7
    max_stock_kg = daily * r["max_stock_days"]          # 보관 한도 (며칠분까지 보관 가능한가)
    price_now = prediction["current_price"]
    rise_pct = (prediction["pred"] - price_now) / price_now * 100
    reasons = []

    # 1) 기본: 이번 주 쓸 만큼은 채운다
    need_kg = max(0.0, weekly_usage_kg - stock_kg)
    reasons.append(f"이번 주 사용량 {weekly_usage_kg:,.0f}kg, 현재 재고 {stock_kg:,.0f}kg")

    # 2) 오를 것으로 예측되면 보관 한도 안에서 미리 더 산다
    if rise_pct >= r["rise_threshold_pct"]:
        target_kg = min(max_stock_kg, weekly_usage_kg + daily * r["extra_days_when_rise"])
        need_kg = max(need_kg, target_kg - stock_kg)
        reasons.append(f"7일 뒤 {rise_pct:.1f}% 상승 예측 (기준 {r['rise_threshold_pct']}% 이상) → 미리 구매")
    elif rise_pct <= -r["rise_threshold_pct"]:
        reasons.append(f"7일 뒤 {abs(rise_pct):.1f}% 하락 예측 → 필요한 만큼만 구매")

    # 3) 보관 한도를 넘지 않게 자르기
    room_kg = max(0.0, max_stock_kg - stock_kg)
    if need_kg > room_kg:
        reasons.append(f"보관 한도 {r['max_stock_days']}일분({max_stock_kg:,.0f}kg)을 넘지 않도록 조정")
        need_kg = room_kg

    qty_kg = round(need_kg, 0)
    cost_won = round(qty_kg * price_now, 0)

    # 신뢰도: 예측 범위가 넓을수록 낮음 (예시 기준)
    spread_pct = (prediction["high"] - prediction["low"]) / prediction["pred"] * 100
    confidence = "high" if spread_pct < 10 else "medium" if spread_pct < 20 else "low"

    return {
        "qty_kg": qty_kg,
        "cost_won": cost_won,
        "rise_pct": round(rise_pct, 1),
        "reasons": reasons,
        "confidence": confidence,
    }


if __name__ == "__main__":
    from ml.predict import predict

    print(calc_quantity(predict("2025-11-03"), stock_kg=2000, weekly_usage_kg=7000))
