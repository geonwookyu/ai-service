# 농산물 구매 최적화 AI Agent (실증: 김치 제조기업의 배추 구매)

AI 서비스 사례 연구 1 · 기말 프로젝트 · 팀 브로맨스

> 가격을 예측하고, 언제 얼마나 살지 계산하고, 근거를 보고서로 남깁니다. **숫자는 코드가, 설명은 LLM이, 결정은 사람이.**
> 지금 이 저장소는 **실데이터**(가락시장 배추 상품 일별 가격 + 해남 기상, 2023-01~현재, 매일 자동 갱신)로 데모 D1~D7이 처음부터 끝까지 돌아가는 상태입니다.
> 농넷 주간 거래량(2023-01 ~ 2026-11-30, C1 팀원 수집)을 가락시장 가격에 붙여 사용합니다.
> [역할별 할 일](docs/시작가이드.md) · [추적표](docs/추적표.md) · [서버 API 명세](docs/서버_API_명세.md) · [테스트 매뉴얼](docs/테스트_매뉴얼.md)

---

## 1. 구성

| 구분 | 기술 | 위치 |
|---|---|---|
| 화면 | Streamlit (메뉴 = 데모 D1~D7), 디자인 `ui/market.css` | `ui/app.py` |
| AI Agent 백엔드 | FastAPI | `app/` |
| DB | SQLite (파일 하나, 설치 불필요) | `app/db.py` → `app.db` |
| S1 가격 예측 | XGBoost, 1~4주 뒤 | `ml/predict.py` |
| S2 공급 위험 | 거래량 감소·가격 상승 중 강한 쪽 + 기상 규칙 | `ml/supply.py` |
| S3 구매 최적화 | 선형계획법 (scipy) | `logic/optimize.py` |
| S4 원가 | 산식 + 단가표 | `logic/cost.py` |
| S5 보고서 | Agent + RAG + 수치 검증 + LLM | `app/agent.py`, `app/report.py`, `rag/` |
| S6 성능 관리 | WAPE 감시, 재학습, 모델 저장소 | `ml/monitor.py`, `ml/models/` |
| C7 승인·거절 | 승인 게이트, 거절 규칙, 호출 로그 | `app/main.py`, `app/agent.py` |
| 데이터 | KAMIS 가락시장 경락가 + 기상청 해남 관측, 매일 갱신 | `data/update_live.py`, `data/processed/train.csv` |
| 평가 | M1~M4 | `eval/` |

```
화면(ui) → Agent(app) → 도구 호출(코드): 예측 → 공급 위험 → 최적화 → 원가 → 근거 검색
                      → LLM은 설명 문장만 → 수치 검증 → 승인 대기 → 담당자 승인 → DB 기록
```

## 2. 폴더

```
agri-buy-advisor/
├─ app/        Agent, 보고서·수치 검증, 도구 연결, API, DB, LLM 호출   (C5, C7)
├─ ml/         가격 예측, 공급 위험, 감시·재학습                      (C1, C2, C6)
│  └─ models/  모델 저장소 (버전별, 실행하면 생김)
├─ logic/      구매 최적화, 원가, 규칙·가상 공장 값(rules.yaml)         (C3, C4)
├─ rag/        근거 문서 검색, 문서 기반 답변                          (C5)
│  └─ docs/    검색할 자료 넣는 곳
├─ data/       주간 시세 읽기, 연습용 데이터 생성, 수집 예시            (C1)
├─ ui/         화면                                                   (C5)
├─ eval/       M1~M4 평가                                             (각 담당)
└─ docs/       추적표, API 명세, 테스트 매뉴얼, 시작 가이드
```

## 3. 실행 방법 (Windows PowerShell 기준)

```powershell
# 0) 코드 받기
git clone https://github.com/geonwookyu/ai-service.git
cd ai-service

# 1) 가상환경 (수업 때 만든 Python 3.11 환경을 써도 됩니다)
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 2) 설정 파일 (처음 한 번). 키가 없어도 LLM_PROVIDER=demo 그대로 두면 전체가 돌아갑니다
copy .env.example .env

# 3) 모델 학습 (처음 한 번, 데이터가 바뀌면 다시). 실데이터 data/processed/train.csv 를 자동으로 씀
python -m ml.train          # 2025-06-30 까지 학습 → 2025년 7월 이후(여름 급등기 포함)를 평가·감시에 사용

# (선택) 최신 시세·기상으로 갱신: 자세한 내용은 data/README.md
pip install -r data/requirements-update.txt
python -m data.update_live

# 4) 서버 켜기 (창 1) → http://localhost:8000/docs 에서 API 직접 실행
uvicorn app.main:app --reload --port 8000

# 5) 화면 켜기 (창 2, 가상환경 활성화 후)
streamlit run ui/app.py
```

