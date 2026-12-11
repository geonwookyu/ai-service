"""성능 감시·재학습 (S6). (C6 / 예시 작성: 백엔드)

감시: 기준 주 직전 8주 동안 "현재 모델"이 냈던 1~4주 예측을 실제 가격과 비교해 WAPE 계산
재학습: 최근 4주를 비교용으로 남겨 두고 그 전까지 데이터로 새 모델 학습
       → 같은 4주에서 새 모델과 현재 모델의 WAPE 비교 → 새 모델이 더 좋을 때만 교체
기준값 WAPE_THRESHOLD 는 예시 값입니다. 실제 데이터로 기준선을 잰 뒤 팀에서 확정하세요.

실행 (D6 장면 재현): python -m ml.monitor
"""
import pandas as pd

from data import prices
from ml.features import FEATURES, make_features
from ml.predict import predict_rows
from ml.train import load_model, set_current, train, wape

WAPE_THRESHOLD = 0.20
WINDOW_WEEKS = 8
HOLDOUT_WEEKS = 4


def _pairs(f, models, meta, start: pd.Timestamp, end: pd.Timestamp, base: pd.Timestamp):
    """정답 주가 (start, end] 안에 있고, 예측 시점이 base 이전인 (예측 시점, h) 쌍의 예측과 실제."""
    origins = [o for o in f.index if o <= base and not f.loc[o, FEATURES].isna().any()]
    rows = predict_rows(f, models, meta, origins)
    rows["target"] = rows["origin"] + pd.to_timedelta(rows["h"] * 7, unit="D")
    rows = rows[(rows["target"] > start) & (rows["target"] <= end)]
    rows["actual"] = [f.loc[t, "price"] if t in f.index else float("nan") for t in rows["target"]]
    return rows.dropna(subset=["actual"])


def metrics(base_date: str) -> dict:
    df = prices.load()
    base = prices.week_of(base_date)
    models, meta = load_model()
    f = make_features(df)
    rows = _pairs(f, models, meta, base - pd.Timedelta(weeks=WINDOW_WEEKS), base, base)
    if rows.empty:
        raise ValueError("비교할 예측·실제 가격이 없습니다.")
    by_h = {int(h): round(wape(g["actual"], g["pred"]), 4) for h, g in rows.groupby("h")}
    bias = float((rows["pred"] - rows["actual"]).sum() / rows["actual"].sum())
    w = wape(rows["actual"], rows["pred"])
    weekly = (rows.groupby("target").apply(lambda g: wape(g["actual"], g["pred"]), include_groups=False)
              .reset_index(name="wape"))
    return {
        "base_week": base.strftime("%Y-%m-%d"), "model_version": meta["version"], "model_cutoff": meta["cutoff"],
        "window_weeks": WINDOW_WEEKS, "pairs": len(rows),
        "wape": round(w, 4), "wape_by_h": by_h, "bias": round(bias, 4),
        "threshold": WAPE_THRESHOLD, "status": "기준 초과" if w > WAPE_THRESHOLD else "정상",
        "weekly": [{"week": t.strftime("%Y-%m-%d"), "wape": round(v, 4)} for t, v in zip(weekly["target"], weekly["wape"])],
    }


def retrain(base_date: str) -> dict:
    df = prices.load()
    base = prices.week_of(base_date)
    old_models, old_meta = load_model()
    cutoff = base - pd.Timedelta(weeks=HOLDOUT_WEEKS)
    if cutoff <= pd.Timestamp(old_meta["cutoff"]):
        raise ValueError(f"현재 모델이 이미 {old_meta['cutoff']} 까지 학습했습니다. 더 뒤의 기준일로 재학습하세요.")

    new_meta = train(cutoff=str(cutoff.date()), make_current=False)
    new_models, _ = load_model(new_meta["version"])
    f = make_features(df)
    old_rows = _pairs(f, old_models, old_meta, cutoff, base, base)
    new_rows = _pairs(f, new_models, new_meta, cutoff, base, base)
    w_old, w_new = wape(old_rows["actual"], old_rows["pred"]), wape(new_rows["actual"], new_rows["pred"])
    adopted = w_new < w_old
    if adopted:
        set_current(new_meta["version"])
    return {
        "base_week": base.strftime("%Y-%m-%d"), "compare_weeks": f"{(cutoff + pd.Timedelta(weeks=1)).date()} ~ {base.date()}",
        "old_version": old_meta["version"], "old_wape": round(w_old, 4),
        "new_version": new_meta["version"], "new_wape": round(w_new, 4),
        "adopted": adopted,
        "decision": "새 모델 채택" if adopted else "새 모델이 더 나빠 기존 모델 유지",
        "current_version": new_meta["version"] if adopted else old_meta["version"],
    }


if __name__ == "__main__":
    m = metrics("2025-08-25")
    print(f"[감시] {m['base_week']} 최근 {m['window_weeks']}주 WAPE {m['wape']:.1%} (기준 {m['threshold']:.0%}) → {m['status']}")
    if m["status"] == "기준 초과":
        r = retrain("2025-08-25")
        print(f"[재학습] 비교 구간 {r['compare_weeks']}: 기존 {r['old_wape']:.1%} vs 새 모델 {r['new_wape']:.1%} → {r['decision']}")
