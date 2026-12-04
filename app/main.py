"""FastAPI 서버: 각 기능을 API로 묶고, 순서대로 연결합니다. (담당: 백엔드 / 수업 24-2 구조 참고, 직접 작성)

실행:  uvicorn app.main:app --reload --port 8000
문서:  http://localhost:8000/docs   (API 목록 = 제출 문서에 캡처로 사용 가능)

역할 분담 원칙 (평가 기준 B2)
  - 숫자(예측, 수량, 비용)는 ml/ 과 logic/ 의 코드가 만든다
  - LLM은 그 숫자를 "인용"해서 설명 문장만 쓴다
  - 최종 결정은 사람이 /approve 로 한다
"""
import re
import time

from fastapi import FastAPI, HTTPException, Request

from app import db, llm
from app.schemas import (AdviseRequest, AdviseResponse, ApproveRequest, AskRequest, AskResponse,
                         PredictRequest, PredictResponse)
from logic.advise import calc_quantity
from ml.predict import predict
from rag.ask import ask as rag_ask
from rag.search import search

app = FastAPI(title="농산물 구매 의사결정 도우미 API (실증: 배추)", version="0.1.0")
db.init_db()


@app.middleware("http")
async def timing(request: Request, call_next):
    """모든 요청의 처리 시간을 헤더에 남김 (운영 지표)."""
    start = time.time()
    resp = await call_next(request)
    resp.headers["X-Process-Time-ms"] = str(int((time.time() - start) * 1000))
    return resp


@app.post("/predict", response_model=PredictResponse, summary="7일 뒤 가격 예측")
def api_predict(req: PredictRequest):
    try:
        return predict(req.base_date)
    except Exception as e:  # 오류 처리: 데이터가 없거나 날짜가 잘못된 경우
        raise HTTPException(status_code=422, detail=f"예측할 수 없습니다: {e}")


@app.get("/prices", summary="기준일까지 최근 가격 (화면 그래프용, DB·파일 조회)")
def api_prices(base_date: str, days: int = 30):
    from data import prices
    try:
        return {"is_practice": prices.is_practice(), "rows": prices.recent(base_date, days)}
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.post("/ask", response_model=AskResponse, summary="자료 근거로 질문에 답하기 (근거 없으면 거절)")
def api_ask(req: AskRequest):
    return rag_ask(req.question)


def _template_report(p: dict, calc: dict) -> str:
    """LLM 없이도 나오는 기본 보고서 문장 (demo 모드, LLM 오류 시 사용)."""
    return (f"7일 뒤 가격은 {p['pred']:,.0f}원/kg(범위 {p['low']:,.0f}~{p['high']:,.0f})으로 "
            f"현재 {p['current_price']:,.0f}원/kg 대비 {calc['rise_pct']}% 변동이 예상됩니다. "
            f"제안 구매량은 {calc['qty_kg']:,.0f}kg, 예상 비용은 {calc['cost_won']:,.0f}원입니다. "
            f"최종 구매는 담당자 승인 후 확정됩니다.")


def _numbers_ok(text: str, allowed: set[str]) -> bool:
    """LLM 문장 속 숫자가 모두 도구 결과에 있는 숫자인지 검사 (숫자 검증 안전장치)."""
    found = {n.replace(",", "") for n in re.findall(r"\d[\d,]*\.?\d*", text)}
    return found <= allowed


@app.post("/advise", response_model=AdviseResponse, summary="구매 제안 (예측 → 계산 → 근거 → 설명)")
def api_advise(req: AdviseRequest):
    # 1) 예측 (코드) - 데이터가 없으면 제안을 만들지 않고 이유를 돌려줌 (오류 처리)
    try:
        p = predict(req.base_date)
    except Exception as e:
        raise HTTPException(status_code=422, detail=f"예측할 수 없어 제안을 만들지 않았습니다: {e}")
    # 2) 수량·비용 계산 (코드)
    calc = calc_quantity(p, req.stock_kg, req.weekly_usage_kg)
    # 3) 근거 검색 (코드)
    hits = search("배추 가격 변동 원인 출하 수급")
    evidence = [{k: h[k] for k in ("title", "source", "date", "snippet")} for h in hits]
    # 4) 설명 문장 (LLM) - 도구 결과의 숫자만 인용
    numbers = {
        "현재가": p["current_price"], "예측가": p["pred"], "하한": p["low"], "상한": p["high"],
        "변동률": calc["rise_pct"], "구매량kg": calc["qty_kg"], "비용원": calc["cost_won"],
    }
    allowed = {str(v).replace(",", "") for v in numbers.values()}
    allowed |= {f"{v:,.0f}".replace(",", "") for v in numbers.values()}
    allowed |= {str(int(v)) for v in numbers.values() if float(v).is_integer()} | {"7"}
    user_msg = (f"[숫자]\n{numbers}\n[계산 이유]\n{calc['reasons']}\n"
                f"[자료]\n" + "\n".join(e["snippet"] for e in evidence) +
                "\n위 숫자와 자료만 사용해서 구매 담당자가 팀장에게 보고할 3문장 요약을 써라.")
    report = llm.generate("너는 구매 보고서 작성 도우미다. 주어진 숫자 외의 숫자는 절대 쓰지 마라.",
                          user_msg, purpose="advise_report")
    if not report or not _numbers_ok(report, allowed):
        report = _template_report(p, calc)  # 숫자가 다르면 정해진 틀로 대체

    reasons = calc["reasons"] + ([] if evidence else ["가격 변동 원인 자료를 찾지 못했습니다 (근거 없음)"])
    payload = {"prediction": p, "qty_kg": calc["qty_kg"], "cost_won": calc["cost_won"],
               "reasons": reasons, "evidence": evidence, "report": report,
               "confidence": calc["confidence"]}
    pid = db.save_proposal(payload)
    return {"proposal_id": pid, **payload, "needs_review": True, "status": "pending"}


@app.post("/approve", summary="담당자 승인/반려 (사람 확인 단계)")
def api_approve(req: ApproveRequest):
    prop = db.get_proposal(req.proposal_id)
    if not prop:
        raise HTTPException(status_code=404, detail="해당 제안이 없습니다.")
    if prop["status"] != "pending":  # 한 번 결정된 제안은 다시 바꾸지 않음 (이력 보존)
        raise HTTPException(status_code=409, detail=f"이미 처리된 제안입니다 (현재 상태: {prop['status']}).")
    db.decide(req.proposal_id, req.decision, req.approver, req.comment)
    return {"proposal_id": req.proposal_id, "status": req.decision}


@app.get("/history", summary="제안·승인 이력")
def api_history():
    return db.history()


@app.get("/cost", summary="LLM 요청 1건당 평균 비용 (평가용)")
def api_cost():
    return db.cost_summary()
