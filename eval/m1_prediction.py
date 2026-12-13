"""M1 가격 예측 오차: 우리 모델 vs 직전 가격 유지 (vs GPT 단독은 사람이 채움). (평가 / 예시 작성: 백엔드)

평가 방식 (기획서 14쪽)
  - 현재 모델의 학습 마감(cutoff, 기본 2025-06-30) "이후" 주만 테스트 → 모델이 본 적 없는 기간
  - 각 시점의 입력값은 그 주까지의 정보만 씀 (미래 정보 없음)
  - 같은 시점·같은 산식(WAPE, RMSE, Bias)으로 기준선과 비교
결과: 화면 출력 + eval/m1_results.csv (gpt_pred 칸은 GPT 단독 결과를 사람이 채움 → 다시 실행하면 비교표에 포함)

실행: python -m eval.m1_prediction
"""
from pathlib import Path

import numpy as np
import pandas as pd

from data import prices
from ml.features import make_features
from ml.predict import predict_rows
from ml.train import load_model, wape

OUT = Path(__file__).resolve().parent / "m1_results.csv"


def scores(actual, pred) -> dict:
    a, p = np.asarray(actual, float), np.asarray(pred, float)
    return {"WAPE": f"{wape(a, p):.1%}", "RMSE": f"{np.sqrt(np.mean((a - p) ** 2)):,.0f}",
            "Bias": f"{(p - a).sum() / a.sum():+.1%}", "건수": len(a)}


def main():
    models, meta = load_model()
    f = make_features(prices.load())
    cut = pd.Timestamp(meta["cutoff"])
    origins = [o for o in f.index if o > cut and not f.loc[o, meta["features"]].isna().any()]
    rows = predict_rows(f, models, meta, origins)
    rows["target"] = rows["origin"] + pd.to_timedelta(rows["h"] * 7, unit="D")
    rows["actual"] = rows["target"].map(f["price"])
    rows["baseline"] = rows["origin"].map(f["price"])          # 직전 가격 유지
    rows = rows.dropna(subset=["actual"])

    old = pd.read_csv(OUT) if OUT.exists() else None             # 사람이 채운 gpt_pred 보존
    rows["gpt_pred"] = np.nan
    if old is not None and "gpt_pred" in old:
        key = old.set_index(["origin", "h"])["gpt_pred"]
        rows["gpt_pred"] = [key.get((o.strftime("%Y-%m-%d"), h), np.nan) for o, h in zip(rows["origin"], rows["h"])]

    print(f"모델 {meta['version']} (학습 마감 {meta['cutoff']}, 데이터 {meta['trained_on']})")
    print(f"테스트 시점: {rows['origin'].min().date()} ~ {rows['origin'].max().date()} ({rows['origin'].nunique()}주)\n")
    table = []
    for h, g in rows.groupby("h"):
        table.append({"예측 거리": f"{h}주 뒤", "방법": "우리 모델", **scores(g["actual"], g["pred"])})
        table.append({"예측 거리": f"{h}주 뒤", "방법": "직전 가격 유지", **scores(g["actual"], g["baseline"])})
        gg = g.dropna(subset=["gpt_pred"])
        if len(gg):
            table.append({"예측 거리": f"{h}주 뒤", "방법": "GPT 단독", **scores(gg["actual"], gg["gpt_pred"])})
    print(pd.DataFrame(table).to_string(index=False))
    # C1: GPT가 있는 동일 시점만 별도 비교 (AI 지원 검토).
    matched = []
    for h, g in rows.dropna(subset=["gpt_pred"]).groupby("h"):
        for label, col in [("우리 모델", "pred"), ("직전 가격 유지", "baseline"), ("GPT 단독", "gpt_pred")]:
            matched.append({"예측 거리": f"{h}주 뒤", "방법": label, **scores(g["actual"], g[col])})
    if matched:
        print("\nGPT 동일 표본 비교 (입력 정보 조건은 다름)")
        print(pd.DataFrame(matched).to_string(index=False))

    out = rows[["origin", "h", "target", "actual", "pred", "low", "high", "baseline", "gpt_pred"]].copy()
    for c in ("origin", "target"):
        out[c] = out[c].dt.strftime("%Y-%m-%d")
    out.round(0).to_csv(OUT, index=False, encoding="utf-8-sig")
    print(f"\n저장: {OUT}  (gpt_pred 칸을 채우고 다시 실행하면 GPT 단독 비교가 추가됩니다)")


if __name__ == "__main__":
    main()
