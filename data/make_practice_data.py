"""연습용 "가짜" 주간 데이터 만들기. (C1 데이터 / 예시 작성: 백엔드)

실제 데이터(농넷 경락정보 주간 집계)를 받기 전에 모델·화면·평가를 미리 돌려 보기 위한 데이터입니다.
  - 파일: data/processed/practice_weekly.csv   ← 이름에 practice 가 붙으면 "연습용"
  - 숫자는 실제 시세가 아닙니다. 2025년 여름 급등(6월 말 약 480원 → 8월 초 약 1,400원)을
    "비슷한 모양"으로만 흉내 냈습니다.
  - 폭염 2~3주 뒤 거래량이 줄고, 거래량이 줄면 가격이 오르도록 만들었습니다 (모델이 배울 신호).
  - D7 데모(데이터 누락)를 위해 2025-03-10, 2025-03-17 두 주를 일부러 비웠습니다.

실제 데이터도 아래 "같은 열 이름"으로 data/processed/weekly.csv 에 저장하면 코드를 고칠 필요가 없습니다.
  week       : 주 시작일(월요일), 2025-08-04 형식
  price      : 원/kg  (총거래금액 ÷ 총거래물량)
  volume_ton : 주간 거래량(톤)
  temp       : 주평균 기온(℃)   ← 없으면 빈칸 가능
  rain       : 주간 강수량(mm)  ← 없으면 빈칸 가능

실행: python -m data.make_practice_data
"""
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parent / "processed" / "practice_weekly.csv"

# 해마다 여름 폭염 시기와 세기 (연습용 가정)
HEATWAVES = {2022: ("2022-07-25", 4, 2.5), 2023: ("2023-08-07", 3, 1.5),
             2024: ("2024-08-12", 5, 3.0), 2025: ("2025-07-07", 5, 5.5)}
MISSING_WEEKS = ["2025-03-10", "2025-03-17"]

# 설날·추석 (data/build_train.py 가 사용)
HOLIDAYS = pd.to_datetime([
    "2023-01-22", "2023-09-29", "2024-02-10", "2024-09-17",
    "2025-01-29", "2025-10-06", "2026-02-17", "2026-09-25",
])


def days_to_next_holiday(d: pd.Timestamp) -> int:
    future = HOLIDAYS[HOLIDAYS >= d]
    return int((future[0] - d).days) if len(future) else 365


def main(seed: int = 7):
    rng = np.random.default_rng(seed)
    weeks = pd.date_range("2022-01-03", "2025-12-29", freq="W-MON")
    woy = weeks.isocalendar().week.values.astype(float)

    # 기온: 계절 + 잡음 + 폭염
    temp = 13 - 14 * np.cos(2 * np.pi * (woy - 3) / 52) + rng.normal(0, 1.2, len(weeks))
    heat = np.zeros(len(weeks))
    for start, n, strength in HEATWAVES.values():
        i = weeks.get_loc(pd.Timestamp(start))
        shape = np.sin(np.linspace(0.3, np.pi - 0.3, n))  # 서서히 올라갔다 내려감
        heat[i:i + n] = strength * shape
    temp = temp + heat
    rain = np.where((woy > 26) & (woy < 35), rng.gamma(3, 25, len(weeks)), rng.gamma(2, 8, len(weeks)))

    # 거래량: 계절(김장철 많음) × 폭염 2~3주 뒤 감소 × 잡음
    season_vol = 4300 + 1500 * np.exp(-((woy - 46) / 4) ** 2) - 600 * np.exp(-((woy - 31) / 5) ** 2)
    heat_effect = pd.Series(heat).shift(2).fillna(0).values + 0.6 * pd.Series(heat).shift(3).fillna(0).values
    volume = season_vol * np.exp(-0.085 * heat_effect) * np.exp(rng.normal(0, 0.05, len(weeks)))

    # 가격: 계절 기본값 × (평소 거래량 ÷ 이번 주 거래량)^탄력성 × 잡음
    season_price = 620 + 160 * np.cos(2 * np.pi * (woy - 2) / 52) + 60 * np.exp(-((woy - 33) / 4) ** 2)
    price = season_price * (season_vol / volume) ** 1.6
    price = price * np.exp(pd.Series(rng.normal(0, 0.05, len(weeks))).rolling(2, min_periods=1).mean().values)

    df = pd.DataFrame({"week": weeks, "price": price.round(0), "volume_ton": volume.round(0),
                       "temp": temp.round(1), "rain": rain.round(1)})
    df = df[~df["week"].isin(pd.to_datetime(MISSING_WEEKS))]

    OUT.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT, index=False, date_format="%Y-%m-%d")
    y25 = df[df["week"].dt.year == 2025].set_index("week")["price"]
    print(f"저장: {OUT}  ({len(df)}주, {df['week'].min().date()} ~ {df['week'].max().date()})")
    print(f"2025년 최저 {y25.min():,.0f}원 · 최고 {y25.max():,.0f}원 ({y25.idxmax().date()} 주)")
    print("※ 연습용 가짜 데이터입니다. 실제 시세가 아닙니다.")


if __name__ == "__main__":
    main()
