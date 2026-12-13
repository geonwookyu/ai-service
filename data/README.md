# 배추 가격과 해남 기상 관측자료

`processed/train.csv`는 가락시장 배추 경락가격에 같은 날짜의 해남 관측값을 결합한 파일이다. 2026-12-07 배포본에는 2023-01-03~2026-12-05의 1,185거래일이 들어 있다. 2023~2025년 자료 908행에 2026년 자료 277행을 추가했다. `processed/practice_train.csv`는 기존 연습용 자료다.

| 열 | 값과 단위 |
|---|---|
| date | 경락가격이 공표된 거래일(한국 날짜) |
| price | 가락시장 배추 ‘상’ 등급의 10kg 망대 평균 경락가격을 10으로 나눈 값(원/kg) |
| temp | 해남 관측소(261)의 일평균기온(°C) |
| rain | 같은 관측소의 일강수량(mm) |
| days_to_holiday | 해당 날짜부터 다음 설날 또는 추석 당일까지 남은 달력 일수. 초기 자료는 팀 명절표, 자동 갱신은 한국 음력 1월 1일과 8월 15일을 양력으로 변환 |

2023~2025년 초기 가격 원자료는 914일이다. 가격이 없는 날은 추가하지 않았고, 가격은 있으나 해남 평균기온이 비어 있는 2023-06-12~06-17의 6일은 제외했다. 강수량은 연도별로 매달 공개된 일별 수치의 합과 월합계가 일치하는지 확인한 뒤, 일강수량 공란을 0으로 처리했다. 공란 자체가 관측기에서 측정한 0을 뜻하는 것은 아니다.

해남은 산지 날씨를 나타내기 위해 선택한 한 지점이다. 가락시장 가격에는 다른 산지 물량도 포함될 수 있다. 예측 기준일의 경락가격 공표 후 사용하는 일별 자료이며 장중 시세는 제공하지 않는다.

## 매일 갱신하기

