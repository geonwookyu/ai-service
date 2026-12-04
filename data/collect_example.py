"""진짜 데이터 받기 예시 (틀). (담당: 프론트 겸 데이터)

방법 1 (추천, 키 없이): 공공데이터포털에서 가락시장 가격 "파일 데이터(CSV)"를 내려받아 data/raw/ 에 넣기
방법 2: 공공데이터포털 / 기상청 API 허브에서 API 키를 받아 아래 함수로 호출하기
         (주소와 파라미터 이름은 각 API 상세 페이지의 "요청 변수" 표를 보고 채우세요)

최종 목표: 아래 열을 가진 data/processed/train.csv 만들기
  date, price, temp, rain, days_to_holiday
  - price : 하루 1개 값 (원/kg). 시장·품목·등급·단위를 하나로 고정
  - temp, rain : 주산지 관측소의 일평균 기온, 일강수량
  - days_to_holiday : data/make_practice_data.py 의 days_to_next_holiday() 를 그대로 쓰면 됨

실행: python -m data.collect_example
"""
import os
from pathlib import Path

import pandas as pd
import requests

RAW = Path(__file__).resolve().parent / "raw"


def fetch_api(url: str, params: dict) -> dict:
    """공통 API 호출. 키는 .env 에서 읽습니다 (코드에 직접 쓰지 않기)."""
    params = {**params, "serviceKey": os.getenv("DATA_GO_KR_KEY", ""), "type": "json"}
    r = requests.get(url, params=params, timeout=30)
    r.raise_for_status()
    return r.json()


def build_train_from_raw():
    """data/raw 의 원본 CSV를 읽어 train.csv 로 정리하는 자리 (원본 형식에 맞게 채우기)."""
    files = list(RAW.glob("*.csv"))
    if not files:
        print("[안내] data/raw 에 원본 CSV가 없습니다. 공공데이터포털에서 받아 넣어 주세요.")
        return
    for f in files:
        df = pd.read_csv(f, encoding="utf-8-sig", nrows=5)
        print(f"\n== {f.name}\n열 이름: {list(df.columns)}\n{df.head()}")
    print("\n[다음 단계] 위 열 이름을 보고 날짜·가격 열을 골라 date, price 로 바꾸는 코드를 아래에 작성하세요.")


if __name__ == "__main__":
    build_train_from_raw()
