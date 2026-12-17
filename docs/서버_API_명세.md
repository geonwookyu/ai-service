# 서버 API 명세 (기획서 11쪽 "도구 계약과 API 목록" 구현)

- 서버 주소: `http://localhost:8000`
- 자동 문서(직접 실행 가능): `http://localhost:8000/docs` ← 제출 문서의 "API 목록"으로 캡처해서 사용
- 아래 응답 예시는 형식 설명용입니다. 숫자는 데이터(실데이터 `data/processed/train.csv`)와 모델 버전에 따라 달라집니다. 실제 값은 `/docs`에서 실행해 확인하세요.
- **기준 주** = 기준일까지 거래가 다 끝난 마지막 주 (토·일이면 그 주, 월~금이면 직전 주). 주 평균에 기준일 이후 가격이 섞이지 않게 하기 위함.
- 요청 값을 비워 두면 데모 기본값을 씁니다: 기준일 `2025-07-12`(토, 07-07 주 거래가 끝난 날. 2025년 여름 급등 초입), 감시·재학습 `2025-11-24`, 가상 김치 공장(`logic/rules.yaml`).
- 모든 호출은 DB `api_log`에 기록되고, 응답 헤더에 처리 시간 `X-Process-Time-ms`가 붙습니다.

## 한눈에 보기

| ID | 엔드포인트 | 하는 일 | 숫자를 만드는 곳 | LLM |
|---|---|---|---|---|
| C1 | `POST /data/sync` | 데이터 다시 읽기, 빠진 주 점검 | `data/prices.py` | - |
| C1 | `GET /prices` | 최근 거래일 시세 (일별, 가격 화면용) | `data/prices.py` | - |
| C1 | `GET /prices/weekly` | 최근 주간 가격·거래량·기온 (위험 그래프용) | `data/prices.py` | - |
| C1·S1 | `POST /forecast/price` | 1~4주 뒤 가격과 구간 | `ml/predict.py` (XGBoost) | - |
| C2·S2 | `POST /forecast/supply` | 공급 위험 등급 | `ml/supply.py` (규칙) | - |
| C3·S3 | `POST /optimize/purchase` | 비용 최소 주차별 구매량 | `logic/optimize.py` (선형계획법) | - |
| C4·S4 | `POST /simulate/cost` | 낙관·기준·비관 원가와 이익률 (각 시나리오의 구매 계획대로 샀을 때) | `logic/cost.py` (산식) | - |
| C5·S5 | `POST /rag/search` | 근거 문서 검색 | `rag/search.py` | - |
| C5·S5 | `POST /agent/chat` | 질문 → 도구 선택·호출 → 설명, 범위 밖이면 거절 | `app/agent.py` | 설명 문장만 |
| C5·S5 | `POST /report` | 구매전략 보고서, 수치 검증, 승인 대기 저장 | `app/report.py` | 보고서 문장만 |
| C6·S6 | `GET /monitor/metrics` | 최근 8주 WAPE, 기준 초과 여부 | `ml/monitor.py` | - |
| C6·S6 | `POST /model/retrain` | 재학습, 더 좋을 때만 교체 | `ml/monitor.py` | - |
| C6 | `GET /model/events` | 재학습 이력 | DB | - |
| C7 | `POST /approval/{plan_id}` | 담당자 승인·반려 | DB | - |
| C7 | `GET /history` | 구매 계획·승인 이력 | DB | - |
| A3 | `GET /cost` | LLM 요청 1건당 평균 비용 | DB | - |

## 실패 응답 형식 (기획서 12쪽 "모르면 멈추고, 틀리면 막고")

```json
{ "detail": "이유 설명", "type": "오류 종류", "...": "종류별 추가 정보" }
```
| type | 코드 | 언제 | 추가 정보 |
|---|---|---|---|
| `data_missing` | 422 | 기준 주·직전 8주 중 빠진 주, 아직 수집 안 된 주 | detail에 결측 구간 또는 마지막 수집 주 |
| `infeasible` | 422 | 조건을 다 지키는 구매 계획이 없음 | `relax`: 풀어야 할 조건 목록 |
| `missing_price` | 422 | 단가표에 빈 값 | `missing`: 빠진 항목 |
| `bad_request` | 422 | 미지원 품목, 기간 1~4주 밖, 재학습 기준일이 너무 이름 | - |
| `not_ready` | 503 | 학습된 모델이 없음 | - |
| (FastAPI 기본) | 422 | 입력 형식 오류 (음수 재고, 잘못된 decision 등) | - |
| - | 404 / 409 | 없는 계획 / 이미 처리된 계획 | - |

---

