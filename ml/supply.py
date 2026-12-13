"""공급 위험 경보 (S2): 거래량 추세 + 폭염·폭우 규칙으로 위험 등급 판정. (C2 / 예시 작성: 백엔드)

MVP 단순화: 반입량 "예측"은 최근 4주 추세를 그대로 연장한 값(직선)입니다. 모델이 아니라 규칙이라
기준을 사람이 읽고 감사할 수 있습니다. 기준 값은 logic/rules.yaml 의 supply 항목.
거래량 자료가 없으면(가락시장 일별 가격만 있을 때) 거래량 대신 "가격 상승률"로 판단하고 이유에 밝힙니다.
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

    hot_weeks = int((temp.iloc[-2:] >= RULES["heat_temp_c"]).sum())
    rain2 = float(rain.iloc[-2:].sum()) if rain.notna().any() else 0.0
    reasons, score = [], 0
    drop_pct, rise_pct, vol_next = None, None, None

    has_vol = bool(vol.iloc[-6:].notna().all())
    signal = "거래량+가격" if has_vol else "가격(거래량 자료 없음)"
    if has_vol:                              # 거래량 감소 (농넷 주간 거래량)
        drop_pct = round(float((1 - vol.iloc[-2:].mean() / vol.iloc[-6:-2].mean()) * 100), 1)
        y = vol.iloc[-4:].values             # 반입량 예측 (단순): 최근 4주 직선 추세를 1~2주 연장
        slope = np.polyfit(np.arange(4), y, 1)[0]
        vol_next = [round(float(max(y[-1] + slope * k, 0))) for k in (1, 2)]
    price = d["price"]                       # 가격 상승 (가락시장)
    rise_pct = round(float((price.iloc[-2:].mean() / price.iloc[-6:-2].mean() - 1) * 100), 1)
    vol_pts = 0 if drop_pct is None else 2 if drop_pct >= RULES["drop_high_pct"] else 1 if drop_pct >= RULES["drop_mid_pct"] else 0
    rise_pts = 2 if rise_pct >= RULES["price_rise_high_pct"] else 1 if rise_pct >= RULES["price_rise_mid_pct"] else 0
    score += max(vol_pts, rise_pts)          # 두 신호 중 강한 쪽만 반영 (같은 현상을 이중으로 세지 않음)
    if vol_pts:
        reasons.append(f"최근 2주 거래량이 이전 4주 평균보다 {drop_pct}% 감소")
    if rise_pts:
        reasons.append(f"최근 2주 평균가가 이전 4주 평균보다 {rise_pct}% 상승"
                       + ("" if has_vol else " (거래량 자료가 없어 가격으로 판단)"))
    if hot_weeks:
        score += 1
        reasons.append(f"최근 2주 중 {hot_weeks}주가 주평균 {RULES['heat_temp_c']}℃ 이상 (폭염)")
    if rain2 >= RULES["rain2_mm"]:
        score += 1
        reasons.append(f"최근 2주 강수량 {rain2:.0f}mm (폭우)")
    level = "높음" if score >= 2 else "보통" if score == 1 else "낮음"
    if not reasons:
        reasons.append(("거래량·가격" if has_vol else "가격") + "·기상 모두 평소 수준")
    return {"level": level, "signal": signal, "drop_pct": drop_pct, "price_rise_pct": rise_pct,
            "hot_weeks": hot_weeks, "rain2_mm": round(rain2),
            "volume_recent_ton": None if pd.isna(vol.iloc[-1]) else round(float(vol.iloc[-1])),
            "volume_next_ton": vol_next, "reasons": reasons}


def supply_risk(base_date: str, item: str = "배추") -> dict:
    prices.check_item(item)
    df = prices.load()
    base = prices.week_of(base_date)
    prices.check_recent(df, base)
    return {"item": item, "base_week": base.strftime("%Y-%m-%d"), **assess(df, base),
            "is_dummy": prices.is_practice()}


if __name__ == "__main__":
    for d in ["2025-06-21", "2025-07-12", "2025-08-02", "2026-11-07"]:
        r = supply_risk(d)
        print(d, r["level"], r["reasons"])
