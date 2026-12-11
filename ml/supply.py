"""공급 위험 경보 (S2): 거래량 추세 + 폭염·폭우 규칙으로 위험 등급 판정. (C2 / 예시 작성: 백엔드)

MVP 단순화: 반입량 "예측"은 최근 4주 추세를 그대로 연장한 값(직선)입니다. 모델이 아니라 규칙이라
기준을 사람이 읽고 감사할 수 있습니다. 기준 값은 logic/rules.yaml 의 supply 항목.
실행: python -m ml.supply
"""
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from data import prices

RULES = yaml.safe_load((Path(__file__).resolve().parent.parent / "logic" / "rules.yaml").read_text(encoding="utf-8"))["supply"]


def assess(df: pd.DataFrame, base: pd.Timestamp) -> dict:
    """df 의 base 주까지 정보만으로 위험 등급 판정 (평가 M2 에서도 그대로 사용)."""
    d = df.set_index("week").sort_index()
    d = d.reindex(pd.date_range(d.index.min(), base, freq="W-MON"))
    vol, temp, rain = d["volume_ton"], d["temp"], d["rain"]

    recent2 = vol.iloc[-2:].mean()
    prev4 = vol.iloc[-6:-2].mean()
    drop_pct = round(float((1 - recent2 / prev4) * 100), 1)
    hot_weeks = int((temp.iloc[-2:] >= RULES["heat_temp_c"]).sum())
    rain2 = float(rain.iloc[-2:].sum()) if rain.notna().any() else 0.0

    # 반입량 예측 (단순): 최근 4주 직선 추세를 1~2주 연장
    y = vol.iloc[-4:].values
    slope = np.polyfit(np.arange(4), y, 1)[0]
    vol_next = [round(float(max(y[-1] + slope * k, 0))) for k in (1, 2)]

    reasons, score = [], 0
    if drop_pct >= RULES["drop_high_pct"]:
        score += 2
        reasons.append(f"최근 2주 거래량이 이전 4주 평균보다 {drop_pct}% 감소")
    elif drop_pct >= RULES["drop_mid_pct"]:
        score += 1
        reasons.append(f"최근 2주 거래량이 이전 4주 평균보다 {drop_pct}% 감소")
    if hot_weeks:
        score += 1
        reasons.append(f"최근 2주 중 {hot_weeks}주가 주평균 {RULES['heat_temp_c']}℃ 이상 (폭염)")
    if rain2 >= RULES["rain2_mm"]:
        score += 1
        reasons.append(f"최근 2주 강수량 {rain2:.0f}mm (폭우)")
    level = "높음" if score >= 2 else "보통" if score == 1 else "낮음"
    if not reasons:
        reasons.append("거래량·기상 모두 평소 수준")
    return {"level": level, "drop_pct": drop_pct, "hot_weeks": hot_weeks, "rain2_mm": round(rain2),
            "volume_recent_ton": round(float(vol.iloc[-1])), "volume_next_ton": vol_next, "reasons": reasons}


def supply_risk(base_date: str, item: str = "배추") -> dict:
    prices.check_item(item)
    df = prices.load()
    base = prices.week_of(base_date)
    prices.check_recent(df, base)
    return {"item": item, "base_week": base.strftime("%Y-%m-%d"), **assess(df, base),
            "is_dummy": prices.is_practice()}


if __name__ == "__main__":
    for d in ["2025-06-16", "2025-07-14", "2025-07-28", "2025-11-03"]:
        r = supply_risk(d)
        print(d, r["level"], r["reasons"])
