"""입력값(X)과 정답(y) 만들기. 학습(train.py)과 예측(predict.py)이 같은 함수를 씁니다.
(담당: AI / 예시 작성: 백엔드)

중요: 기준일 d 의 입력값은 "d 까지의 정보만" 써야 합니다. 미래 정보를 쓰면 성능이 부풀려집니다.
"""
import pandas as pd

HORIZON_DAYS = 7

FEATURES = [
    "price",            # 기준일 가격
    "lag1", "lag7", "lag14",   # 1·7·14일 전 가격
    "ma7", "ma28",      # 최근 7일·28일 평균
    "chg7",             # 지난 1주 변화율
    "temp_lag14",       # 2주 전 기온 (산지 날씨가 늦게 가격에 반영된다는 가정)
    "rain7_lag14",      # 2~3주 전 일주일 누적 강수
    "days_to_holiday",  # 명절까지 남은 일수
    "month",
]


def make_features(df: pd.DataFrame) -> pd.DataFrame:
    """df: date, price, temp, rain, days_to_holiday (거래 없는 날은 빠져 있어도 됨)."""
    d = df.set_index("date").sort_index()
    # 달력 기준으로 하루 단위로 펼치고, 거래 없는 날은 직전 값으로 채움 (입력값 계산용)
    full = d.asfreq("D").ffill()
    f = pd.DataFrame(index=full.index)
    f["price"] = full["price"]
    f["lag1"] = full["price"].shift(1)
    f["lag7"] = full["price"].shift(7)
    f["lag14"] = full["price"].shift(14)
    f["ma7"] = full["price"].rolling(7).mean()
    f["ma28"] = full["price"].rolling(28).mean()
    f["chg7"] = full["price"] / full["price"].shift(7) - 1
    f["temp_lag14"] = full["temp"].shift(14)
    f["rain7_lag14"] = full["rain"].rolling(7).sum().shift(14)
    f["days_to_holiday"] = full["days_to_holiday"]
    f["month"] = f.index.month
    # 정답: 7일 뒤 "실제 거래가 있었던 날"의 가격만 사용 (채운 값은 정답으로 쓰지 않음)
    f["y"] = d["price"].reindex(f.index + pd.Timedelta(days=HORIZON_DAYS)).values
    f["is_trading_day"] = f.index.isin(d.index)
    return f
