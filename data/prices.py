"""주간 시세 데이터 읽기 (모델·서버·평가가 함께 씀). (C1 데이터 / 예시 작성: 백엔드)

실제 데이터(data/processed/weekly.csv)가 있으면 그것을, 없으면 연습용(practice_weekly.csv)을 읽습니다.
"""
from pathlib import Path

import pandas as pd

PROCESSED = Path(__file__).resolve().parent / "processed"
REAL = PROCESSED / "weekly.csv"
PRACTICE = PROCESSED / "practice_weekly.csv"
SUPPORTED_ITEMS = ["배추"]


class DataMissingError(ValueError):
    """필요한 주의 데이터가 없을 때 (예측을 멈추고 결측 구간을 알려 줌)."""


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
        raise FileNotFoundError("시세 데이터가 없습니다. 먼저 python -m data.make_practice_data 를 실행하세요.")
    df = pd.read_csv(path, parse_dates=["week"]).sort_values("week").reset_index(drop=True)
    for col in ("temp", "rain"):  # 기상 데이터가 없어도 동작
        if col not in df:
            df[col] = float("nan")
    return df


def week_of(date: str) -> pd.Timestamp:
    """날짜가 속한 주의 월요일."""
    d = pd.Timestamp(date)
    return (d - pd.Timedelta(days=d.dayofweek)).normalize()


def check_item(item: str):
    if item not in SUPPORTED_ITEMS:
        raise ValueError(f"지원하지 않는 품목입니다: {item} (지원 품목: {', '.join(SUPPORTED_ITEMS)})")


def check_recent(df: pd.DataFrame, base_week: pd.Timestamp, need_weeks: int = 8):
    """기준 주와 직전 need_weeks 주가 모두 있는지 확인. 없으면 결측 구간을 알려 주고 멈춤."""
    last = df["week"].max()
    if base_week > last:
        raise DataMissingError(f"기준 주({base_week.date()}) 데이터가 아직 없습니다. 마지막 수집 주: {last.date()}")
    expected = pd.date_range(end=base_week, periods=need_weeks, freq="W-MON")
    missing = [w for w in expected if w not in set(df["week"])]
    if missing:
        span = f"{missing[0].date()} ~ {missing[-1].date()}" if len(missing) > 1 else f"{missing[0].date()}"
        raise DataMissingError(f"데이터 누락으로 예측을 중단했습니다. 결측 구간: {span} ({len(missing)}주)")


def recent(base_date: str, weeks: int = 26) -> list[dict]:
    """기준 주까지 최근 weeks 주 시세 (화면 그래프용)."""
    df = load()
    end = week_of(base_date)
    part = df[(df["week"] <= end) & (df["week"] > end - pd.Timedelta(weeks=weeks))]
    return [{"week": w.strftime("%Y-%m-%d"), "price": float(p), "volume_ton": float(v)}
            for w, p, v in zip(part["week"], part["price"], part["volume_ton"])]


def summary() -> dict:
    """/data/sync 응답: 데이터 범위와 빠진 주."""
    df = load()
    full = pd.date_range(df["week"].min(), df["week"].max(), freq="W-MON")
    missing = [w.strftime("%Y-%m-%d") for w in full if w not in set(df["week"])]
    return {"source": "practice" if is_practice() else "real", "file": data_path().name,
            "weeks": len(df), "first_week": df["week"].min().strftime("%Y-%m-%d"),
            "last_week": df["week"].max().strftime("%Y-%m-%d"), "missing_weeks": missing}