## C1. `POST /data/sync`
수집된 파일(`train.csv` + 거래량 `nongnet_weekly.csv` → 연습용 순서)을 다시 읽고 빠진 주를 점검합니다. 매일 수집은 `python -m data.update_live`(프론트·데이터 담당)가 합니다.
```json
{ "source": "real", "file": "train.csv", "has_volume": false, "weeks": 205,
  "first_week": "2023-01-02", "last_week": "2026-12-07", "missing_weeks": ["2023-06-12"] }
```

## C1. `GET /prices?base_date=2025-07-12&days=30`
```json
{ "is_practice": false, "rows": [ { "date": "2025-07-11", "price": 1239.6 }, { "date": "2025-07-12", "price": 1329.1 } ] }
```
일별 데이터가 없고 주간 파일만 있으면 주 시작일을 `date`로 돌려줍니다.

## C1. `GET /prices/weekly?base_date=2025-07-12&weeks=26`
```json
{ "is_practice": false, "has_volume": false,
  "rows": [ { "week": "2025-07-07", "price": 957.4, "volume_ton": null, "temp": 28.3 } ] }
```

## S1. `POST /forecast/price`
요청
```json
{ "item": "배추", "base_date": "2025-07-14", "weeks": 4 }
```
응답 (200)
```json
{
  "item": "배추", "base_week": "2025-07-14", "current_price": 447.0, "unit": "원/kg",
  "weeks": [
    { "h": 1, "week": "2025-07-21", "pred": 504, "low": 456, "high": 585 },
    { "h": 2, "week": "2025-07-28", "pred": 522, "low": 463, "high": 598 },
    { "h": 3, "week": "2025-08-04", "pred": 566, "low": 510, "high": 684 },
    { "h": 4, "week": "2025-08-11", "pred": 723, "low": 597, "high": 862 }
  ],
  "confidence": "보통", "model_version": "xgb-20261210-191938", "is_dummy": true
}
```
- `low`~`high`: 예측값 ± 과거 평균 오차(`err_pct`, 검증 기간 WAPE). 낙관·비관 시나리오 가격으로도 씀
- `confidence`: 4주 뒤 구간 폭 ÷ 예측가 < 20% 높음, < 40% 보통, 그 이상 낮음
- 실패: `base_date: "2023-06-26"` → 422 `데이터 누락으로 예측을 중단했습니다. 결측 구간: 2023-06-12 (1주)`
- 실패: 아직 수집 안 된 주 → 422 `기준 주(…) 데이터가 아직 없습니다. 마지막 수집 주: …`
- 실패: `item: "무"` → 422 `지원하지 않는 품목입니다: 무 (지원 품목: 배추)`

## S2. `POST /forecast/supply`
요청 `{ "item": "배추", "base_date": "2025-07-12" }`
```json
{
  "item": "배추", "base_week": "2025-07-07", "level": "높음", "signal": "거래량+가격",
  "drop_pct": null, "price_rise_pct": 20.1, "hot_weeks": 2, "rain2_mm": 0,
  "volume_recent_ton": null, "volume_next_ton": null,
  "reasons": ["최근 2주 평균가가 이전 4주 평균보다 20.1% 상승",
              "최근 2주 중 2주가 주평균 28℃ 이상 (폭염)"],
  "is_dummy": false
}
```
거래량 자료(`nongnet_weekly.csv`)가 최근 6주 모두 있으면 `signal: "거래량+가격"`, `drop_pct`, `volume_next_ton`(최근 4주 추세 연장)이 채워집니다.
- 규칙(`logic/rules.yaml` → `supply`): [거래량 감소 30%↑ +2점, 15%↑ +1점]과 [가격 상승 20%↑ +2점, 10%↑ +1점] 중 큰 점수 + 폭염 +1점 + 폭우 +1점 → 2점↑ 높음, 1점 보통, 0점 낮음
- **거래량 자료가 없는 주** (예: 거래량 파일보다 최신 주): 가격 상승률만 사용. `signal: "가격(거래량 자료 없음)"`, `drop_pct: null`
- `volume_next_ton`: 최근 4주 추세를 1~2주 연장한 값 (MVP 단순화)

