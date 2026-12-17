"""FastAPI 서버 = AI Agent 백엔드. 기획서 11쪽 "도구 계약과 API 목록"을 그대로 구현합니다. (예시 작성: 백엔드)

실행:  uvicorn app.main:app --reload --port 8000
문서:  http://localhost:8000/docs   (API 목록 = 제출 문서에 캡처로 사용 가능)

역할 분담 (평가 기준 B2): 숫자는 코드(ml/, logic/)가, 설명은 LLM이, 확정은 사람이(/approval) 합니다.
"""
import time

import pandas as pd

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

from app import db, tools
from app.agent import chat
from app.report import make_report
from app.schemas import (ApprovalRequest, ChatRequest, CostRequest, ForecastRequest, OptimizeRequest,
                         RagRequest, ReportRequest, RetrainRequest, SupplyRequest)
from data import prices
from data.prices import DataMissingError
from logic.cost import MissingPriceError
from logic.optimize import InfeasibleError
from ml import monitor
from ml.supply import assess
from rag.search import search

app = FastAPI(title="농산물 구매 최적화 AI Agent API (실증: 배추)", version="0.2.0")
db.init_db()


@app.middleware("http")
async def log_calls(request: Request, call_next):
    """모든 호출을 api_log 에 기록하고, 처리 시간을 헤더에 남김."""
    start = time.time()
    resp = await call_next(request)
    ms = int((time.time() - start) * 1000)
    resp.headers["X-Process-Time-ms"] = str(ms)
    if not request.url.path.startswith(("/docs", "/openapi")):
        db.log_api(request.method, request.url.path, resp.status_code, ms)
    return resp


# ---------- 실패 처리: 오류 종류별로 이유를 알려 줌 (기획서 12쪽) ----------
@app.exception_handler(DataMissingError)
def _missing(_, e):
    return JSONResponse(status_code=422, content={"detail": str(e), "type": "data_missing"})


@app.exception_handler(InfeasibleError)
def _infeasible(_, e):
    return JSONResponse(status_code=422, content={"detail": str(e), "type": "infeasible", "relax": e.relax})


@app.exception_handler(MissingPriceError)
def _no_price(_, e):
    return JSONResponse(status_code=422, content={"detail": str(e), "type": "missing_price", "missing": e.missing})


@app.exception_handler(FileNotFoundError)
def _no_file(_, e):
    return JSONResponse(status_code=503, content={"detail": str(e), "type": "not_ready"})


@app.exception_handler(ValueError)
def _bad_value(_, e):
    return JSONResponse(status_code=422, content={"detail": str(e), "type": "bad_request"})


def _company(req) -> dict:
    keys = ("stock_kg", "weekly_need_kg", "max_storage_kg", "holding_won_per_kg_week", "safety_stock_kg")
    return {k: getattr(req, k) for k in keys}


# ---------- C1 데이터·가격 예측 (S1) ----------
@app.post("/data/sync", summary="C1 데이터 다시 읽기·결측 점검 (MVP: 수집된 파일 기준)")
def api_sync():
    return prices.summary()


@app.get("/prices", summary="기준일까지 최근 거래일 시세 (가격 화면용, 일별)")
def api_prices(base_date: str, days: int = 30):
    return {"is_practice": prices.is_practice(), "rows": prices.recent_daily(base_date, days)}


@app.get("/prices/weekly", summary="기준 주까지 최근 주간 시세·거래량·기온 (예측·위험 그래프용)")
def api_prices_weekly(base_date: str, weeks: int = 26):
    rows = prices.recent(base_date, weeks)
    df = prices.load()
    for r in rows:   # 그 주 기준 공급 위험 등급 (그 주까지 정보만 사용, 그래프 배경색용)
        try:
            r["risk"] = assess(df, pd.Timestamp(r["week"]))["level"]
        except Exception:
            r["risk"] = None
    return {"is_practice": prices.is_practice(), "has_volume": prices.has_volume(), "rows": rows}


