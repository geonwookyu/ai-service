"""예측 모델: 기준일로부터 7일 뒤 가격을 예측합니다.

담당: (미정)   코드 출처: 직접 작성 (학습 부분은 수업 9차시 XGBoost 코드 기반으로 확장 예정)

지금은 "가짜 값"을 돌려줍니다 (is_dummy=True). 담당자가 할 일:
  1) ml/train.py 로 모델을 학습해 ml/model.pkl 로 저장
  2) 아래 predict() 안의 TODO 부분을 진짜 예측으로 바꾸기
  3) 반환 형식(키 이름)은 그대로 유지  ← 다른 기능이 이 형식을 씁니다 (docs/인터페이스.md)
"""
from datetime import date, timedelta
from pathlib import Path

MODEL_PATH = Path(__file__).resolve().parent / "model.pkl"
HORIZON_DAYS = 7


def predict(base_date: str) -> dict:
    target = (date.fromisoformat(base_date) + timedelta(days=HORIZON_DAYS)).isoformat()

    if MODEL_PATH.exists():
        # TODO(담당자): 진짜 예측으로 바꾸기
        #   import joblib
        #   model = joblib.load(MODEL_PATH)
        #   X = make_features(base_date)          # 과거 가격, 날씨, 명절 등 입력값 만들기
        #   pred = float(model.predict(X)[0])
        #   low, high = pred - 오차폭, pred + 오차폭   # 검증 기간 오차로 계산한 범위
        #   current_price = 기준일 실제 가격
        pass

    # ----- 가짜 값 (모델이 생기기 전까지) -----
    current_price = 1300.0
    pred = 1430.0
    return {
        "base_date": base_date,
        "target_date": target,
        "current_price": current_price,
        "pred": pred,
        "low": 1380.0,
        "high": 1480.0,
        "unit": "원/kg",
        "model_version": "dummy-0",
        "is_dummy": True,
    }


def baseline_median(prices_last_7: list[float]) -> float:
    """기준선: 직전 7거래일 가격의 중앙값을 그대로 다음 가격으로 보는 방법 (평가 비교용)."""
    s = sorted(prices_last_7)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2


if __name__ == "__main__":
    print(predict("2025-11-03"))