## S3. `POST /optimize/purchase`
요청 (회사 정보는 비우면 가상 공장 값)
```json
{ "base_date": "2025-07-14", "scenario": "기준", "stock_kg": 3000, "weekly_need_kg": 10000,
  "max_storage_kg": 25000, "holding_won_per_kg_week": 25 }
```
응답 (200, 일부)
```json
{
  "base_week": "2025-07-14", "scenario": "기준",
  "plan": [
    { "label": "이번 주", "week": "2025-07-14", "price": 447, "need_kg": 10000, "buy_kg": 22000.0, "end_stock_kg": 15000.0, "cost_won": 9834000 },
    { "label": "1주 뒤",  "week": "2025-07-21", "price": 504, "need_kg": 10000, "buy_kg": 0.0,     "end_stock_kg": 5000.0,  "cost_won": 0 },
    { "label": "2주 뒤",  "week": "2025-07-28", "price": 522, "need_kg": 10000, "buy_kg": 20000.0, "end_stock_kg": 15000.0, "cost_won": 10440000 },
    { "label": "3주 뒤",  "week": "2025-08-04", "price": 566, "need_kg": 10000, "buy_kg": 5000.0,  "end_stock_kg": 10000.0, "cost_won": 2830000 },
    { "label": "4주 뒤",  "week": "2025-08-11", "price": 723, "need_kg": 10000, "buy_kg": 0.0,     "end_stock_kg": 0.0,     "cost_won": 0 }
  ],
  "total_cost_won": 24229000, "baseline_cost_won": 26279000, "saving_pct": 7.8,
  "confidence": "보통", "note": null, "is_dummy": true
}
```
- 가격: 이번 주 = 현재가, 1~4주 뒤 = 예측가 (`scenario`: 낙관=예측×(1−평균 오차), 기준=예측, 비관=예측×(1+평균 오차))
- 총비용 = 구매비 + 보관비, 기준선 = 매주 필요량만 구매
- 예측 신뢰도가 "낮음"이면 `note`에 비관 시나리오 확인 안내
- 실패: `weekly_need_kg: 30000` → 422 `infeasible`, `relax: ["한 주 필요량+안전재고 30,000kg 가 저장 한도보다 큼 → 저장 한도를 30,000kg 이상으로"]`

## S4. `POST /simulate/cost`
요청 `{ "base_date": "2025-07-14" }` (단가 3개는 비우면 `rules.yaml` 단가표)
```json
{
  "base_week": "2025-07-14", "kimchi_kg": 33333, "delivery_price_won_per_kg": 4000,
  "scenarios": [
    { "scenario": "낙관", "cabbage_cost_won": 21644000, "unit_cost_won_per_kg": 3149, "margin_pct": 21.3 },
    { "scenario": "기준", "cabbage_cost_won": 23104000, "unit_cost_won_per_kg": 3193, "margin_pct": 20.2 },
    { "scenario": "비관", "cabbage_cost_won": 25214000, "unit_cost_won_per_kg": 3256, "margin_pct": 18.6 }
  ],
  "is_dummy": true
}
```
- 실패: `delivery_price_won_per_kimchi_kg: 0` → 422 `missing_price`, `단가가 빠져 원가를 계산하지 않았습니다: 납품 단가`

## S5. `POST /rag/search`
요청 `{ "query": "배추 가격이 오르는 이유" }` → `{ "found": true, "hits": [ { "title", "source", "date", "snippet", "score", "is_dummy" } ] }`
- 유사도가 `MIN_SCORE`(rag/search.py) 미만이면 `found: false`, 빈 목록

## S5. `POST /agent/chat`
요청 `{ "message": "다음 달 배추 얼마나 사 둘까?", "base_date": "2025-07-14" }`
```json
{
  "answer": "현재 447원/kg, 예측: 1주 뒤 504원(456~585), ... 추천 구매: 이번 주 22,000kg, 2주 뒤 20,000kg, 3주 뒤 5,000kg. 총비용 24,229,000원 (매주 필요량만 구매 대비 7.8% 절감).",
  "refused": false, "intents": ["price", "optimize"],
  "tools_used": ["forecast/price", "optimize/purchase"], "results": { "...": "도구 결과" }, "sources": []
}
```
- 의도 해석: 키워드 규칙 (가격 / 공급 / 구매량 / 원가 / 보고서 / 원인). 도구 순서 고정: 예측 → 공급 → 최적화 → 원가
- "보고서"가 들어가면 `/report`와 같은 처리 후 `plan_id` 반환
- 거절 (`refused: true`):
  - 범위 밖: `"삼성전자 주가 알려줘"` → `범위 밖 질문이라 답하지 않습니다. 지원 범위: ...`
  - 미지원 품목: `"양파 가격 알려줘"` → `'양파'은(는) 아직 지원하지 않는 품목입니다. ...`
  - 근거 없음: `"오늘 점심 뭐 먹지"` → `자료에서 근거를 찾을 수 없습니다 (근거 없음). ...`

## S5. `POST /report`
**처리 순서**: ① 예측 → ② 공급 위험 → ③ 최적화 → ④ 원가 (모두 코드) → ⑤ 근거 검색 → ⑥ LLM 보고서 문장 → ⑦ **수치 검증**: 도구 결과에 없는 숫자가 있으면 차단 후 최대 2회 재생성, 그래도 실패하면 수치 표만 → ⑧ `pending`으로 저장

