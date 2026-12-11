"""원가 시뮬레이션 (S4): 낙관·기준·비관 가격별 제조원가와 이익률. (C4 / 예시 작성: 백엔드)

산식 (김치 1kg 기준)
  배추 원가   = 배추 구매비 ÷ 생산량(kg)
  생산량      = 배추 사용량 ÷ 배추 투입 비율(kg/김치kg)
  제조원가    = 배추 원가 + 배추 외 원가
  이익률      = (납품 단가 − 제조원가) ÷ 납품 단가
단가가 빠지면 계산하지 않고 빠진 항목을 알려 줌 (기획서 11쪽)

실행: python -m logic.cost
"""
REQUIRED = ["cabbage_kg_per_kimchi_kg", "other_cost_won_per_kimchi_kg", "delivery_price_won_per_kimchi_kg"]
NAMES = {"cabbage_kg_per_kimchi_kg": "배추 투입 비율", "other_cost_won_per_kimchi_kg": "배추 외 원가",
         "delivery_price_won_per_kimchi_kg": "납품 단가"}


class MissingPriceError(ValueError):
    def __init__(self, missing: list[str]):
        super().__init__("단가가 빠져 원가를 계산하지 않았습니다: " + ", ".join(NAMES[m] for m in missing))
        self.missing = missing


def simulate(buy_kg: list[float], scenario_prices: dict[str, list[float]], use_kg: float, table: dict) -> dict:
    """buy_kg: 주차별 구매량, scenario_prices: {"낙관": [...], "기준": [...], "비관": [...]}, use_kg: 기간 중 배추 사용량"""
    missing = [k for k in REQUIRED if table.get(k) in (None, "", 0)]
    if missing:
        raise MissingPriceError(missing)
    kimchi_kg = use_kg / table["cabbage_kg_per_kimchi_kg"]
    out = []
    for name, p in scenario_prices.items():
        cabbage_cost = sum(b * x for b, x in zip(buy_kg, p))
        cabbage_per_kg = cabbage_cost / kimchi_kg
        unit_cost = cabbage_per_kg + table["other_cost_won_per_kimchi_kg"]
        price = table["delivery_price_won_per_kimchi_kg"]
        out.append({"scenario": name, "cabbage_cost_won": round(cabbage_cost),
                    "unit_cost_won_per_kg": round(unit_cost),
                    "margin_pct": round((price - unit_cost) / price * 100, 1)})
    return {"kimchi_kg": round(kimchi_kg), "delivery_price_won_per_kg": table["delivery_price_won_per_kimchi_kg"],
            "scenarios": out}


if __name__ == "__main__":
    t = {"cabbage_kg_per_kimchi_kg": 1.5, "other_cost_won_per_kimchi_kg": 2500, "delivery_price_won_per_kimchi_kg": 4000}
    r = simulate([7000, 10000], {"낙관": [480, 500], "기준": [480, 600], "비관": [480, 800]}, 20000, t)
    for s in r["scenarios"]:
        print(s)
