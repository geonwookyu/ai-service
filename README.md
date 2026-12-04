# 농산물 구매 의사결정 도우미 (실증 품목: 배추)

AI 서비스 사례 연구 1 · 기말 프로젝트 · 브로맨스 조

> 서비스 정의와 추적표는 기획서 확정 후 `docs/추적표.md`에 채웁니다.
> 지금 이 저장소는 **연습용(가짜) 데이터로 처음부터 끝까지 돌아가는 상태**입니다.
> 역할별 할 일 → `docs/시작가이드.md` · 서버 기능 → `docs/서버_API_명세.md` · 테스트 → `docs/테스트_매뉴얼.md`

---

## 1. 구성

| 구분 | 기술 | 위치 |
|---|---|---|
| 프론트 | Streamlit (파이썬으로 만드는 화면) | `ui/app.py` |
| 백엔드 | FastAPI | `app/main.py` |
| DB | SQLite (파일 하나, 설치 불필요) | `app/db.py` → `app.db` |
| 예측 모델 | XGBoost | `ml/` |
| 계산 규칙 | 파이썬 함수 + 설정 파일 | `logic/` |
| 문서 검색 (RAG) | 간단 검색 → FAISS로 교체 예정 | `rag/` |
| LLM | OpenAI 또는 로컬 (없어도 demo 모드로 동작) | `app/llm.py` |
| 평가 | 기준선·GPT 단독 비교 | `eval/` |

```
화면(ui) → 서버(app) → 예측(ml) / 계산(logic) / 검색(rag) → LLM은 설명 문장만 → 사람이 승인 → DB에 기록
```

## 2. 폴더

```
agri-buy-advisor/
├─ app/        서버, DB, LLM 호출, 입력·출력 형식       (백엔드)
├─ logic/      구매 수량 계산 규칙                      (백엔드)
├─ ui/         화면                                    (프론트)
├─ data/       데이터 받기·정리, 연습용 데이터 생성       (프론트)
├─ ml/         가격 예측 모델                          (AI)
├─ rag/        근거 문서 검색, 문서 기반 답변             (AI)
│  └─ docs/    검색할 자료 넣는 곳
├─ eval/       평가: 기준선·GPT 단독 비교, 비용 비교      (팀장)
└─ docs/       추적표, 함수 약속, 시작 가이드             (팀장)
```

## 3. 실행 방법 (Windows PowerShell 기준)

```powershell
# 0) 코드 받기
git clone <저장소 주소>
cd agri-buy-advisor      # 받은 저장소 폴더로 이동 (저장소 이름과 같음)

# 1) 가상환경 (수업 때 만든 Python 3.11 환경을 써도 됩니다)
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 2) 설정 파일 만들기 (처음 한 번)
copy .env.example .env
#    → 키가 없어도 LLM_PROVIDER=demo 그대로 두면 전체가 돌아갑니다

# 3) 연습용 데이터 만들고 모델 학습 (처음 한 번, 진짜 데이터가 생기면 다시)
python -m data.make_practice_data
python -m ml.train

# 4) 서버 켜기 (창 1)
uvicorn app.main:app --reload --port 8000
#    → http://localhost:8000/docs 에서 API 직접 실행 가능

# 5) 화면 켜기 (창 2, 가상환경 활성화 후)
streamlit run ui/app.py
```

각 기능만 따로 확인할 때:
```powershell
python -m ml.predict        # 예측
python -m logic.advise      # 구매 수량 계산
python -m rag.search        # 문서 검색 (근거 없으면 0건)
python -m rag.ask           # 문서 근거 답변
python -m eval.m_prediction # 예측 오차 비교표
python -m eval.m_cost       # 구매 총비용 비교
```

## 4. 서버 기능 (API)

| 엔드포인트 | 하는 일 | 숫자를 만드는 곳 | LLM |
|---|---|---|---|
| `POST /predict` | 7일 뒤 가격 예측 + 범위 | `ml/` 예측 모델 | 없음 |
| `GET /prices` | 기준일까지 최근 가격 (그래프용) | `data/` | 없음 |
| `POST /advise` | 예측 → 수량 계산 → 원인 자료 검색 → 보고서 문장 → 숫자 검증 → 승인 대기로 저장 | `ml/` + `logic/` | 보고서 문장만 |
| `POST /approve` | 담당자 승인/반려 (한 번만 가능) | - | 없음 |
| `GET /history` | 제안·승인 이력 | DB | 없음 |
| `POST /ask` | 자료 근거로 답하기, 근거 없으면 거절 | `rag/` 검색 | 답변 문장만 |
| `GET /cost` | LLM 요청 1건당 평균 비용 | DB | 없음 |