요청 `{ "base_date": "2025-07-14" }` (회사 정보 선택)
```json
{
  "plan_id": 1,
  "forecast": { "...": "/forecast/price 결과" }, "supply": { "...": "" }, "plan": { "...": "" }, "cost": { "...": "" },
  "sources": [ { "title": "...", "source": "...", "date": "...", "snippet": "..." } ],
  "report": "배추 도매가는 현재 447원/kg이며 4주 뒤 723원/kg(구간 597~862원)으로 예측됩니다(신뢰도 보통). 공급 위험은 '높음'입니다: ... 총비용이 가장 낮은 구매 계획은 이번 주 22,000kg, 2주 뒤 20,000kg, 3주 뒤 5,000kg이며, 총비용 24,229,000원으로 매주 필요량만 사는 방식(26,279,000원) 대비 7.8% 절감이 예상됩니다. 기준 시나리오 이익률은 20.2%, 비관 시나리오는 18.6%입니다. 최종 구매는 담당자 승인 후 확정됩니다.",
  "report_source": "template", "blocked": [], "number_check_passed": true,
  "needs_review": true, "status": "pending"
}
```
| 필드 | 뜻 |
|---|---|
| `report_source` | `llm`(LLM 문장 통과) / `template`(demo 모드·LLM 오류 → 정해진 문장 틀) / `numbers_only`(3번 다 검증 실패) |
| `blocked` | 차단된 시도와 문제 숫자 목록 |
| `number_check_passed` | 최종 보고서의 숫자가 모두 도구 결과에 있는지 (M4) |
| 근거가 없을 때 | `sources: []`, 보고서 끝에 "(관련 근거 없음 ...)" |

## S6. `GET /monitor/metrics?base_date=2025-08-25`
```json
{
  "base_week": "2025-08-25", "model_version": "xgb-...", "model_cutoff": "2025-06-30",
  "window_weeks": 8, "pairs": 32, "wape": 0.353, "wape_by_h": { "1": 0.2573, "2": 0.3973, "3": 0.4041, "4": 0.3534 },
  "bias": -0.1896, "threshold": 0.2, "status": "기준 초과",
  "weekly": [ { "week": "2025-07-07", "wape": 0.0517 }, "..." ]
}
```
- 기준 주 직전 8주 동안 현재 모델이 냈던 1~4주 예측 vs 실제 가격. Bias 음수 = 과소예측 (급등을 놓침)
- 기준값 `WAPE_THRESHOLD = 0.20`(ml/monitor.py)은 예시. 실제 기준선 측정 후 확정

## S6. `POST /model/retrain`
요청 `{ "base_date": "2025-08-25" }`
```json
{
  "base_week": "2025-08-25", "compare_weeks": "2025-08-04 ~ 2025-08-25",
  "old_version": "xgb-...", "old_wape": 0.4366, "new_version": "xgb-...", "new_wape": 0.4116,
  "adopted": true, "decision": "새 모델 채택", "current_version": "xgb-..."
}
```
- 최근 4주는 비교용으로 남기고 그 전까지 데이터로 새 모델 학습 → 같은 4주에서 비교 → **더 좋을 때만 교체**
- 실패: 현재 모델의 학습 마감보다 이른 기준일 → 422 `현재 모델이 이미 ... 까지 학습했습니다.`
- 결과는 `model_events`에 기록 (`GET /model/events`)
- 테스트 후 원래 모델로 돌리려면 `python -m ml.train`

## C7. `POST /approval/{plan_id}`
요청 `{ "decision": "approved", "approver": "구매 담당자", "comment": "확인" }` (`decision`: approved / rejected)
```json
{ "plan_id": 1, "status": "approved" }
```
- 없는 번호 404 `해당 구매 계획이 없습니다.` · 이미 처리됨 409 `이미 처리된 계획입니다 (현재 상태: approved).`

## C7. `GET /history`
```json
[ { "plan_id": 1, "created_at": "2026-12-10T19:11:51", "base_week": "2025-07-14", "status": "approved",
    "approver": "구매 담당자", "comment": "", "decided_at": "2026-12-10T19:11:51" } ]
```

## A3. `GET /cost`
```json
{ "n": 12, "avg_cost": 0.84, "avg_in": 612.3, "avg_out": 145.0, "avg_ms": 1830.5 }
```
- LLM 호출 1건당 평균 비용(원) = 토큰 × `.env` 단가. demo 모드는 LLM을 부르지 않아 `n: 0` (위 숫자는 형식 예시)