**보고서·승인 메뉴**에서 기준일과 공장 조건을 확인하고 **보고서 만들기**를 누릅니다. 첫 접속 시 최신 거래일이 선택됩니다. **데모 날짜**는 2025-07-12이며, 기준 주는 거래가 끝난 마지막 주의 월요일입니다.

- **PDF 저장**으로 현재 보고서를 내려받습니다. 승인 또는 반려 후 다시 저장하면 처리 상태와 시각이 표시됩니다.
- **구매 계획·승인 이력**에서 최근 20건을 다시 열 수 있습니다. 화면의 기준일이나 공장 조건이 다르거나 기준일이 기록되지 않은 기존 보고서는 열람과 저장만 가능합니다.
- 근거는 기준일을 포함한 최근 90일 자료에서 중복을 제외하고 최대 3건까지 표시합니다. 관련 자료가 없으면 그 사실을 표시합니다.

각 기능만 따로 확인할 때 (서버 없이):
```powershell
python -m ml.predict          # S1 4주 예측
python -m ml.supply           # S2 공급 위험
python -m logic.optimize      # S3 구매 최적화
python -m logic.cost          # S4 원가
python -m rag.search          # S5 근거 검색 (근거 없으면 0건)
python -m ml.monitor          # S6 감시 → 재학습 (끝나면 python -m ml.train 으로 원래 모델 복구)
python -m eval.m1_prediction  # M1 예측 오차
python -m eval.m2_supply      # M2 경보 재현율
python -m eval.m3_cost        # M3 구매비용 절감률
python -m eval.m4_report      # M4 수치 일치율·출처 표시율, 거절 비율
```

## 4. 서버 기능 (API) - 기획서 11쪽

| ID | 엔드포인트 | 하는 일 |
|---|---|---|
| C1 | `POST /data/sync`, `GET /prices` | 데이터 점검, 그래프용 시세 |
| S1 | `POST /forecast/price` | 1~4주 뒤 가격과 구간 |
| S2 | `POST /forecast/supply` | 공급 위험 등급과 이유 |
| S3 | `POST /optimize/purchase` | 비용 최소 주차별 구매량 |
| S4 | `POST /simulate/cost` | 낙관·기준·비관 원가와 이익률 |
| S5 | `POST /rag/search`, `/agent/chat`, `/report`, `GET /report/{plan_id}` | 근거 검색, 질문 응답, 보고서 생성·재조회 |
| S6 | `GET /monitor/metrics`, `POST /model/retrain`, `GET /model/events` | 오차 감시, 재학습, 이력 |
| C7 | `POST /approval/{plan_id}`, `GET /history` | 승인·반려, 이력 |
| A3 | `GET /cost` | LLM 요청 1건당 비용 |

**안전장치 (기획서 12쪽):** 데이터 누락 시 예측 중단·결측 구간 표시 · 신뢰도 낮으면 비관 시나리오 안내 · 최적화 해가 없으면 풀어야 할 조건 반환 · 근거 없으면 "근거 없음" · 도구 결과에 없는 숫자는 차단 후 최대 2회 재생성 · 범위 밖·미지원 품목 거절 · 승인 전 확정 차단 · 모든 호출·승인 기록

요청·응답 예시와 오류 코드 → [`docs/서버_API_명세.md`](docs/서버_API_명세.md)

## 5. 테스트

[`docs/테스트_매뉴얼.md`](docs/테스트_매뉴얼.md) 순서대로 진행하고 결과(✅/❌)를 단톡방에 공유합니다.

| 단계 | 내용 |
|---|---|
| 1. 기능별 | 서버 없이 S1~S6 각각 |
| 2. 평가 | M1~M4 스크립트 |
| 3. API | `/docs` 화면에서 전체 API |
| 4. 실패·안전장치 | 데이터 누락, 해 없음, 단가 누락, 거절, 중복 승인, LLM 오류 대체 |
| 5. 화면 | D1~D7 메뉴 = 데모 리허설 |
| 6. 제출 전 | 최신 데이터·거래량·근거 문서 반영 후 다시 확인 |

### 실데이터 평가 결과 (2026-12-11 기준, 학습 마감 2025-06-30, 테스트 2025-07 ~ 2026-11)

- **M1 가격 예측:** 4주 뒤 WAPE 우리 모델 29.0% vs 직전 가격 유지 26.4% → **아직 기준선보다 나쁨** (거래량 추가 후에도 비슷, C1 개선 과제: 입력값 조정)
- **M2 공급 경보:** 재현율 48%, 정밀도 18% (거래량 감소·가격 상승·기상 규칙)
- **M3 구매비용:** 20주 백테스트 절감률 4.8% (구매비 + 보관비, 남은 재고는 마지막 주 시세로 차감)
- **M4 보고서:** 수치 검증 통과 20/20건, 출처 표시 19/20건(95%), 범위 밖 질문 거절 9/9건 (LLM 미연결, 정해진 문장 틀 기준). 2025-11-17 기준 보고서는 최근 90일 내 근거 자료가 없었습니다.