@app.post("/forecast/price", summary="S1 가격 예측: 1~4주 뒤 주간 도매가와 구간")
def api_forecast(req: ForecastRequest):
    return tools.price_forecast(req.base_date, req.weeks, req.item)


# ---------- C2 공급 위험 (S2) ----------
@app.post("/forecast/supply", summary="S2 공급 위험 경보: 거래량 추세·기상 규칙으로 등급")
def api_supply(req: SupplyRequest):
    return tools.supply(req.base_date, req.item)


# ---------- C3 구매 최적화 (S3), C4 원가 (S4) ----------
@app.post("/optimize/purchase", summary="S3 구매 최적화: 비용 최소 주차별 구매량 (선형계획법)")
def api_optimize(req: OptimizeRequest):
    return tools.purchase_plan(req.base_date, scenario=req.scenario, **_company(req))


@app.post("/simulate/cost", summary="S4 원가 시뮬레이션: 낙관·기준·비관 원가와 이익률")
def api_cost_sim(req: CostRequest):
    override = {k: getattr(req, k) for k in ("cabbage_kg_per_kimchi_kg", "other_cost_won_per_kimchi_kg",
                                              "delivery_price_won_per_kimchi_kg")}
    return tools.cost_simulation(req.base_date, table_override=override, **_company(req))


# ---------- C5 RAG·Agent·보고서 (S5) ----------
@app.post("/rag/search", summary="S5 근거 문서 검색 (근거 없으면 빈 목록)")
def api_rag(req: RagRequest):
    hits = search(req.query)
    return {"found": bool(hits), "hits": hits}


@app.post("/agent/chat", summary="S5 Agent: 질문 해석 → 도구 호출 → 설명 (범위 밖이면 거절)")
def api_chat(req: ChatRequest):
    return chat(req.message, req.base_date, **_company(req))


@app.post("/report", summary="S5 구매전략 보고서 (수치 검증 → 승인 대기로 저장)")
def api_report(req: ReportRequest):
    return make_report(req.base_date, **_company(req))


@app.get("/report/{plan_id}", summary="저장된 보고서와 처리 상태 조회")
def api_saved_report(plan_id: int):
    report = db.saved_report(plan_id)
    if not report:
        raise HTTPException(status_code=404, detail="해당 보고서가 없습니다.")
    return report


# ---------- C6 감시·재학습 (S6) ----------
@app.get("/monitor/metrics", summary="S6 최근 8주 예측 오차(WAPE)와 기준 초과 여부")
def api_metrics(base_date: str = "2025-11-24"):
    return monitor.metrics(base_date)


@app.post("/model/retrain", summary="S6 재학습: 새 모델이 더 좋을 때만 교체")
def api_retrain(req: RetrainRequest):
    r = monitor.retrain(req.base_date)
    db.log_model_event(r)
    return r


@app.get("/model/events", summary="S6 재학습 이력")
def api_model_events():
    return db.model_events()


# ---------- C7 승인 게이트 ----------
@app.post("/approval/{plan_id}", summary="C7 담당자 승인·반려 (승인 전에는 확정되지 않음)")
def api_approval(plan_id: int, req: ApprovalRequest):
    plan = db.get_plan(plan_id)
    if not plan:
        raise HTTPException(status_code=404, detail="해당 구매 계획이 없습니다.")
    if plan["status"] != "pending":
        raise HTTPException(status_code=409, detail=f"이미 처리된 계획입니다 (현재 상태: {plan['status']}).")
    if not db.decide(plan_id, req.decision, req.approver, req.comment):
        raise HTTPException(status_code=409, detail="이미 처리된 계획입니다.")
    return {"plan_id": plan_id, "status": req.decision}


@app.get("/history", summary="C7 구매 계획·승인 이력")
def api_history():
    return db.history()


@app.get("/cost", summary="LLM 요청 1건당 평균 비용 (A3 평가용)")
def api_cost():
    return db.cost_summary()
