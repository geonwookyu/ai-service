"""API 입력·출력 형식. 팀원들이 주고받는 "약속"입니다. 바꿀 때는 팀에 먼저 공유하세요.
(담당: 백엔드 / 직접 작성)  자세한 설명은 docs/인터페이스.md
"""
from pydantic import BaseModel, Field


# ---------- 예측 (ml/) ----------
class PredictRequest(BaseModel):
    base_date: str = Field(..., examples=["2025-11-03"], description="기준일 (YYYY-MM-DD)")


class PredictResponse(BaseModel):
    base_date: str
    target_date: str
    current_price: float = Field(..., description="기준일 가격 (원/kg)")
    pred: float = Field(..., description="7일 뒤 예측 가격 (원/kg)")
    low: float = Field(..., description="예측 범위 하한")
    high: float = Field(..., description="예측 범위 상한")
    unit: str = "원/kg"
    model_version: str
    is_dummy: bool = Field(..., description="True 면 아직 가짜 값")


# ---------- 구매 제안 (logic/ + ml/ + rag/) ----------
class AdviseRequest(BaseModel):
    base_date: str = Field(..., examples=["2025-11-03"])
    stock_kg: float = Field(..., ge=0, description="현재 재고 (kg)")
    weekly_usage_kg: float = Field(..., gt=0, description="주간 사용량 (kg)")


class Evidence(BaseModel):
    title: str
    source: str
    date: str = ""
    snippet: str = ""


class AdviseResponse(BaseModel):
    proposal_id: int
    prediction: PredictResponse
    qty_kg: float
    cost_won: float
    reasons: list[str]
    evidence: list[Evidence]
    report: str
    confidence: str = Field(..., description="high | medium | low")
    needs_review: bool = True
    status: str = "pending"


class ApproveRequest(BaseModel):
    proposal_id: int
    decision: str = Field(..., pattern="^(approved|rejected)$")
    approver: str = "구매 담당자"
    comment: str = ""


# ---------- 문서 검색 질문 (rag/) ----------
class AskRequest(BaseModel):
    question: str = Field(..., examples=["이번 주 배추값이 왜 오르나요?"])


class AskResponse(BaseModel):
    answer: str
    found: bool = Field(..., description="근거를 찾았는지. False 면 답하지 않음(거절)")
    sources: list[Evidence]
    is_dummy: bool