## 6. 함께 지킬 규칙

1. **자기 구성 요소 파일 위주로 작업**합니다. 다른 사람 파일을 고쳐야 하면 담당자에게 먼저 말합니다.
2. 함수 이름과 반환 형식은 `docs/인터페이스.md`를 지킵니다.
3. **숫자는 코드가, 문장은 LLM이.** LLM에게 계산이나 예측을 시키지 않습니다.
4. **API 키는 `.env`에만.** 코드나 GitHub에 올리지 않습니다.
5. AI 도구로 코드를 짜도 되지만, **자기 코드는 직접 설명할 수 있어야** 합니다 (평가 기준).
6. 파일 맨 위 주석에 **구성 요소 ID(C1~C7)와 코드 출처**를 적습니다.

## 7. 코드 출처 (제출 시 필수)

| 파일 | 구성 요소 | 출처 | 담당 |
|---|---|---|---|
| `data/build_train.py`, `data/update_live.py`, `data/install_daily.ps1` | C1 | 직접 작성 (Codex 보조) | 프론트·데이터 (karo-oo) |
| `data/prices.py`, `data/make_practice_data.py` | C1 | 직접 작성 | |
| `ml/features.py`, `ml/predict.py` | C1 | 직접 작성 | |
| `ml/train.py` | C1, C6 | 수업 9차시 XGBoost 코드 기반 확장 | |
| `ml/supply.py` | C2 | 직접 작성 | |
| `ml/monitor.py` | C6 | 직접 작성 | |
| `logic/optimize.py` | C3 | 직접 작성 (scipy linprog 사용) | |
| `logic/cost.py`, `logic/rules.yaml` | C4 | 직접 작성 | |
| `app/agent.py`, `app/tools.py`, `app/report.py` | C5 | 직접 작성 | |
| `app/main.py`, `app/db.py`, `app/schemas.py` | C5, C7 | 직접 작성 (서버 구조는 수업 24-2 참고) | |
| `app/llm.py`, `rag/ask.py` | C5 | 직접 작성 (프롬프트 구조 수업 13차시 참고) | |
| `rag/search.py` | C5 | 직접 작성 (수업 17-2·18-2 내용을 TF-IDF로 구현) | |
| `ui/app.py`, `ui/market.css` | C5 | 직접 작성 (Codex·Claude 보조) | 프론트 (karo-oo) 디자인, 백엔드 기능 연결 |
| `ui/purchase_report.py`, `ui/report.css`, `ui/report_pdf.py` | C5 | 직접 작성 (Codex 보조, PDF는 ReportLab 사용) | 프론트 (karo-oo) |
| `eval/*` | M1~M4 | 직접 작성 | |
| 외부 오픈소스 | | FastAPI, Streamlit, XGBoost, scikit-learn, scipy, pandas, OpenAI SDK | |

예시 코드는 백엔드 담당이 처음 작성했고, 각 담당자가 이어서 수정·설명합니다. 담당자 이름은 확정 후 채웁니다.

## 8. 제출 전 점검
- [ ] 최신 데이터로 갱신(`python -m data.update_live`) 후 `python -m ml.train`
- [x] 농넷 거래량 주간 집계 추가 (`data/processed/nongnet_weekly.csv`, 12/13, 세현. 받는 법은 `data/README.md`). 12월 이후 분은 갱신 필요
- [ ] `rag/docs/_예시_가짜자료.md` 삭제, 실제 관측월보·뉴스 요약 넣기
- [ ] M1~M4를 실제 데이터로 다시 실행, GPT 단독 결과 채우기 (`python -m eval.gpt_only` 가 학교 LLM으로 자동 채움)
- [ ] 기획서의 MVP 단순화 항목(`docs/추적표.md` 아래 표)을 제출 문서에도 밝히기
- [ ] `.env`가 GitHub에 없는지 확인

## 9. 일정

| 날짜 | 할 일 |
|---|---|
| 12/11 (금) | 실제 데이터 반영, 각자 자기 구성 요소 실행 확인 |
| 12/13 (일) | 처음부터 끝까지 연결 테스트 = 데모 D1~D7 리허설 |
| 12/14 (월) | 코드 설명회 (각자 3분) |
| 12/16 (수) | M1~M4 결과 정리, 데모 영상 녹화 |
| 12/18 (금) | 문서·README·코드 출처 마무리 |
| 12/19 (토) 23:59 | 제출 |
