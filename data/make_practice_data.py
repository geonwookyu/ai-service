"""연습용 "가짜" 데이터 만들기. (담당: 프론트 겸 데이터 / 예시 작성: 백엔드)

진짜 가격 데이터를 받기 전에, 모델·화면·평가 코드를 미리 돌려 보기 위한 데이터입니다.
  - 파일 이름: data/processed/practice_train.csv  ← 이름에 practice 가 붙으면 "연습용"
  - 숫자는 실제 시세가 아닙니다. 계절(여름·김장철), 날씨, 명절에 따라 오르내리도록 흉내만 냈습니다.
  - 제출 전에 반드시 진짜 데이터(data/processed/train.csv)로 바꿔야 합니다.

진짜 데이터도 이 파일과 "같은 열 이름"으로 만들면 다른 코드를 고칠 필요가 없습니다.
  date, price, temp, rain, days_to_holiday

실행: python -m data.make_practice_data
"""
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parent / "processed" / "practice_train.csv"

# 설날·추석 (명절 효과용)
HOLIDAYS = pd.to_datetime([
    "2023-01-22", "2023-09-29", "2024-02-10", "2024-09-17",
    "2025-01-29", "2025-10-06", "2026-02-17", "2026-09-25",
])


def days_to_next_holiday(d: pd.Timestamp) -> int:
    future = HOLIDAYS[HOLIDAYS >= d]
    return int((future[0] - d).days) if len(future) else 365


def main(seed: int = 42):
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2023-01-01", "2025-11-30", freq="D")
    doy = dates.dayofyear.values

    # 날씨 흉내: 계절 기온 + 잡음, 여름 장마철 비
    temp = 12 - 14 * np.cos(2 * np.pi * (doy - 15) / 365) + rng.normal(0, 3, len(dates))
    rain = np.where(rng.random(len(dates)) < np.where((doy > 170) & (doy < 240), 0.45, 0.15),
                    rng.gamma(2, 8, len(dates)), 0.0)

    df = pd.DataFrame({"date": dates, "temp": temp.round(1), "rain": rain.round(1)})
    df["days_to_holiday"] = [days_to_next_holiday(d) for d in df["date"]]

    # 가격 흉내: 기본 + 계절(여름·김장철 상승) + 2주 전 폭염·폭우 영향 + 명절 직전 상승 + 잡음
    season = 250 * np.exp(-((doy - 235) / 30) ** 2) + 200 * np.exp(-((doy - 320) / 18) ** 2)
    heat = np.clip(pd.Series(temp).shift(14).bfill().values - 27, 0, None) * 35
    wet = pd.Series(rain).rolling(7, min_periods=1).sum().shift(14).bfill().values * 1.5
    holiday = np.where(df["days_to_holiday"] <= 10, 120, 0)
    noise = pd.Series(rng.normal(0, 40, len(dates))).rolling(5, min_periods=1).mean().values
    df["price"] = (950 + season + heat + wet + holiday + noise).round(0)

    # 일요일은 거래가 없는 것으로 (실제 시장 데이터처럼 빈 날이 생김)
    df = df[df["date"].dt.dayofweek != 6]

    OUT.parent.mkdir(parents=True, exist_ok=True)
    df[["date", "price", "temp", "rain", "days_to_holiday"]].to_csv(OUT, index=False, date_format="%Y-%m-%d")
    print(f"저장: {OUT}  ({len(df)}행, {df['date'].min().date()} ~ {df['date'].max().date()})")
    print("※ 연습용 가짜 데이터입니다. 실제 시세가 아닙니다.")


if __name__ == "__main__":
    main()
