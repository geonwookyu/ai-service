"""구매 최적화 (S3): 재고·생산계획·저장 한도를 지키면서 총비용이 가장 낮은 주차별 구매량. (C3 / 예시 작성: 백엔드)

방법: 선형계획법 (scipy.optimize.linprog)
  변수   buy[t] (t주 구매량), inv[t] (t주 말 재고)
  목표   Σ 가격[t]×buy[t] + 보관비×Σ inv[t]   를 최소로
  제약   inv[t] = inv[t-1] + buy[t] − need[t]        (재고 흐름)
         inv[t] ≥ 안전재고                            (원재료가 모자라면 안 됨)
         inv[t-1] + buy[t] ≤ 저장 한도                (입고 직후 창고 용량)
해가 없으면: 어떤 제약을 얼마나 풀어야 하는지 돌려줌 (기획서 11쪽)
기준선: "매주 필요량만 그 주 시세로 구매" (평가 M3)

실행: python -m logic.optimize
"""
import numpy as np
from scipy.optimize import linprog


class InfeasibleError(ValueError):
    def __init__(self, message: str, relax: list[str]):
        super().__init__(message)
        self.relax = relax


def _check(stock, need, max_storage, safety):
    relax = []
    if stock > max_storage:
        relax.append(f"현재 재고 {stock:,.0f}kg 가 저장 한도 {max_storage:,.0f}kg 보다 큼 → 저장 한도를 {stock:,.0f}kg 이상으로")
    worst = max(need) + safety
    if worst > max_storage:
        msg = f"한 주 필요량+안전재고 {worst:,.0f}kg 가 저장 한도보다 큼 → 저장 한도를 {worst:,.0f}kg 이상으로"
        if safety and max(need) <= max_storage:
            msg += f", 또는 안전재고를 {max_storage - max(need):,.0f}kg 이하로"
        relax.append(msg)
    if relax:
        raise InfeasibleError("조건을 모두 지키는 구매 계획이 없습니다.", relax)


def optimize(prices: list[float], need: list[float], stock: float, max_storage: float,
             holding: float, safety: float = 0.0) -> dict:
    T = len(prices)
    if len(need) != T:
        raise ValueError("가격과 필요량의 주 수가 다릅니다.")
    _check(stock, need, max_storage, safety)

    # 변수 순서: buy[0..T-1], inv[0..T-1]
    c = np.concatenate([prices, np.full(T, holding)])
    A_eq, b_eq, A_ub, b_ub = [], [], [], []
    for t in range(T):
        row = np.zeros(2 * T)                       # inv[t] - inv[t-1] - buy[t] = -need[t]
        row[T + t], row[t] = 1, -1
        if t > 0:
            row[T + t - 1] = -1
        A_eq.append(row)
        b_eq.append(-need[t] + (stock if t == 0 else 0))
        cap = np.zeros(2 * T)                       # inv[t-1] + buy[t] ≤ max_storage
        cap[t] = 1
        if t > 0:
            cap[T + t - 1] = 1
        A_ub.append(cap)
        b_ub.append(max_storage - (stock if t == 0 else 0))
    bounds = [(0, None)] * T + [(safety, None)] * T
    res = linprog(c, A_ub=A_ub, b_ub=b_ub, A_eq=A_eq, b_eq=b_eq, bounds=bounds, method="highs")
    if not res.success:
        raise InfeasibleError(f"최적화 실패: {res.message}", ["저장 한도나 안전재고를 확인하세요."])

    buy, inv = res.x[:T].round(0), res.x[T:].round(0)
    total = float(np.dot(prices, buy) + holding * inv.sum())
    base = baseline(prices, need, stock, holding, safety)
    return {
        "plan": [{"week_index": t, "price": round(float(prices[t])), "need_kg": round(float(need[t])),
                  "buy_kg": float(buy[t]), "end_stock_kg": float(inv[t]),
                  "cost_won": round(float(prices[t] * buy[t]))} for t in range(T)],
        "total_cost_won": round(total), "baseline_cost_won": round(base),
        "saving_pct": round((base - total) / base * 100, 1) if base else 0.0,
    }


def baseline(prices, need, stock, holding, safety=0.0) -> float:
    """기준선: 매주 모자라는 만큼만 그 주 시세로 구매."""
    inv, total = stock, 0.0
    for p, n in zip(prices, need):
        buy = max(n + safety - inv, 0)
        inv = inv + buy - n
        total += p * buy + holding * inv
    return total


if __name__ == "__main__":
    # 가격이 오를 것으로 예측되면 미리 사 두는지 확인
    r = optimize([480, 560, 940, 1430, 1400], [10000] * 5, stock=3000, max_storage=25000, holding=25)
    for row in r["plan"]:
        print(row)
    print(f"총비용 {r['total_cost_won']:,}원 vs 매주 필요량만 구매 {r['baseline_cost_won']:,}원 → 절감 {r['saving_pct']}%")
    try:
        optimize([500] * 3, [30000] * 3, stock=0, max_storage=25000, holding=25)
    except InfeasibleError as e:
        print(e, e.relax)
