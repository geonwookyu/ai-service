"""API 입력 형식. 팀원들이 주고받는 "약속"입니다. 바꿀 때는 팀에 먼저 공유하세요.
(C5·C7 / 예시 작성: 백엔드)  출력 형식과 예시는 docs/서버_API_명세.md
기본값은 데모 장면에 맞춰 두었습니다 (기준일 2025-07-12(토) = 07-07 주 거래가 끝난 날, 2025년 여름 급등 초입).
"""
from pydantic import BaseModel, Field

DEMO_DATE = "2025-07-12"


class ForecastRequest(BaseModel):
    item: str = Field("배추", description="품목 (MVP는 배추만 지원)")
    base_date: str = Field(DEMO_DATE, description="기준일 (YYYY-MM-DD). 그 날이 속한 주가 기준 주")
    weeks: int = Field(4, ge=1, le=4, description="몇 주 뒤까지 예측할지 (1~4)")


class SupplyRequest(BaseModel):
    item: str = "배추"
    base_date: str = DEMO_DATE


class CompanyInput(BaseModel):
    """가상 김치 공장 정보. 비워 두면 logic/rules.yaml 의 company 값 사용."""
    stock_kg: float | None = Field(None, ge=0, description="현재 재고 (kg)")
    weekly_need_kg: float | None = Field(None, gt=0, description="주간 배추 필요량 (kg)")
    max_storage_kg: float | None = Field(None, gt=0, description="저장 한도 (kg)")
    holding_won_per_kg_week: float | None = Field(None, ge=0, description="1kg 1주 보관비 (원)")
    safety_stock_kg: float | None = Field(None, ge=0, description="안전재고 (kg)")


class OptimizeRequest(CompanyInput):
    base_date: str = DEMO_DATE
    scenario: str = Field("기준", pattern="^(낙관|기준|비관)$", description="어떤 예측가로 계획할지")


class CostRequest(CompanyInput):
    base_date: str = DEMO_DATE
    cabbage_kg_per_kimchi_kg: float | None = Field(None, description="김치 1kg 당 배추 투입량 (비우면 단가표)")
    other_cost_won_per_kimchi_kg: float | None = Field(None, description="배추 외 원가 원/kg (비우면 단가표)")
    delivery_price_won_per_kimchi_kg: float | None = Field(None, description="납품 단가 원/kg (비우면 단가표)")


class ReportRequest(CompanyInput):
    base_date: str = DEMO_DATE


class RagRequest(BaseModel):
    query: str = Field(..., examples=["배추 가격이 오르는 이유"])


class ChatRequest(CompanyInput):
    message: str = Field(..., examples=["다음 4주 배추 가격 어때?"])
    base_date: str = Field(DEMO_DATE, description="메시지에 날짜가 없을 때 쓸 기준일")


class MonitorQuery(BaseModel):
    base_date: str = "2025-11-24"


class RetrainRequest(BaseModel):
    base_date: str = Field("2025-11-24", description="이 주까지의 데이터로 재학습 (최근 4주는 비교용)")


class ApprovalRequest(BaseModel):
    decision: str = Field(..., pattern="^(approved|rejected)$", description="approved 또는 rejected")
    approver: str = "구매 담당자"
    comment: str = ""
