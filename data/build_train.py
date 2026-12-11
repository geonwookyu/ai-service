"""담당: 프론트·데이터(karo-oo). 공개 가격표와 관측표 정리, Codex 작성 보조."""
import argparse
import calendar
from datetime import date
from pathlib import Path
from tempfile import NamedTemporaryFile

import pandas as pd

from data.make_practice_data import days_to_next_holiday

RAW = Path(__file__).resolve().parent / "raw"
OUT = RAW.parent / "processed" / "train.csv"
YEARS = (2023, 2024, 2025)


def page(kind, year):
    from bs4 import BeautifulSoup  # 원본 HTML로 재생성할 때만 필요

    return BeautifulSoup((RAW / f"{kind}-{year}.html").read_bytes(), "html.parser",
                         from_encoding="utf-8")


def price_days(year):
    soup = page("garak", year)
    prices = {}
    for tr in soup.select("table tbody tr"):
        fields = [td.get_text(strip=True) for td in tr.select("td")]
        if len(fields) != 6 or fields[1:5] != ["가락시장", "배추", "10키로망대", "상"]:
            continue
        day = date.fromisoformat(fields[0].replace(".", "-"))
        price = int(fields[5].replace(",", ""))
        if day.year != year or day in prices or price <= 0:
            raise ValueError(f"가격 날짜·중복·단위 확인 필요: {fields}")
        prices[day] = price / 10
    if {d.month for d in prices} != set(range(1, 13)):
        raise ValueError(f"{year}년 가격표에서 누락된 달이 있습니다.")
    return prices


def weather_days(year, kind):
    return parse_weather(page(kind, year), year, kind, range(1, 13))


def parse_weather(soup, year, kind, months):
    for field, expected in {"stn": "261", "yy": str(year), "obs": "07" if kind == "temp" else "21"}.items():
        selected = soup.select_one(f"select[name={field}] option[selected]")
        if selected is None or selected.get("value") != expected:
            raise ValueError(f"{year} {kind}: 관측소·연도·요소를 확인하세요.")
    rows = soup.select("#weather_table tbody tr")
    values = {}
    for tr in rows:
        cells = [td.get_text(strip=True) for td in tr.select("td")]
        if len(cells) != 13 or not cells[0].endswith("일"):
            continue
        day = int(cells[0][:-1])
        for month, raw in enumerate(cells[1:], 1):
            if day <= calendar.monthrange(year, month)[1]:
                values[date(year, month, day)] = float(raw) if raw else None
    if len(values) != 365 + calendar.isleap(year):
        raise ValueError(f"{year} {kind}: 연간 관측표가 불완전합니다.")
    if kind == "rain":
        totals = next(tr for tr in soup.select("#weather_table tr") if "합계" in tr.get_text())
        reported = [td.get_text(strip=True) for td in totals.select("td, th")][1:]
        if len(reported) != 12:
            raise ValueError(f"{year}년 강수량 월합계를 확인하세요.")
        for month, raw in enumerate(reported, 1):
            if month not in months:
                continue
            daily = [v for d, v in values.items() if d.month == month and v is not None]
            if not raw or round(sum(daily), 1) != float(raw):
                raise ValueError(f"{year}-{month:02}: 일강수량과 월합계가 일치하지 않습니다.")
        # 공란 처리 기준은 data/README.md 참조. 음수 등의 별도 기호를 0으로 바꾸지 않음.
        return {d: 0.0 if v is None else v for d, v in values.items()}
    return values


def write_csv(frame, output):
    with NamedTemporaryFile(dir=output.parent, delete=False, suffix=".tmp") as tmp:
        tmp_path = Path(tmp.name)
    try:
        frame.to_csv(tmp_path, index=False, lineterminator="\n")
        tmp_path.replace(output)
    finally:
        tmp_path.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=OUT)
    output = parser.parse_args().output
    if output.exists() and pd.read_csv(output, usecols=["date"])["date"].max() > f"{max(YEARS)}-12-31":
        parser.error("더 최근 관측값이 있습니다. 과거 자료 재생성에는 별도 --output 파일을 지정하세요.")
    records = []
    for year in YEARS:
        temps = weather_days(year, "temp")
        rainfall = weather_days(year, "rain")
        for day, price in sorted(price_days(year).items()):
            if temps[day] is None:
                print(f"{day}: 일평균기온 결측으로 제외")
                continue
            if rainfall[day] < 0:
                raise ValueError(f"{day}: 기상 관측값을 확인하세요.")
            records.append((day, price, temps[day], rainfall[day], days_to_next_holiday(pd.Timestamp(day))))
    frame = pd.DataFrame(records, columns=["date", "price", "temp", "rain", "days_to_holiday"])
    write_csv(frame, output)
    print(f"{len(frame)}거래일 저장: {output}")


if __name__ == "__main__":
    main()
