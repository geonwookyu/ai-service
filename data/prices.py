"""가격 데이터 읽기 (모델·서버·평가가 함께 씀). (담당: 프론트 겸 데이터 / 예시 작성: 백엔드)

진짜 데이터(data/processed/train.csv)가 있으면 그것을, 없으면 연습용(practice_train.csv)을 읽습니다.
"""
from pathlib import Path

import pandas as pd

PROCESSED = Path(__file__).resolve().parent / "processed"
REAL = PROCESSED / "train.csv"
PRACTICE = PROCESSED / "practice_train.csv"


def data_path() -> Path | None:
    if REAL.exists():
        return REAL
    if PRACTICE.exists():
        return PRACTICE
    return None


def is_practice() -> bool:
    return data_path() == PRACTICE


def load() -> pd.DataFrame:
    path = data_path()
    if path is None:
        raise FileNotFoundError("가격 데이터가 없습니다. 먼저 python -m data.make_practice_data 를 실행하세요.")
    return pd.read_csv(path, parse_dates=["date"]).sort_values("date").reset_index(drop=True)


def recent(base_date: str, days: int = 30) -> list[dict]:
    """기준일까지 최근 days 일 가격 (화면 그래프용)."""
    df = load()
    end = pd.Timestamp(base_date)
    part = df[(df["date"] <= end) & (df["date"] > end - pd.Timedelta(days=days))]
    return [{"date": d.strftime("%Y-%m-%d"), "price": float(p)} for d, p in zip(part["date"], part["price"])]
