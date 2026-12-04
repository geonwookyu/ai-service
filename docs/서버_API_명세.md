# 서버 API 명세

- 서버 주소: `http://localhost:8000`
- 자동 문서(직접 실행 가능): `http://localhost:8000/docs` ← 제출 문서의 "API 목록"으로 캡처해서 사용
- 아래 응답 예시는 **연습용 데이터**로 실제 실행한 결과입니다. 진짜 데이터로 바꾸면 숫자만 달라집니다.
- 모든 응답 헤더에 처리 시간 `X-Process-Time-ms` 가 붙습니다.

## 한눈에 보기

| 엔드포인트 | 하는 일 | 숫자를 만드는 곳 | LLM 사용 |
|---|---|---|---|
| `POST /predict` | 7일 뒤 가격 예측 + 범위 | `ml/` 예측 모델 | 없음 |
| `GET /prices` | 기준일까지 최근 가격 (그래프용) | `data/` 파일 조회 | 없음 |
| `POST /advise` | 구매 제안 만들기 (승인 대기 상태로 저장) | `ml/` + `logic/` | 보고서 문장만 |
| `POST /approve` | 담당자 승인·반려 | - | 없음 |
| `GET /history` | 제안·승인 이력 | DB 조회 | 없음 |
| `POST /ask` | 자료 근거로 답하기, 근거 없으면 거절 | `rag/` 검색 | 답변 문장만 |
| `GET /cost` | LLM 요청 1건당 평균 비용 | DB 조회 | 없음 |

---

## 1. `POST /predict` — 7일 뒤 가격 예측

**요청**
```json
{ "base_date": "2025-11-03" }
```

**응답 (200)**
```json
{
  "base_date": "2025-11-03",
  "target_date": "2025-11-10",
  "current_price": 1170.0,
  "pred": 1211.0,
  "low": 1141.0,
  "high": 1314.0,
  "unit": "원/kg",
  "model_version": "xgb-202612041653",
  "is_dummy": true
}
```
| 필드 | 뜻 |
|---|---|
| `current_price` | 기준일(또는 직전 거래일) 가격 |
| `pred` | 7일 뒤 예측 가격 |
| `low`, `high` | 예측 범위 (검증 기간 오차의 하위 10% ~ 상위 90%) |
| `is_dummy` | `true` = 연습용 데이터로 학습했거나 모델이 없어 가짜 값 |

**오류**
| 상황 | 코드 | 메시지 |
|---|---|---|
| 기준일 이전 데이터가 4주 미만 | 422 | `예측할 수 없습니다: 입력값을 만들 데이터가 부족합니다 ...` |
| 날짜 형식이 틀림 (예: `"bad"`) | 422 | `예측할 수 없습니다: ...` |

---

## 2. `GET /prices` — 최근 가격

**요청** `GET /prices?base_date=2025-11-03&days=7`

**응답 (200)**
```json
{
  "is_practice": true,
  "rows": [
    { "date": "2025-10-28", "price": 1118.0 },
    { "date": "2025-10-29", "price": 1149.0 },
    { "date": "2025-11-03", "price": 1170.0 }
  ]
}
```
- 거래가 없는 날(일요일 등)은 빠집니다. `is_practice: true` 면 연습용 데이터입니다.
- 데이터 파일이 없으면 404.

---

## 3. `POST /advise` — 구매 제안

**처리 순서** (각 단계가 누구의 일인지가 평가 기준 B2의 핵심)
1. 예측 (`ml/predict.py`) — 코드
2. 구매 수량·비용 계산 (`logic/advise.py`, 규칙은 `logic/rules.yaml`) — 코드
3. 가격 변동 원인 자료 검색 (`rag/search.py`) — 코드
4. 보고서 문장 작성 (`app/llm.py`) — **LLM**. 1~3의 숫자만 인용
5. **숫자 검증**: 문장 속 숫자가 1~3 결과에 없는 숫자면 버리고 정해진 문장 틀 사용
6. DB에 `pending`(승인 대기)으로 저장

**요청**
```json
{ "base_date": "2025-11-03", "stock_kg": 2000, "weekly_usage_kg": 7000 }
```

