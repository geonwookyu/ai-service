"""Agent가 부르는 "도구" 모음. 숫자는 전부 여기(코드)에서 나옵니다. (C1~C4 연결 / 예시 작성: 백엔드)

API(main.py), Agent(agent.py), 보고서(report.py)가 모두 이 함수들을 씁니다.
회사 정보(재고·필요량·저장 한도)를 비우면 logic/rules.yaml 의 가상 공장 값을 씁니다.
"""
from pathlib import Path

import pandas as pd
import yaml

from logic.cost import simulate
from logic.optimize import optimize
from ml.predict import forecast
from ml.supply import supply_risk

RULES = yaml.safe_load((Path(__file__).resolve().parent.parent / "logic" / "rules.yaml").read_text(encoding="utf-8"))
SCENARIO_KEY = {"낙관": "low", "기준": "pred", "비관": "high"}


def company(**kw) -> dict:
    c = dict(RULES["company"])
    c.update({k: v for k, v in kw.items() if k in c and v is not None})
    return c


def price_forecast(base_date: str, weeks: int = 4, item: str = "배추") -> dict:
    return forecast(base_date, weeks, item)


def supply(base_date: str, item: str = "배추") -> dict:
    return supply_risk(base_date, item)


def _scenario_prices(fc: dict, scenario: str) -> list[float]:
    """이번 주는 현재가, 1~4주 뒤는 예측가 (시나리오별: 낙관=하한, 기준=예측, 비관=상한)."""
    return [fc["current_price"]] + [w[SCENARIO_KEY[scenario]] for w in fc["weeks"]]


def purchase_plan(base_date: str, scenario: str = "기준", fc: dict | None = None, **company_kw) -> dict:
    fc = fc or forecast(base_date, 4)
    c = company(**company_kw)
    p = _scenario_prices(fc, scenario)
    r = optimize(p, [c["weekly_need_kg"]] * len(p), c["stock_kg"], c["max_storage_kg"],
                 c["holding_won_per_kg_week"], c["safety_stock_kg"])
    base = pd.Timestamp(fc["base_week"])
    for row in r["plan"]:
        row["week"] = (base + pd.Timedelta(weeks=row["week_index"])).strftime("%Y-%m-%d")
        row["label"] = "이번 주" if row["week_index"] == 0 else f"{row['week_index']}주 뒤"
    note = None
    if fc["confidence"] == "낮음" and scenario == "기준":
        note = "예측 신뢰도 낮음: 비관 시나리오 계획도 함께 확인하세요."
    return {"base_week": fc["base_week"], "scenario": scenario, "company": c, **r,
            "confidence": fc["confidence"], "note": note, "is_dummy": fc["is_dummy"]}


def cost_simulation(base_date: str, plan: dict | None = None, fc: dict | None = None,
                    table_override: dict | None = None, **company_kw) -> dict:
    fc = fc or forecast(base_date, 4)
    plan = plan or purchase_plan(base_date, fc=fc, **company_kw)
    table = dict(RULES["cost_table"])
    table.update({k: v for k, v in (table_override or {}).items() if v is not None})
    buys = [row["buy_kg"] for row in plan["plan"]]
    use_kg = sum(row["need_kg"] for row in plan["plan"])
    scen = {name: _scenario_prices(fc, name) for name in SCENARIO_KEY}
    return {"base_week": fc["base_week"], "table": table, **simulate(buys, scen, use_kg, table),
            "is_dummy": fc["is_dummy"]}
