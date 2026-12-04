"""평가: 예측 오차를 기준선과 비교 (평가 기준 A3). 담당: 팀장 / 예시 작성: 백엔드

비교 대상
  - 기준선 1: 직전 7거래일 중앙값
  - 기준선 2: GPT 단독 (같은 날짜에 GPT에게 "7일 뒤 가격"을 물어본 값 → eval/gpt_baseline_price.csv)
  - 우리 모델: ml/predict.py

입력 파일 형식 (eval/prediction_results.csv)
  base_date, actual, model_pred, baseline_median, gpt_pred
실행: python -m eval.m_prediction
"""
from pathlib import Path

import pandas as pd

FILE = Path(__file__).resolve().parent / "prediction_results.csv"


def mae(a, b):
    return (a - b).abs().mean()


def mape(a, b):
    return ((a - b).abs() / a).mean() * 100


def bias(a, b):  # (예측 - 실제)의 평균. 양수면 높게 예측 → 과다 구매 위험
    return (b - a).mean()


def main():
    if not FILE.exists():
        print(f"[안내] 결과 파일이 없습니다: {FILE}")
        return
    df = pd.read_csv(FILE)
    rows = []
    for name, col in [("우리 모델", "model_pred"), ("직전 7일 중앙값", "baseline_median"), ("GPT 단독", "gpt_pred")]:
        if col in df and df[col].notna().any():
            d = df.dropna(subset=[col])
            rows.append({"방법": name, "건수": len(d), "MAE": round(mae(d["actual"], d[col]), 1),
                         "MAPE(%)": round(mape(d["actual"], d[col]), 1), "Bias": round(bias(d["actual"], d[col]), 1)})
    print(pd.DataFrame(rows).to_string(index=False))


if __name__ == "__main__":
    main()
