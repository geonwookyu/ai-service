"""가격 예측 (S1): 기준 주부터 1~4주 뒤 주간 도매가와 예측 구간. (C1 / 예시 작성: 백엔드)

실패 처리: 기준 주나 직전 8주 중 빠진 주가 있으면 예측하지 않고 결측 구간을 알려 줌 (D7).
실행: python -m ml.predict
"""
import numpy as np
import pandas as pd

from data import prices
from ml.features import HORIZONS, VOLUME_FEATURES, make_features
from ml.train import load_model


def _confidence(width_ratio: float) -> str:
    """4주 뒤 예측 구간 폭 ÷ 예측가. 넓을수록 신뢰도가 낮음."""
    return "높음" if width_ratio < 0.2 else "보통" if width_ratio < 0.4 else "낮음"


def predict_rows(f: pd.DataFrame, models: dict, meta: dict, origins) -> pd.DataFrame:
    """여러 기준 주에 대해 한 번에 예측 (감시·평가용). 열: origin, h, pred, low, high, err_pct
    범위(low~high) = 예측값 ± 과거 평균 오차. 낙관·비관 시나리오 가격으로도 씀 (쉽게 설명할 수 있게 위아래 같은 폭)."""
    out = []
    x = f.loc[origins, meta["features"]]
    for h in HORIZONS:
        r = np.exp(models[h].predict(x))
        hm = meta["horizons"][str(h)]
        base = f.loc[origins, "price"].values
        err = hm["valid_wape"]   # 과거(검증 기간) 평균 오차: 예측이 보통 이만큼 틀렸음
        out.append(pd.DataFrame({"origin": origins, "h": h, "pred": base * r,
                                 "low": base * r * (1 - err), "high": base * r * (1 + err), "err_pct": err * 100}))
    return pd.concat(out, ignore_index=True)


def forecast(base_date: str, weeks: int = 4, item: str = "배추", version: str | None = None) -> dict:
    prices.check_item(item)
    if not 1 <= weeks <= 4:
        raise ValueError("기간은 1~4주만 가능합니다.")
    df = prices.load()
    base = prices.week_of(base_date)
    prices.check_recent(df, base)                      # 결측이면 여기서 멈춤
    models, meta = load_model(version)
    f = make_features(df)
    # 거래량은 늦게 들어오기도 해서 빈칸이어도 예측함 (XGBoost 가 빈칸을 처리). 가격·기상 입력값은 꼭 있어야 함
    must = [c for c in meta["features"] if c not in VOLUME_FEATURES]
    if f.loc[[base], must].isna().any(axis=None):
        raise prices.DataMissingError("입력값을 만들 데이터가 부족합니다 (기준 주 이전 5주 이상 필요).")

    rows = predict_rows(f, models, meta, [base])
    rows = rows[rows["h"] <= weeks]
    out = [{"h": int(r.h), "week": (base + pd.Timedelta(weeks=int(r.h))).strftime("%Y-%m-%d"),
            "pred": round(float(r.pred)), "low": round(float(r.low)), "high": round(float(r.high)),
            "err_pct": round(float(r.err_pct))}
           for r in rows.itertuples()]
    last = out[-1]
    return {
        "item": item, "base_week": base.strftime("%Y-%m-%d"),
        "current_price": float(f.loc[base, "price"]), "unit": "원/kg",
        "weeks": out,
        "confidence": _confidence((last["high"] - last["low"]) / last["pred"]),
        "model_version": meta["version"], "is_dummy": meta["trained_on"] == "practice",
    }


if __name__ == "__main__":
    import json
    print(json.dumps(forecast("2025-07-12"), ensure_ascii=False, indent=2))