**응답 (200)** (일부 생략)
```json
{
  "proposal_id": 1,
  "prediction": { "...": "/predict 응답과 같음" },
  "qty_kg": 5000.0,
  "cost_won": 5850000.0,
  "reasons": ["이번 주 사용량 7,000kg, 현재 재고 2,000kg"],
  "evidence": [
    { "title": "[예시] 형식 확인용 가짜 자료 - 실제 자료 아님", "source": "템플릿 예시",
      "date": "2025-11-03", "snippet": "..." }
  ],
  "report": "7일 뒤 가격은 1,211원/kg(범위 1,141~1,314)으로 현재 1,170원/kg 대비 3.5% 변동이 예상됩니다. 제안 구매량은 5,000kg, 예상 비용은 5,850,000원입니다. 최종 구매는 담당자 승인 후 확정됩니다.",
  "confidence": "medium",
  "needs_review": true,
  "status": "pending"
}
```
| 필드 | 뜻 |
|---|---|
| `qty_kg`, `cost_won` | 제안 구매량과 예상 비용 (계산 코드가 만든 값) |
| `reasons` | 계산 이유. 예측 상승률이 기준(`rise_threshold_pct`) 이상이면 "미리 구매" 이유가 추가됨 |
| `evidence` | 원인 자료. 못 찾으면 빈 목록 + `reasons`에 "근거 없음" |
| `confidence` | 예측 범위 폭으로 정함: 10% 미만 high, 20% 미만 medium, 그 이상 low |
| `needs_review` | 항상 `true` — 사람이 승인해야 확정 |

**오류**
| 상황 | 코드 |
|---|---|
| 예측할 데이터가 부족 | 422 (`예측할 수 없어 제안을 만들지 않았습니다: ...`) |
| `stock_kg` 가 음수, `weekly_usage_kg` 가 0 이하 | 422 (입력 검사) |

---

## 4. `POST /approve` — 승인·반려

**요청**
```json
{ "proposal_id": 1, "decision": "approved", "approver": "구매 담당자", "comment": "확인" }
```
- `decision`: `approved` 또는 `rejected` 만 허용

**응답 (200)**
```json
{ "proposal_id": 1, "status": "approved" }
```

**오류**
| 상황 | 코드 | 메시지 |
|---|---|---|
| 없는 제안 번호 | 404 | `해당 제안이 없습니다.` |
| 이미 승인·반려된 제안 | 409 | `이미 처리된 제안입니다 (현재 상태: approved).` |
| `decision` 값이 틀림 | 422 | 입력 검사 오류 |

---

## 5. `GET /history` — 제안·승인 이력

**응답 (200)**
```json
[
  { "id": 1, "created_at": "2026-12-04T17:04:36", "status": "approved",
    "approver": "구매 담당자", "decided_at": "2026-12-04T17:04:36" }
]
```
최근 20건, 최신순. `status`: `pending`(대기) / `approved` / `rejected`

---

## 6. `POST /ask` — 자료 근거로 답하기

**요청**
```json
{ "question": "이번 주 배추 가격이 오르는 이유는?" }
```

**응답 — 근거를 찾은 경우 (200)**
```json
{
  "answer": "관련 자료 요약: ...",
  "found": true,
  "sources": [ { "title": "...", "source": "...", "date": "2025-11-03", "snippet": "..." } ],
  "is_dummy": true
}
```

**응답 — 근거가 없는 경우 (200, 거절)**
```json
{ "answer": "자료에서 근거를 찾을 수 없습니다. (근거 없음)", "found": false, "sources": [], "is_dummy": false }
```
- 근거 판단 기준: `rag/search.py` 의 `MIN_SCORE` (유사도). 질문 20개 평가로 조정
- `LLM_PROVIDER=demo` 이거나 LLM 오류면 `answer`는 찾은 자료를 이어 붙인 요약

---

## 7. `GET /cost` — 요청 1건당 비용

**응답 (200)**
```json
{ "n": 12, "avg_cost": 0.84, "avg_in": 612.3, "avg_out": 145.0, "avg_ms": 1830.5 }
```
| 필드 | 뜻 |
|---|---|
| `n` | 성공한 LLM 호출 수 |
| `avg_cost` | 1건당 평균 비용 (원) = 토큰 × `.env`의 단가 |
| `avg_in`, `avg_out` | 평균 입력·출력 토큰 |
| `avg_ms` | 평균 응답 시간 (밀리초) |

- demo 모드에서는 LLM을 부르지 않아 값이 비어 있습니다 (`n: 0`).
- 위 예시 숫자는 형식 설명용입니다. 실제 값은 LLM을 연결해 측정합니다.
