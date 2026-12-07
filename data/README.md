# 배추 가격과 해남 기상 관측자료

`processed/train.csv`는 2023-01-03부터 2025-12-31까지 가락시장 배추 경락가격에 같은 날짜의 해남 관측값을 결합한 파일이다. 2023년 300일, 2024년 306일, 2025년 302일로 총 908행이다. `processed/practice_train.csv`는 기존 연습용 자료다.

| 열 | 값과 단위 |
|---|---|
| date | 경락가격이 공표된 거래일(한국 날짜) |
| price | 가락시장 배추 ‘상’ 등급의 10kg 망대 평균 경락가격을 10으로 나눈 값(원/kg) |
| temp | 해남 관측소(261)의 일평균기온(°C) |
| rain | 같은 관측소의 일강수량(mm) |
| days_to_holiday | 해당 날짜부터 다음 설날 또는 추석 당일까지 남은 달력 일수. 팀의 기존 명절표 사용 |

가격 원자료는 914일이다. 가격이 없는 날은 추가하지 않았고, 가격은 있으나 해남 평균기온이 비어 있는 2023-06-12~06-17의 6일은 제외했다. 강수량은 연도별로 매달 공개된 일별 수치의 합과 월합계가 일치하는지 확인한 뒤, 일강수량 공란을 0으로 처리했다. 공란 자체가 관측기에서 측정한 0을 뜻하는 것은 아니다.

해남은 산지 날씨를 나타내기 위해 선택한 한 지점이다. 가락시장 가격에는 다른 산지 물량도 포함될 수 있다. 예측 기준일의 경락가격 공표 후 사용하는 일별 자료이며 장중 시세는 제공하지 않는다.

## 출처와 재생성

2026-12-07에 조회했다. 아래 링크는 2025년 자료다. 가격 조회 기간과 기상 조회 연도를 2023년, 2024년으로 바꾸면 같은 조건의 표를 확인할 수 있다.

| 자료 | 원본 표 | 저장할 파일명 |
|---|---|---|
| 서울특별시농수산식품공사 가락시장 경락가격, 한국농수산식품유통공사 KAMIS 제공 | [배추 10kg 망대 · 상 · 일별 평균가](https://www.kamis.or.kr/customer/price/market/period.do?action=daily&marketcode=1&itemcode=21100&productrankcode=1&startday=2025-01-01&endday=2025-12-31) | `garak-연도.html` |
| 기상청 날씨누리 해남 지상관측 | [일평균기온](https://www.weather.go.kr/w/weather/land/past-obs/obs-by-element.do?stn=261&yy=2025&obs=07) | `temp-연도.html` |
| 기상청 날씨누리 해남 지상관측 | [일강수량](https://www.weather.go.kr/w/weather/land/past-obs/obs-by-element.do?stn=261&yy=2025&obs=21) | `rain-연도.html` |

앱을 실행할 때는 저장소에 포함된 CSV를 그대로 사용한다. 재생성하려면 조회 결과 HTML 9개를 `data/raw/`에 저장하고 프로젝트 루트에서 아래를 실행한다. 품목·규격·등급, 날짜 중복과 월별 강수 합계를 검사한 뒤 `data/processed/train.csv`를 교체한다. 원본 HTML은 Git 업로드 대상에서 제외한다.

```powershell
python -m pip install beautifulsoup4
python -m data.build_train
```

예를 들어 2025-11-03의 원본 평균가는 10kg당 9,003원이며, CSV에는 900.3원/kg으로 기록돼 있다.
