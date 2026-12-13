"""Agent 오케스트레이터 (S5, C5·C7): 질문을 보고 어떤 도구를 어떤 순서로 부를지 정하고, 결과를 설명. (예시 작성: 백엔드)

MVP 단순화
  - 의도 해석은 "키워드 규칙"으로 합니다 (LLM 없이도 동작, 결과를 사람이 확인 가능).
  - 도구 순서는 고정: 가격 예측 → 공급 위험 → 구매 최적화 → 원가 (앞 결과를 뒤 도구가 씀)
  - 설명 문장은 LLM이 쓰되 수치 검증을 통과해야 하고, 아니면 정해진 문장 틀을 씁니다.
거절 규칙 (C7): 범위 밖 질문(주가 등), 지원하지 않는 품목 → 지원 범위 안내
"""
import re

from app import llm, tools
from app.report import allowed_numbers, check_numbers, make_report
from rag.ask import ask as rag_ask

SCOPE = "지원 범위: 배추의 가격 예측, 공급 위험, 구매 계획, 원가·이익률, 구매전략 보고서, 가격 변동 원인 질문"
OUT_OF_SCOPE = ["주가", "주식", "코인", "비트코인", "환율", "부동산", "연봉", "로또", "금리"]
OTHER_ITEMS = ["무", "마늘", "양파", "대파", "고춧가루", "건고추", "사과", "배", "감자", "고구마", "당근", "쌀", "딸기"]
INTENTS = [  # (의도, 키워드) - 위에서부터 순서대로 실행
    ("price", ["가격", "시세", "얼마", "오를", "내릴", "전망", "예측", "값"]),
    ("supply", ["공급", "물량", "반입", "거래량", "폭염", "폭우", "위험", "수급"]),
    ("optimize", ["얼마나 사", "구매량", "구매 계획", "살까", "사 둘", "사둘", "몇 톤", "발주", "언제 사"]),
    ("cost", ["원가", "이익", "마진"]),
]


def _other_item(msg: str) -> str | None:
    for it in OTHER_ITEMS:
        if re.search(rf"(^|[\s,]){it}(값|가|는|은|을|를|도|의|\s|,|$)", msg):
            return it
    return None


def _refuse(reason: str) -> dict:
    return {"answer": f"{reason} {SCOPE}", "refused": True, "intents": [], "tools_used": [], "results": {}, "sources": []}


def chat(message: str, base_date: str, **company_kw) -> dict:
    msg = message.strip()
    m = re.search(r"\d{4}-\d{2}-\d{2}", msg)
    base_date = m.group(0) if m else base_date

    # 1) 거절 규칙 (코드)
    if any(k in msg for k in OUT_OF_SCOPE):
        return _refuse("범위 밖 질문이라 답하지 않습니다.")
    other = _other_item(msg)
    if other:
        return _refuse(f"'{other}'은(는) 아직 지원하지 않는 품목입니다.")

    # 2) 보고서 요청 → 전체 도구 + 보고서 (승인 대기 저장)
    if "보고서" in msg or "보고" in msg:
        r = make_report(base_date, **company_kw)
        return {"answer": r["report"], "refused": False, "intents": ["report"],
                "tools_used": ["forecast/price", "forecast/supply", "optimize/purchase", "simulate/cost", "rag/search"],
                "results": {"plan_id": r["plan_id"]}, "sources": r["sources"], "plan_id": r["plan_id"]}

    intents = [name for name, kws in INTENTS if any(k in msg for k in kws)]
    why = any(k in msg for k in ["왜", "원인", "이유", "근거", "영향"])

    # 3) 의도가 없으면: 원인 질문으로 보고 자료 검색, 자료도 없으면 거절 (근거 없음)
    if not intents:
        a = rag_ask(msg, until=base_date)
        if not a["found"]:
            return _refuse("자료에서 근거를 찾을 수 없습니다 (근거 없음).")
        return {"answer": a["answer"], "refused": False, "intents": ["why"], "tools_used": ["rag/search"],
                "results": {}, "sources": a["sources"]}

    # 4) 도구 호출 (코드, 고정 순서)
    results, used, lines = {}, [], []
    fc = tools.price_forecast(base_date)
    if {"price", "optimize", "cost"} & set(intents):
        results["forecast"], used = fc, used + ["forecast/price"]
        w = fc["weeks"]
        lines.append(f"현재 {fc['current_price']:,.0f}원/kg, 예측: " +
                     ", ".join(f"{x['h']}주 뒤 {x['pred']:,}원({x['low']:,}~{x['high']:,})" for x in w) +
                     f". 신뢰도 {fc['confidence']}.")
    if "supply" in intents:
        s = tools.supply(base_date)
        results["supply"], used = s, used + ["forecast/supply"]
        lines.append(f"공급 위험 '{s['level']}': {'; '.join(s['reasons'])}.")
    plan = None
    if {"optimize", "cost"} & set(intents):
        plan = tools.purchase_plan(base_date, fc=fc, **company_kw)
        results["plan"], used = plan, used + ["optimize/purchase"]
        buys = ", ".join(f"{r['label']} {r['buy_kg']:,.0f}kg" for r in plan["plan"] if r["buy_kg"] > 0)
        lines.append(f"추천 구매: {buys}. 총비용 {plan['total_cost_won']:,}원 (매주 필요량만 구매 대비 {plan['saving_pct']}% 절감).")
    if "cost" in intents:
        c = tools.cost_simulation(base_date, plan=plan, fc=fc)
        results["cost"], used = c, used + ["simulate/cost"]
        lines.append("이익률: " + ", ".join(f"{s['scenario']} {s['margin_pct']}%" for s in c["scenarios"]) + ".")
    sources = []
    if why:
        a = rag_ask(msg, until=base_date)
        sources = a["sources"]
        lines.append("원인 자료: " + (a["answer"] if a["found"] else "관련 근거 없음."))
        used.append("rag/search")

    # 5) 설명 문장 (LLM) + 수치 검증
    answer = " ".join(lines)
    text = llm.generate("너는 구매 담당자의 질문에 답하는 도우미다. [결과]의 숫자만 인용해 3문장 이내로 답하라.",
                        f"[질문]\n{msg}\n[결과]\n{answer}", purpose="chat")
    if text and not check_numbers(text, allowed_numbers(results, answer)):
        answer = text
    return {"answer": answer, "refused": False, "intents": intents + (["why"] if why else []),
            "tools_used": used, "results": results, "sources": sources}
