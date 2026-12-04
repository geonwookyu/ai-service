"""모델 학습 스크립트 (뼈대).

담당: (미정)   코드 출처: 수업 9차시 XGBoost 코드 기반으로 확장 예정

순서
  1) data/processed/train.csv 준비 (열 예시: date, price, temp, rain, days_to_holiday)
  2) 정답(y) = 7일 뒤 가격,  입력(X) = 과거 가격·날씨·달력
  3) 시간순으로 나누기 (무작위로 섞지 않기! 미래 정보가 섞이면 성능이 부풀려짐)
  4) 기준선(직전 7일 중앙값)과 오차 비교 → eval/m1_prediction.py 에서 정리
  5) ml/model.pkl 로 저장

실행:  python -m ml.train
"""
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data" / "processed" / "train.csv"
MODEL_PATH = Path(__file__).resolve().parent / "model.pkl"


def main():
    if not DATA.exists():
        print(f"[안내] 학습 데이터가 없습니다: {DATA}")
        print("       data/README.md 를 보고 데이터를 먼저 준비하세요.")
        return

    import joblib
    import pandas as pd
    from sklearn.metrics import mean_absolute_error
    from xgboost import XGBRegressor

    df = pd.read_csv(DATA, parse_dates=["date"]).sort_values("date")

    # 정답: 7일 뒤 가격
    df["y"] = df["price"].shift(-7)
    # 입력값 예시 (팀에서 자유롭게 추가·수정)
    df["lag1"] = df["price"].shift(1)
    df["lag7"] = df["price"].shift(7)
    df["ma7"] = df["price"].rolling(7).mean()
    df = df.dropna()

    features = ["price", "lag1", "lag7", "ma7"]  # TODO: 날씨·명절 열 추가
    split = df["date"].quantile(0.8)              # 앞 80% 학습, 뒤 20% 검증 (시간순)
    train, valid = df[df["date"] <= split], df[df["date"] > split]

    model = XGBRegressor(n_estimators=300, max_depth=4, learning_rate=0.05)
    model.fit(train[features], train["y"])
    pred = model.predict(valid[features])
    print("검증 MAE:", round(mean_absolute_error(valid["y"], pred), 1))

    joblib.dump(model, MODEL_PATH)
    print("저장:", MODEL_PATH)


if __name__ == "__main__":
    main()
