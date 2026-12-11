"""M3 구매비용 절감률: 같은 기간을 매주 다시 재현(백테스트)해 총비용 비교. (평가 / 예시 작성: 백엔드)

방식 (기획서 14쪽)
  - 기간: 현재 모델의 학습 마감 이후 주들 (모델이 본 적 없는 기간)
  - 매주 월요일: 그 주까지 정보로 예측 → 최적화 → "이번 주 구매량"만 실제 가격으로 구매 → 다음 주로
  - 기준선: 매주 필요량만 그 주 시세로 구매
  - 비용 = 구매비 + 보관비, 재고·필요량·저장 한도는 logic/rules.yaml 의 가상 공장 값
실행: python -m eval.m3_cost
"""
import pandas as pd

from app.tools import company, purchase_plan
from data import prices
from ml.train import load_model


def main(weeks: int = 20):
    _, meta = load_model()
    c = company()
    df = prices.load().set_index("week")
    start = pd.Timestamp(meta["cutoff"]) + pd.Timedelta(weeks=1)
    period = [w for w in df.index if w >= start][:weeks]

    inv_ai = inv_base = c["stock_kg"]
    cost_ai = cost_base = 0.0
    log = []
    for w in period:
        p, need = float(df.loc[w, "price"]), c["weekly_need_kg"]
        try:
            buy = purchase_plan(w.strftime("%Y-%m-%d"))["plan"][0]["buy_kg"]
        except Exception as e:   # 예측 실패한 주는 필요량만 구매
            buy = max(need - inv_ai, 0)
            print(f"{w.date()} 예측 실패 → 필요량만 구매 ({e})")
        buy = max(buy, need - inv_ai)                        # 모자라면 안 됨
        inv_ai += buy - need
        cost_ai += p * buy + c["holding_won_per_kg_week"] * inv_ai
        b = max(need - inv_base, 0)
        inv_base += b - need
        cost_base += p * b + c["holding_won_per_kg_week"] * inv_base
        log.append({"week": w.date(), "price": p, "ai_buy": buy, "ai_stock": inv_ai, "base_buy": b})

    print(f"기간 {period[0].date()} ~ {period[-1].date()} ({len(period)}주), 주간 필요량 {c['weekly_need_kg']:,.0f}kg")
    print(pd.DataFrame(log).to_string(index=False))
    print(f"\n매주 필요량만 구매: {cost_base:,.0f}원")
    print(f"우리 서비스      : {cost_ai:,.0f}원")
    print(f"절감률           : {(cost_base - cost_ai) / cost_base * 100:.1f}%  (보관비 포함, 연습 데이터면 의미 없음)")


if __name__ == "__main__":
    main()
