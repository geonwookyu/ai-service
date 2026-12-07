"""담당: 프론트·데이터(karo-oo). KAMIS 가격과 기상청 해남 일자료 증분 수집. Codex 작성 보조."""
import argparse
import logging
import sys
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from logging.handlers import RotatingFileHandler
from pathlib import Path

import numpy as np
import pandas as pd
import requests
from bs4 import BeautifulSoup
from filelock import FileLock
from korean_lunar_calendar import KoreanLunarCalendar
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from data.build_train import parse_weather, write_csv
from data.prices import REAL

KST = timezone(timedelta(hours=9))
MARKET = "https://www.kamis.or.kr/customer/price/market/period.do"
WEATHER = "https://www.weather.go.kr/w/weather/land/past-obs/obs-by-element.do"
COLUMNS = ["date", "price", "temp", "rain", "days_to_holiday"]
LOG = logging.getLogger(__name__)


@lru_cache(maxsize=16)
def holidays(year):
    converter = KoreanLunarCalendar()
    result = []
    for month, day in ((1, 1), (8, 15)):
        if not converter.setLunarDate(year, month, day, False):
            raise ValueError(f"{year}년 음력 변환 지원 범위를 확인하세요.")
        result.append(date.fromisoformat(converter.SolarIsoFormat()))
    return tuple(result)


def holiday_distance(day):
    upcoming = next((h for h in holidays(day.year) if h >= day), None)
    if upcoming is None:
        upcoming = holidays(day.year + 1)[0]
    return (upcoming - day).days


def get(session, url, params):
    response = session.get(url, params=params, timeout=(8, 45))
    response.raise_for_status()
    return response


def market_prices(session, start, end):
    params = dict(marketcode=1, itemcode=21100, productrankcode=1,
                  startday=start.strftime("%Y.%m.%d"), endday=end.strftime("%Y.%m.%d"))
    chart = get(session, MARKET, dict(params, action="dailyChartByAjax")).json()
    caption = "".join(chart["caption"].split())
    if "(가락시장경락가격)배추/등급:상" != caption:
        raise ValueError(f"조회한 시장·품목·등급이 다릅니다: {caption}")
    labels = chart["categories"]
    series = [s["data"] for s in chart["data"] if str(s["name"]) == str(start.year)]
    dates = [start + timedelta(days=i) for i in range((end-start).days + 1)]
    if labels != [d.strftime("%m/%d") for d in dates] or len(series) != 1 or len(series[0]) != len(dates):
        raise ValueError("가격 JSON에서 조회 기간 또는 연도별 시계열이 누락됐습니다.")
    values = {}
    for day, price in zip(dates, series[0]):
        if type(price) not in (float, int) or not np.isfinite(price) or price < 0:
            raise ValueError(f"{day} 가격 JSON 오류")
        if price:
            values[day] = price

    # 차트에는 포장 단위가 없어 공개 가격표와 거래일·단위·금액을 대조한다.
    soup = BeautifulSoup(get(session, MARKET, dict(params, action="daily")).content,
                         "html.parser", from_encoding="utf-8")
    table = soup.select_one("#itemTable_1")
    if table is None or [x.get_text(strip=True) for x in table.select("thead th")] != [
            "일자", "시장", "품목", "단위", "등급", "평균가"]:
        raise ValueError("KAMIS 경락가격 표 형식이 바뀌었습니다.")
    checked = {}
    for tr in table.select("tbody tr"):
        cells = [td.get_text(strip=True) for td in tr.select("td")]
        if len(cells) == 1 and "데이터가 없습니다" in cells[0]:
            continue
        if len(cells) != 6 or cells[1:5] != ["가락시장", "배추", "10키로망대", "상"]:
            raise ValueError(f"가격표 행 또는 포장 단위 확인 필요: {cells[:5]}")
        day = date.fromisoformat(cells[0].replace(".", "-"))
        if day in checked:
            raise ValueError(f"중복 거래일: {day}")
        checked[day] = int(cells[5].replace(",", ""))
    if checked != values:
        raise ValueError("가격 JSON과 공개 가격표가 일치하지 않습니다.")
    return {day: value / 10 for day, value in values.items()}


def collect(session, start, end):
    records = []
    while start <= end:
        stop = min(end, date(start.year, 12, 31))
        prices = market_prices(session, start, stop)
        if prices:
            weather = {}
            for field, code in (("temp", "07"), ("rain", "21")):
                response = get(session, WEATHER, {"stn": 261, "yy": start.year, "obs": code})
                soup = BeautifulSoup(response.content, "html.parser", from_encoding="utf-8")
                weather[field] = parse_weather(soup, start.year, field, {d.month for d in prices})
            for day, price in prices.items():
                temp, rain = weather["temp"][day], weather["rain"][day]
                if temp is None:
                    LOG.warning("%s 해남 평균기온 미발표 또는 결측. 결합 보류", day)
                    continue
                if not np.isfinite([temp, rain]).all() or rain < 0:
                    raise ValueError(f"{day}: 기온·강수량 오류")
                records.append((day.isoformat(), price, temp, rain, holiday_distance(day)))
        start = stop + timedelta(days=1)
    return pd.DataFrame(records, columns=COLUMNS)


def update(output, since, dry_run):
    old = pd.read_csv(output)
    if list(old) != COLUMNS or old.empty or old["date"].duplicated().any():
        raise ValueError("기존 학습용 파일의 열 이름·날짜 중복을 확인하세요.")
    last = date.fromisoformat(old["date"].max())
    end = datetime.now(KST).date() - timedelta(days=1)
    start = since or max(date.fromisoformat(old["date"].min()), last - timedelta(days=30))
    if start > end or last > end:
        raise ValueError("기준 파일과 조회 시작일이 한국시간 어제 날짜 범위인지 확인하세요.")
    with requests.Session() as session:
        retries = Retry(total=2, backoff_factor=1, status_forcelist=[429, 502, 503, 504])
        session.mount("https://", HTTPAdapter(max_retries=retries))
        new = collect(session, start, end)
    if new.empty:
        raise ValueError("조회 구간에 결합할 가격·기상자료가 없습니다. 기존 파일을 유지합니다.")
    baseline = old.set_index("date")
    incoming = new.set_index("date")
    overlap = baseline.index.intersection(incoming.index)
    changed = int((baseline.loc[overlap] != incoming.loc[overlap]).any(axis=1).sum())
    added = len(incoming.index.difference(baseline.index))
    if (added or changed) and not dry_run:
        merged = pd.concat([baseline.drop(incoming.index, errors="ignore"), incoming]).sort_index()
        write_csv(merged.reset_index(), output)
    LOG.info("%s ~ %s KST 조회 | 신규 %d일, 정정 %d일 | 최신 거래일 %s | %s",
             start, end, added, changed, max(last.isoformat(), incoming.index.max()),
             "미리보기" if dry_run else f"총 {len(old) + added}행")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--since", type=date.fromisoformat, help="정정 재조회 시작일 YYYY-MM-DD")
    parser.add_argument("--dry-run", action="store_true", help="CSV를 쓰지 않고 차이 확인")
    args = parser.parse_args()
    state = Path(__file__).parent / "runtime"
    state.mkdir(exist_ok=True)
    handlers = [RotatingFileHandler(state / "update.log", maxBytes=500000, backupCount=2, encoding="utf-8")]
    if sys.stderr is not None:
        handlers.append(logging.StreamHandler())
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", handlers=handlers)
    try:
        with FileLock(str(state / "update.lock"), timeout=90):
            update(REAL, args.since, args.dry_run)
    except Exception:
        LOG.exception("갱신 실패")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
