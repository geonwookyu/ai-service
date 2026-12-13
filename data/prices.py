"""시세 데이터 읽기 (모델·서버·평가가 함께 씀). (C1 데이터 / 예시 작성: 백엔드, 실데이터 연결: 프론트·데이터)

읽는 순서
  1) data/processed/train.csv   일별 실데이터 (가락시장 가격 + 해남 기상, data/update_live.py 가 매일 갱신)
                                → 월요일 시작 주로 묶어 사용 (가격·기온 = 주 평균, 강수 = 주 합계)
     + data/processed/nongnet_weekly.csv 의 주간 거래량(volume_ton)만 같은 주에 붙임 (C1 팀원 수집, 농넷)
       가격은 가락시장 값을 그대로 쓰고, 거래량 자료가 없는 주는 빈칸
  2) data/processed/practice_weekly.csv  연습용
"""
from pathlib import Path

import pandas as pd

PROCESSED = Path(__file__).resolve().parent / "processed"
VOLUME = PROCESSED / "nongnet_weekly.csv"  # 농넷 주간 거래량 (C1 팀원 수집)
DAILY = PROCESSED / "train.csv"           # 일별 실데이터 (update_live.py 가 갱신)
REAL = DAILY                              # update_live.py 호환용 이름
PRACTICE = PROCESSED / "practice_weekly.csv"
SUPPORTED_ITEMS = ["배추"]


class DataMissingError(ValueError):
    """필요한 주의 데이터가 없을 때 (예측을 멈추고 결측 구간을 알려 줌)."""


def data_path() -> Path | None:
    for path in (DAILY, PRACTICE):
        if path.exists():
            return path
    return None


def is_practice() -> bool:
    return data_path() == PRACTICE


def load() -> pd.DataFrame:
    path = data_path()
    if path is None:
        raise FileNotFoundError("시세 데이터가 없습니다. 먼저 python -m data.make_practice_data 를 실행하세요.")
    if path == DAILY:
        df = to_weekly(load_daily())
        if VOLUME.exists():                  # 거래량만 가져옴 (가격은 가락시장 그대로)
            vol = pd.read_csv(VOLUME, parse_dates=["week"])[["week", "volume_ton"]]
            df = df.merge(vol, on="week", how="left")
    else:
        df = pd.read_csv(path, parse_dates=["week"]).sort_values("week").reset_index(drop=True)
    for col in ("volume_ton", "temp", "rain"):  # 거래량·기상 데이터가 없어도 동작
        if col not in df:
            df[col] = float("nan")
    validate(df)
    return df


def validate(df: pd.DataFrame):
    """C1: 주간 데이터 기본 검사 (C1 팀원 작성, AI 지원 검토)."""
    if df.empty or df["week"].isna().any() or df["week"].duplicated().any():
        raise DataMissingError("주간 데이터가 비어 있거나 날짜가 누락·중복되었습니다.")
    if (df["week"].dt.dayofweek != 0).any():
        raise DataMissingError("주간 기준일은 월요일이어야 합니다.")
    for col in ("price", "volume_ton", "temp", "rain"):
        df[col] = pd.to_numeric(df[col], errors="raise")
        if df[col].isin([float("inf"), -float("inf")]).any():
            raise DataMissingError(f"비정상 수치: {col}")
    if (df["price"] <= 0).any() or (df["volume_ton"] < 0).any() or (df["rain"] < 0).any():
        raise DataMissingError("가격·거래량·강수량에 비정상 값이 있습니다.")


def load_daily() -> pd.DataFrame:
    return pd.read_csv(DAILY, parse_dates=["date"]).sort_values("date").reset_index(drop=True)


def to_weekly(daily: pd.DataFrame) -> pd.DataFrame:
    d = daily.copy()
    d["week"] = (d["date"] - pd.to_timedelta(d["date"].dt.dayofweek, unit="D")).dt.normalize()
    agg = {"price": "mean", "temp": "mean", "rain": "sum"}
    w = d.groupby("week").agg({k: v for k, v in agg.items() if k in d}).reset_index()
    w["price"] = w["price"].round(1)
    return w


def has_volume() -> bool:
    return bool(load()["volume_ton"].notna().any())


def week_of(date: str) -> pd.Timestamp:
    """기준일까지 "다 끝난" 마지막 주의 월요일.
    주 평균은 월~토 거래를 모두 묶은 값이라, 평일 기준일에 그 주 평균을 쓰면 아직 모르는 날의 가격이 섞임.
    → 토·일이면 그 주, 월~금이면 직전 주를 기준 주로 씀 (기준일 이후 정보 사용 방지)."""
    d = pd.Timestamp(date).normalize()
    monday = d - pd.Timedelta(days=d.dayofweek)
    return monday if d.dayofweek >= 5 else monday - pd.Timedelta(weeks=1)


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
    """기준 주까지 최근 weeks 주 시세 (주간 그래프용). 값이 없으면 None."""
    df = load()
    end = week_of(base_date)
    part = df[(df["week"] <= end) & (df["week"] > end - pd.Timedelta(weeks=weeks))]
    clean = lambda v: None if pd.isna(v) else float(v)
    return [{"week": w.strftime("%Y-%m-%d"), "price": clean(p), "volume_ton": clean(v), "temp": clean(t)}
            for w, p, v, t in zip(part["week"], part["price"], part["volume_ton"], part["temp"])]


def recent_daily(base_date: str, days: int = 30) -> list[dict]:
    """기준일까지 최근 days 일 거래일 시세 (가격 화면용). 일별 데이터가 없으면 주간 값을 대신 씀."""
    end = pd.Timestamp(base_date)
    if DAILY.exists() and data_path() == DAILY:
        d = load_daily()
        part = d[(d["date"] <= end) & (d["date"] > end - pd.Timedelta(days=days))]
        return [{"date": x.strftime("%Y-%m-%d"), "price": float(p)} for x, p in zip(part["date"], part["price"])]
    return [{"date": r["week"], "price": r["price"]} for r in recent(base_date, max(days // 7, 2))]


def summary() -> dict:
    """/data/sync 응답: 데이터 범위와 빠진 주."""
    df = load()
    full = pd.date_range(df["week"].min(), df["week"].max(), freq="W-MON")
    missing = [w.strftime("%Y-%m-%d") for w in full if w not in set(df["week"])]
    return {"source": "practice" if is_practice() else "real", "file": data_path().name,
            "has_volume": bool(df["volume_ton"].notna().any()),
            "weeks": len(df), "first_week": df["week"].min().strftime("%Y-%m-%d"),
            "last_week": df["week"].max().strftime("%Y-%m-%d"), "missing_weeks": missing}
