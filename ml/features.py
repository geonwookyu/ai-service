"""입력값(X)과 정답(y) 만들기 - 주 단위. 학습·예측·감시가 같은 함수를 씁니다. (C1 / 예시 작성: 백엔드)

중요: 기준 주 t 의 입력값은 "t 주까지의 정보만" 씁니다. 미래 정보를 쓰면 성능이 부풀려집니다.
정답: h주 뒤 가격의 "변화 비율" log(가격[t+h] / 가격[t])  → 가격 수준이 처음 보는 높이여도 예측이 덜 무너짐
"""
import numpy as np
import pandas as pd

HORIZONS = [1, 2, 3, 4]   # 1~4주 뒤

FEATURES = [
    "price", "lag1", "lag2", "lag4",      # 이번 주, 1·2·4주 전 가격
    "ma4", "chg1", "chg4",                # 4주 평균, 1주·4주 변화율
    "vol", "vol_chg1", "vol_ratio4",      # 거래량, 1주 변화율, 4주 평균 대비 비율
    "temp", "temp_lag1", "heat2",         # 기온, 1주 전 기온, 최근 2주 폭염 정도(28℃ 초과분)
    "rain2",                              # 최근 2주 강수량
    "woy_sin", "woy_cos",                 # 계절 (몇째 주인지)
]


VOLUME_FEATURES = ["vol", "vol_chg1", "vol_ratio4"]
WEATHER_FEATURES = {"temp": ["temp", "temp_lag1", "heat2"], "rain": ["rain2"]}


def usable_features(df: pd.DataFrame) -> list[str]:
    """데이터에 없는 열(예: 거래량)로 만든 입력값은 빼고 학습. 학습 때 쓴 목록은 모델 정보(meta)에 저장."""
    drop = []
    if df["volume_ton"].isna().all():
        drop += VOLUME_FEATURES
    for col, feats in WEATHER_FEATURES.items():
        if df[col].isna().all():
            drop += feats
    return [f for f in FEATURES if f not in drop]


def make_features(df: pd.DataFrame) -> pd.DataFrame:
    """df: week, price, volume_ton, temp, rain.  빠진 주는 빈칸으로 두고 계산 (채워 넣지 않음)."""
    d = df.set_index("week").sort_index()
    d = d.reindex(pd.date_range(d.index.min(), d.index.max(), freq="W-MON"))  # 빠진 주 = NaN
    p, v = d["price"], d["volume_ton"]
    f = pd.DataFrame(index=d.index)
    f["price"] = p
    f["lag1"], f["lag2"], f["lag4"] = p.shift(1), p.shift(2), p.shift(4)
    f["ma4"] = p.rolling(4).mean()
    f["chg1"] = p / p.shift(1) - 1
    f["chg4"] = p / p.shift(4) - 1
    f["vol"] = v
    f["vol_chg1"] = v / v.shift(1) - 1
    f["vol_ratio4"] = v / v.shift(1).rolling(4).mean()
    f["temp"] = d["temp"]
    f["temp_lag1"] = d["temp"].shift(1)
    f["heat2"] = (d["temp"] - 28).clip(lower=0).rolling(2).sum()
    f["rain2"] = d["rain"].rolling(2).sum()
    woy = f.index.isocalendar().week.values.astype(float)
    f["woy_sin"], f["woy_cos"] = np.sin(2 * np.pi * woy / 52), np.cos(2 * np.pi * woy / 52)
    for h in HORIZONS:
        f[f"y{h}"] = np.log(p.shift(-h) / p)           # 정답 (변화 비율)
        f[f"actual{h}"] = p.shift(-h)                 # 실제 h주 뒤 가격 (평가용)
    return f