수집기는 [KAMIS 가락시장 경락가격](https://www.kamis.or.kr/customer/price/market/period.do)의 공개 차트 JSON을 읽고, 같은 기간 가격표에서 배추·상 등급·10kg 망대 및 금액을 대조한다. 기온과 강수량은 기상청 날씨누리 해남(261) 관측표에서 읽는다. 두 곳 모두 별도 인증키가 필요 없다.

프로젝트 루트에서 가상환경에 기본 패키지와 수집용 패키지를 설치한 뒤 실행한다.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r data/requirements-update.txt
.\.venv\Scripts\python.exe -m data.update_live --dry-run
.\.venv\Scripts\python.exe -m data.update_live
.\data\install_daily.ps1
```

마지막 명령은 Windows 작업 스케줄러에 `AIService-Cabbage-Daily`를 등록한다. 해당 PC의 로그인 사용자 권한으로 매일 현지시각 정오에 실행한다. 서버에서 운영할 때는 앱과 같은 저장소·가상환경을 사용하는 스케줄러에서 `python -m data.update_live`를 하루 한 번 실행하면 된다.

- 한국시간 전날까지의 일자료를 대상으로 한다. 마지막 저장 거래일 30일 전부터 다시 대조해 휴장·자료 지연·기존 가격 정정을 처리한다. 더 오래된 정정은 `--since YYYY-MM-DD`로 재조회한다.
- 거래일이 없거나 기온이 결측인 날짜는 새로 넣지 않는다. 두 출처의 가격 불일치, 응답 형식 오류, 통신 실패가 발생하면 수집을 실패로 기록하고 기존 파일을 보존한다. 원천에서 행이 사라진 경우 기존 행은 자동 삭제하지 않는다.
- 검증이 끝나면 `data/processed/train.csv`를 한 번에 교체한다. 일일 수집 결과와 오류는 `data/runtime/update.log`에 남는다. 예약 작업은 로컬 데이터를 갱신하며 Git 커밋·푸시 및 모델 재학습은 별도로 수행한다.
- 앱은 새 세션의 기준일을 최근 90일 내 마지막 거래일로 설정한다. 이미 열어둔 가격 화면은 **최신 거래일**을 누르면 다시 조회한다.

## 초기 자료의 출처와 재생성

2026-12-07에 조회했다. 아래 링크는 2025년 자료다. 가격 조회 기간과 기상 조회 연도를 2023년, 2024년으로 바꾸면 같은 조건의 표를 확인할 수 있다.

| 자료 | 원본 표 | 저장할 파일명 |
|---|---|---|
| 서울특별시농수산식품공사 가락시장 경락가격, 한국농수산식품유통공사 KAMIS 제공 | [배추 10kg 망대 · 상 · 일별 평균가](https://www.kamis.or.kr/customer/price/market/period.do?action=daily&marketcode=1&itemcode=21100&productrankcode=1&startday=2025-01-01&endday=2025-12-31) | `garak-연도.html` |
| 기상청 날씨누리 해남 지상관측 | [일평균기온](https://www.weather.go.kr/w/weather/land/past-obs/obs-by-element.do?stn=261&yy=2025&obs=07) | `temp-연도.html` |
| 기상청 날씨누리 해남 지상관측 | [일강수량](https://www.weather.go.kr/w/weather/land/past-obs/obs-by-element.do?stn=261&yy=2025&obs=21) | `rain-연도.html` |

2023~2025년 초기 자료만 별도 파일로 재생성하려면 조회 결과 HTML 9개를 `data/raw/`에 저장하고 프로젝트 루트에서 아래를 실행한다. 품목·규격·등급, 날짜 중복과 월별 강수 합계를 검사한다. 원본 HTML은 Git 업로드 대상에서 제외한다.

```powershell
python -m pip install beautifulsoup4
python -m data.build_train --output data/raw/train-2023-2025.csv
```

예를 들어 2025-11-03의 원본 평균가는 10kg당 9,003원이며, CSV에는 900.3원/kg으로 기록돼 있다.

## 모델·서버가 이 데이터를 쓰는 방법 (통합: 백엔드)

`data/prices.py` 가 아래 순서로 찾아 **주 단위**로 맞춰 씁니다. 파일만 바꾸면 코드를 고칠 필요가 없습니다.

1. `processed/nongnet_weekly.csv` : 농넷 주간 집계 (C1 팀원 수집). 여기서 **거래량(volume_ton)만** 가져와 가락시장 주간 가격에 붙임
   - 받는 법 (C1 세현 작성): 농넷(https://www.nongnet.or.kr) → 빅데이터 → 사용자 직접분석 → 전국도매시장 경락정보에서
     2023~2026년 배추 거래자료를 연도별로 내려받은 뒤, 거래량·거래금액을 주(월요일 시작) 단위로 집계
   - 현재 범위: 2023-01-02 ~ 2026-11-30 (205주). 12월 이후 분은 같은 방법으로 받아 덮어쓰기 → `python -m ml.train`
2. `processed/train.csv` : 위의 일별 실데이터 (가락시장 가격 + 해남 기상). 월요일 시작 주로 묶음 → 가격·기온은 주 평균, 강수는 주 합계
3. `processed/practice_weekly.csv` : 연습용 (`python -m data.make_practice_data`)

`nongnet_weekly.csv` 형식 (거래량이 있으면 공급 위험 S2가 거래량 감소도 함께 봄):
```
week,price,volume_ton,temp,rain
2025-08-04,1416,2625,28.5,85.6
```

- 거래일이 하나도 없는 주는 "빠진 주"로 보고, 그 주가 포함된 기준일은 예측을 멈추고 결측 구간을 알려 줍니다 (D7). 현재 데이터에서는 2023-06-12 주(해남 기온 결측으로 제외된 6일)가 해당합니다.
- 데이터가 갱신되면 `python -m ml.train` 으로 다시 학습합니다 (자동 수집은 모델을 다시 학습하지 않음).
