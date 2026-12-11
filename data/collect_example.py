"""실제 데이터 받기 예시 (틀). (C1 데이터)

과거 데이터(학습·평가): 농넷 전국도매시장 경락정보 → 주간 집계 (기획서 20쪽 집계 방법)
  - 김장·월동·봄·여름·고냉지배추, 배추 6개 품종
  - kg 단가 = 총거래금액 ÷ 총거래물량, 거래량·금액이 0 이하인 행 제외, 월요일 시작 주간 합계
  - 팀장님 재현 코드 analysis/price_baseline_2025.py 결과를 아래 형식으로 저장하면 됨
운영 데이터: 농식품부 실시간 경락 API (키는 .env 의 DATA_GO_KR_KEY), 기상: 기상청 API (KMA_API_KEY)

최종 목표: data/processed/weekly.csv  (이 파일이 생기면 모든 코드가 자동으로 실제 데이터를 씀)
  week,price,volume_ton,temp,rain
  2025-08-04,1416,2625,28.5,85.6
  - temp, rain 이 없으면 빈칸으로 둬도 동작 (기상 입력 없이 학습)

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
    """data/raw 의 원본 CSV를 읽어 weekly.csv 로 정리하는 자리 (원본 형식에 맞게 채우기)."""
    files = list(RAW.glob("*.csv"))
    if not files:
        print("[안내] data/raw 에 원본 CSV가 없습니다. 공공데이터포털에서 받아 넣어 주세요.")
        return
    for f in files:
        df = pd.read_csv(f, encoding="utf-8-sig", nrows=5)
        print(f"\n== {f.name}\n열 이름: {list(df.columns)}\n{df.head()}")
    print("\n[다음 단계] 위 열 이름을 보고 week, price, volume_ton (+temp, rain) 열로 바꿔 data/processed/weekly.csv 로 저장하세요.")


if __name__ == "__main__":
    build_train_from_raw()
