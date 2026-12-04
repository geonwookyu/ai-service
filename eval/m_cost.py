"""평가: 구매 총비용 비교 (평가 기준 A3 효과 증명). (담당: 팀장 / 예시 작성: 백엔드)

과거 기간을 "매주 월요일에 구매 결정"한다고 보고 두 방식을 비교합니다.
  - 기준선 (지금 방식): 매주 이번 주 사용량만큼 그날 가격으로 구매
  - 우리 방식: logic/advise.py 의 제안대로 구매 (예측 + 재고 + 보관 한도)
총비용 = 구매비 + 보관비 + 부족분 긴급 구매 추가비
비용 단가는 logic/rules.yaml 의 값을 씁니다 (예시 값 → 팀에서 확정).

주의: 연습용 가짜 데이터로 돌리면 결과도 연습용입니다. 제출 전 진짜 데이터로 다시 돌리세요.
실행: python -m eval.m_cost
"""
import pandas as pd

from data import prices
from logic.advise import calc_quantity, load_rules
from ml.predict import predict

WEEKLY_USAGE_KG = 7000   # 공장의 주간 사용량 (예시)


def price_on(df: pd.DataFrame, day: pd.Timestamp) -> float:
    """그날 또는 그 직전 거래일 가격."""
    return float(df.loc[df["date"] <= day, "price"].iloc[-1])


def run(start: str, end: str) -> pd.DataFrame:
    rules = load_rules()
    hold = rules["holding_cost_won_per_kg_day"]
    premium = 1 + rules["shortage_premium_pct"] / 100
    df = prices.load()
    mondays = pd.date_range(start, end, freq="W-MON")

    rows = []
    for name in ["기준선: 매주 같은 양", "우리 방식: 예측 기반 제안"]:
        stock = 0.0
        buy = holding = shortage_cost = 0.0
        shortages = 0
        for d in mondays[:-1]:
            p_now = price_on(df, d)
            if name.startswith("기준선"):
                qty = max(0.0, WEEKLY_USAGE_KG - stock)
            else:
                qty = calc_quantity(predict(d.strftime("%Y-%m-%d")), stock, WEEKLY_USAGE_KG, rules)["qty_kg"]
            buy += qty * p_now
            start_stock = stock + qty
            end_stock = start_stock - WEEKLY_USAGE_KG
            if end_stock < 0:  # 모자라면 다음 주 가격에 웃돈을 주고 급히 구매
                shortages += 1
                shortage_cost += -end_stock * price_on(df, d + pd.Timedelta(days=7)) * premium
                end_stock = 0.0
            holding += (start_stock + end_stock) / 2 * 7 * hold  # 한 주 평균 재고 × 7일 × 보관 단가
            stock = end_stock
        rows.append({"방법": name, "구매비(원)": round(buy), "보관비(원)": round(holding),
                     "긴급구매비(원)": round(shortage_cost), "부족 횟수": shortages,
                     "총비용(원)": round(buy + holding + shortage_cost)})
    return pd.DataFrame(rows)


def main():
    import json
    from pathlib import Path

    meta_path = Path(__file__).resolve().parent.parent / "ml" / "model_meta.json"
    if not meta_path.exists():
        print("[안내] 먼저 python -m ml.train 으로 모델을 만드세요.")
        return
    start, end = json.loads(meta_path.read_text(encoding="utf-8"))["valid_period"]  # 학습에 안 쓴 기간
    res = run(start, end)
    print(f"비교 기간: {start} ~ {end}  ({'연습용 가짜 데이터' if prices.is_practice() else '실제 데이터'})")
    print(res.to_string(index=False))
    base, ours = res["총비용(원)"].iloc[0], res["총비용(원)"].iloc[1]
    print(f"\n총비용 차이: {ours - base:+,}원 ({(ours - base) / base * 100:+.2f}%)")


if __name__ == "__main__":
    main()
