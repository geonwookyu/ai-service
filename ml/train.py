"""모델 학습. (담당: AI / 예시 작성: 백엔드, 수업 9차시 XGBoost 코드 기반 확장)

하는 일
  1) 가격 데이터 읽기 (진짜 train.csv 가 없으면 연습용 practice_train.csv)
  2) 입력값·정답 만들기 (ml/features.py)
  3) 시간순으로 나누기: 앞 80% 학습, 뒤 20% 검증  ← 무작위로 섞지 않음
  4) 기준선(직전 7거래일 중앙값)과 오차 비교
  5) 검증 오차로 "예측 범위" 계산 (하위 10% ~ 상위 90%)
  6) 저장: ml/model.pkl, ml/model_meta.json, eval/prediction_results.csv

실행: python -m ml.train
"""
import json
from datetime import datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from xgboost import XGBRegressor

from data import prices
from ml.features import FEATURES, make_features

HERE = Path(__file__).resolve().parent
MODEL_PATH = HERE / "model.pkl"
META_PATH = HERE / "model_meta.json"
EVAL_OUT = HERE.parent / "eval" / "prediction_results.csv"


def baseline_series(f: pd.DataFrame) -> pd.Series:
    """기준선: 직전 7거래일 가격의 중앙값 (거래일만 모아서 계산)."""
    trade = f.loc[f["is_trading_day"], "price"]
    med = trade.rolling(7).median()
    return med.reindex(f.index).ffill()


def main():
    df = prices.load()
    source = "practice" if prices.is_practice() else "real"
    f = make_features(df)
    f["baseline"] = baseline_series(f)
    f = f[f["is_trading_day"]].dropna(subset=FEATURES + ["y", "baseline"])

    split = f.index[int(len(f) * 0.8)]
    train, valid = f[f.index < split], f[f.index >= split]

    model = XGBRegressor(n_estimators=400, max_depth=4, learning_rate=0.05, subsample=0.9, random_state=42)
    model.fit(train[FEATURES], train["y"])
    pred = model.predict(valid[FEATURES])

    err = valid["y"].values - pred
    mae_model = float(np.mean(np.abs(err)))
    mae_base = float(np.mean(np.abs(valid["y"] - valid["baseline"])))
    q_low, q_high = np.quantile(err, [0.1, 0.9])  # 예측 범위: 예측값 + 오차의 10%~90%

    joblib.dump(model, MODEL_PATH)
    meta = {
        "version": "xgb-" + datetime.now().strftime("%Y%m%d%H%M"),
        "trained_on": source,
        "features": FEATURES,
        "train_period": [str(train.index.min().date()), str(train.index.max().date())],
        "valid_period": [str(valid.index.min().date()), str(valid.index.max().date())],
        "mae_model": round(mae_model, 1),
        "mae_baseline": round(mae_base, 1),
        "range_q10": round(float(q_low), 1),
        "range_q90": round(float(q_high), 1),
    }
    META_PATH.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    # 평가용 결과 저장 (eval/m_prediction.py 가 읽음). gpt_pred 는 사람이 채움
    out = pd.DataFrame({
        "base_date": valid.index.strftime("%Y-%m-%d"),
        "actual": valid["y"].values,
        "model_pred": pred.round(0),
        "baseline_median": valid["baseline"].values,
        "gpt_pred": np.nan,
    })
    out.to_csv(EVAL_OUT, index=False, encoding="utf-8-sig")

    print(f"데이터: {source} ({'연습용 가짜' if source == 'practice' else '실제'})")
    print(f"학습 {meta['train_period']}  /  검증 {meta['valid_period']}  ({len(valid)}건)")
    print(f"검증 MAE  모델 {mae_model:.1f}원  vs  기준선(7일 중앙값) {mae_base:.1f}원")
    print(f"예측 범위: 예측값 {q_low:+.0f} ~ {q_high:+.0f}원")
    print(f"저장: {MODEL_PATH.name}, {META_PATH.name}, eval/{EVAL_OUT.name}")


if __name__ == "__main__":
    main()