**안전장치:** 근거 없으면 거절 · 승인 전에는 확정 안 됨 · 보고서 숫자가 계산 결과와 다르면 정해진 문장으로 대체 · LLM 오류 시에도 서버는 계속 동작 · 데이터 부족·잘못된 입력은 오류 메시지로 안내

- 요청·응답 예시, 오류 코드 → **[`docs/서버_API_명세.md`](docs/서버_API_명세.md)**
- 서버를 켜면 `http://localhost:8000/docs` 에서 바로 실행해 볼 수 있습니다

## 5. 테스트

**[`docs/테스트_매뉴얼.md`](docs/테스트_매뉴얼.md)** 순서대로 진행하고, 결과(✅/❌)를 단톡방에 공유합니다.

| 단계 | 내용 |
|---|---|
| 1. 기능별 | 서버 없이 `python -m ...` 로 예측·계산·검색·평가 각각 확인 |
| 2. API | `/docs` 화면에서 7개 API 실행 |
| 3. 실패·안전장치 | 근거 없음 거절, 데이터 부족, 잘못된 입력, 중복 승인, LLM 오류 대체 |
| 4. 화면 | 탭 3개 동작, 승인 이력, 서버가 꺼졌을 때 |
| 5. 제출 전 | 진짜 데이터로 바꾼 뒤 다시 확인 |

## 6. 함께 지킬 규칙

1. **자기 폴더에서만 작업**합니다. 다른 폴더를 고쳐야 하면 담당자에게 먼저 말합니다.
2. 함수 이름과 입력·출력 형식은 `docs/인터페이스.md`를 지킵니다.
3. **숫자는 코드가, 문장은 LLM이.** LLM에게 계산이나 예측을 시키지 않습니다.
4. **API 키는 `.env`에만.** 코드나 GitHub에 올리지 않습니다.
5. AI 도구로 코드를 짜도 되지만, **자기 코드는 직접 설명할 수 있어야** 합니다 (평가 기준).
6. 파일 맨 위 주석에 **담당자와 코드 출처**를 적습니다.

## 7. 코드 출처 (제출 시 필수)

| 파일 | 출처 | 담당 |
|---|---|---|
| `app/*` | 직접 작성 (서버 구조는 수업 24-2 참고) | 백엔드 |
| `logic/advise.py`, `logic/rules.yaml` | 직접 작성 | 백엔드 |
| `ui/app.py` | 직접 작성 | 프론트 |
| `data/*` | 직접 작성 | 프론트 |
| `ml/train.py` | 수업 9차시 XGBoost 코드 기반 확장 | AI |
| `ml/features.py`, `ml/predict.py` | 직접 작성 | AI |
| `rag/search.py` | 직접 작성 (수업 17-2·18-2 내용을 TF-IDF로 구현) | AI |
| `rag/ask.py` | 직접 작성 (프롬프트 구조 수업 13차시 참고) | AI |
| `eval/*` | 직접 작성 | 팀장 |
| 외부 오픈소스 | FastAPI, Streamlit, XGBoost, scikit-learn, pandas, OpenAI SDK | |

예시 코드는 백엔드 담당이 처음 작성했고, 각 담당자가 이어서 수정·설명합니다. 담당자 이름은 확정 후 채웁니다.

## 8. 제출 전 점검
- [ ] 진짜 데이터(`data/processed/train.csv`)로 다시 학습 → 화면의 "연습용" 경고가 사라짐
- [ ] `rag/docs/_예시_가짜자료.md` 삭제
- [ ] `eval/` 결과를 진짜 데이터로 다시 뽑기, GPT 단독 결과 채우기
- [ ] `.env`가 GitHub에 없는지 확인

## 9. 일정

| 날짜 | 할 일 |
|---|---|
| 12/10 (수) | 각자 기능이 가짜 데이터라도 자기 폴더에서 동작 |
| 12/13 (토) | 처음부터 끝까지 연결 테스트 |
| 12/14 (일) | 코드 설명회 (각자 3분) |
| 12/16 (화) | 평가 결과 정리 |
| 12/19 (토) 23:59 | 제출 |
