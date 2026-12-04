"""예측: 기준일로부터 7일 뒤 가격. (담당: AI / 예시 작성: 백엔드)

- ml/model.pkl 이 있으면 학습된 모델로 예측, 없으면 가짜 값(is_dummy=True)
- 연습용 데이터로 학습한 모델이면 is_dummy=True 로 표시 (화면에 경고)
- 반환 형식(키 이름)은 바꾸지 마세요 → docs/인터페이스.md
"""
import json
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODEL_PATH = HERE / "model.pkl"
META_PATH = HERE / "model_meta.json"
HORIZON_DAYS = 7

_cache = {}


def _load():
    if "model" not in _cache:
        import joblib
        _cache["model"] = joblib.load(MODEL_PATH)
        _cache["meta"] = json.loads(META_PATH.read_text(encoding="utf-8"))
    return _cache["model"], _cache["meta"]


def predict(base_date: str) -> dict:
    target = (date.fromisoformat(base_date) + timedelta(days=HORIZON_DAYS)).isoformat()

    if not MODEL_PATH.exists():
        # 모델이 생기기 전까지 쓰는 가짜 값 (python -m ml.train 실행하면 사라짐)
        return {"base_date": base_date, "target_date": target, "current_price": 1300.0,
                "pred": 1430.0, "low": 1380.0, "high": 1480.0, "unit": "원/kg",
                "model_version": "dummy-0", "is_dummy": True}

    import pandas as pd

    from data import prices
    from ml.features import FEATURES, make_features

    model, meta = _load()
    df = prices.load()
    df = df[df["date"] <= pd.Timestamp(base_date)]          # 기준일까지의 정보만 사용
    if df.empty:
        raise ValueError(f"{base_date} 이전 가격 데이터가 없습니다.")
    f = make_features(df)
    row = f.loc[[f.index.max()]]                             # 기준일(또는 직전 거래일) 한 줄
    if row[FEATURES].isna().any(axis=None):
        raise ValueError("입력값을 만들 데이터가 부족합니다 (기준일 이전 4주 이상 필요).")

    pred = float(model.predict(row[FEATURES])[0])
    return {
        "base_date": base_date,
        "target_date": target,
        "current_price": float(row["price"].iloc[0]),
        "pred": round(pred, 0),
        "low": round(pred + meta["range_q10"], 0),
        "high": round(pred + meta["range_q90"], 0),
        "unit": "원/kg",
        "model_version": meta["version"],
        "is_dummy": meta["trained_on"] == "practice",
    }


def baseline_median(prices_last_7: list[float]) -> float:
    """기준선: 직전 7거래일 가격의 중앙값 (평가 비교용)."""
    s = sorted(prices_last_7)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2


if __name__ == "__main__":
    print(predict("2025-11-03"))
