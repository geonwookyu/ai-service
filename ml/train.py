"""가격 예측 모델 학습 (S1) - 1~4주 뒤 각각 XGBoost 모델 1개씩. (C1 / 예시 작성: 백엔드, 수업 9차시 XGBoost 기반)

하는 일
  1) 주간 시세 읽기 (실제 weekly.csv, 없으면 연습용 practice_weekly.csv)
  2) 입력값·정답 만들기 (ml/features.py)
  3) cutoff(학습 마감 주)까지 "정답이 이미 알려진" 행만 사용  ← 미래 정보 차단
  4) 시간순 앞 80% 학습 / 뒤 20% 검증 → 검증 오차(WAPE)와 예측 구간(하위 10%~상위 90%) 계산
  5) 전체로 다시 학습해서 저장: ml/models/<버전>/ (모델 저장소, C6)

기본 cutoff = 2025-06-30  → 2025년 7월~12월(여름 급등기 포함)을 평가(M1)·감시(D6)에 쓰기 위함
실행:
  python -m ml.train                    # 2025-06-30 까지 학습 후 "현재 모델"로 지정
  python -m ml.train --cutoff all       # 모든 데이터로 학습
"""
import argparse
import json
from datetime import datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from xgboost import XGBRegressor

from data import prices
from ml.features import HORIZONS, make_features, usable_features

MODELS_DIR = Path(__file__).resolve().parent / "models"
CURRENT = MODELS_DIR / "current.txt"
DEFAULT_CUTOFF = "2025-06-30"


def wape(actual, pred) -> float:
    """WAPE = Σ|실제 − 예측| ÷ Σ실제"""
    actual, pred = np.asarray(actual, float), np.asarray(pred, float)
    return float(np.abs(actual - pred).sum() / np.abs(actual).sum())


def _model():
    return XGBRegressor(n_estimators=300, max_depth=3, learning_rate=0.05, subsample=0.9, random_state=42)


def train(cutoff: str | None = DEFAULT_CUTOFF, make_current: bool = True) -> dict:
    df = prices.load()
    f = make_features(df)
    FEATURES = usable_features(df)
    cut = pd.Timestamp(cutoff) if cutoff else f.index.max()
    version = "xgb-" + datetime.now().strftime("%Y%m%d-%H%M%S")
    out_dir = MODELS_DIR / version
    out_dir.mkdir(parents=True, exist_ok=True)

    meta = {"version": version, "trained_on": "practice" if prices.is_practice() else "real",
            "cutoff": str(cut.date()), "features": FEATURES, "horizons": {}}
    for h in HORIZONS:
        rows = f.dropna(subset=FEATURES + [f"y{h}"])
        rows = rows[rows.index + pd.Timedelta(weeks=h) <= cut]       # 정답이 cutoff 안에 있는 행만
        split = int(len(rows) * 0.8)
        tr, va = rows.iloc[:split], rows.iloc[split:]
        # C1: 검증 시작 전에 정답이 확정된 학습 행만 사용 (AI 지원 검토).
        if va.empty:
            raise ValueError("검증 데이터가 부족합니다.")
        tr = tr[tr.index + pd.Timedelta(weeks=h) < va.index.min()]
        if tr.empty:
            raise ValueError("시간 경계 분리 후 학습 데이터가 부족합니다.")

        m = _model().fit(tr[FEATURES], tr[f"y{h}"])
        log_err = va[f"y{h}"].values - m.predict(va[FEATURES])
        pred_va = va["price"].values * np.exp(m.predict(va[FEATURES]))
        q10, q90 = np.quantile(log_err, [0.1, 0.9])

        final = _model().fit(rows[FEATURES], rows[f"y{h}"])         # 전체로 다시 학습
        joblib.dump(final, out_dir / f"h{h}.pkl")
        meta["horizons"][str(h)] = {
            "rows": len(rows), "train_until": str((rows.index.max() + pd.Timedelta(weeks=h)).date()),
            "valid_wape": round(wape(va[f"actual{h}"], pred_va), 4),
            "valid_wape_baseline": round(wape(va[f"actual{h}"], va["price"]), 4),   # 직전 가격 유지
            "q10": round(float(q10), 4), "q90": round(float(q90), 4),
        }
    (out_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    if make_current:
        set_current(version)
    return meta


def set_current(version: str):
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    CURRENT.write_text(version, encoding="utf-8")


def current_version() -> str | None:
    return CURRENT.read_text(encoding="utf-8").strip() if CURRENT.exists() else None


def load_model(version: str | None = None):
    """(모델 dict {h: model}, meta) 반환."""
    version = version or current_version()
    if not version or not (MODELS_DIR / version).exists():
        raise FileNotFoundError("학습된 모델이 없습니다. 먼저 python -m ml.train 을 실행하세요.")
    d = MODELS_DIR / version
    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    return {h: joblib.load(d / f"h{h}.pkl") for h in HORIZONS}, meta


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--cutoff", default=DEFAULT_CUTOFF, help="학습 마감 주 (YYYY-MM-DD) 또는 all")
    a = ap.parse_args()
    meta = train(None if a.cutoff == "all" else a.cutoff)
    print(f"데이터: {meta['trained_on']} · 학습 마감: {meta['cutoff']} · 버전: {meta['version']} (현재 모델로 지정)")
    for h, m in meta["horizons"].items():
        print(f"  {h}주 뒤  검증 WAPE 모델 {m['valid_wape']:.1%}  vs 직전 가격 유지 {m['valid_wape_baseline']:.1%}")
