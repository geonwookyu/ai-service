"""근거 기반 구매전략 보고서 (S5) + 수치 검증기. (C5 / 예시 작성: 백엔드)

순서
  1) 도구 호출 (코드): 가격 예측 → 공급 위험 → 구매 최적화 → 원가 시뮬레이션
  2) 근거 검색 (코드): rag/search 로 관측 보고서·뉴스 조각 찾기
  3) 보고서 문장 (LLM): 1)의 숫자와 2)의 자료만 쓰도록 지시
  4) 수치 검증 (코드): 문장 속 숫자가 1)의 결과에 없으면 차단 → 최대 2회 다시 생성
     → 그래도 실패하면 문장 없이 "수치 표만" 제공
     (demo 모드·LLM 오류 때는 정해진 문장 틀 사용)
  5) 승인 대기(pending)로 저장 → 담당자가 /approval/{plan_id} 로 확정
"""
from datetime import date, timedelta
import json
import re

from app import db, llm, tools
from rag.search import search

MAX_RETRY = 2
SYSTEM = ("너는 김치 공장 구매 담당자의 보고서 작성 도우미다. [수치]에 있는 숫자만 그대로 인용하고, "
          "계산하거나 새 숫자를 만들지 마라. [자료]에 없는 원인은 쓰지 마라. 4~6문장, 마지막에 '최종 구매는 담당자 승인 후 확정' 문장.")


def allowed_numbers(*objs) -> set[str]:
    """도구 결과에 들어 있는 모든 숫자 (여러 표기 허용: 1430, 1,430, 1430.0, 27.5)."""
    nums = set()
    for o in objs:
        for n in re.findall(r"-?\d+\.?\d*", json.dumps(o, ensure_ascii=False)):
            v = float(n)
            nums |= {n.lstrip("-"), f"{abs(v):.0f}", f"{abs(v):.1f}", str(abs(int(v)))}
            if abs(v) < 1:  # 비율 0.353 → 35.3 (%)
                nums |= {f"{abs(v) * 100:.1f}", f"{abs(v) * 100:.0f}"}
            nums |= {f"{abs(v) / 1000:.0f}", f"{abs(v) / 10000:.0f}", f"{abs(v) / 1000:.1f}"}  # 톤, 만 원 표기
    return nums | {str(i) for i in range(0, 11)}


def numbers_in(text: str) -> set[str]:
    return {n.replace(",", "") for n in re.findall(r"\d[\d,]*\.?\d*", text)}


def check_numbers(text: str, allowed: set[str]) -> list[str]:
    """도구 결과에 없는 숫자 목록 (비어 있으면 통과)."""
    return sorted(n for n in numbers_in(text) if n.rstrip(".") not in allowed)


def _template(fc, sup, plan, cost) -> str:
    w4 = fc["weeks"][-1]
    buys = ", ".join(f"{r['label']} {r['buy_kg']:,.0f}kg" for r in plan["plan"] if r["buy_kg"] > 0)
    base_s = next(s for s in cost["scenarios"] if s["scenario"] == "기준")
    worst = next(s for s in cost["scenarios"] if s["scenario"] == "비관")
    return (f"배추 도매가는 현재 {fc['current_price']:,.1f}원/kg이며 4주 뒤 {w4['pred']:,.0f}원/kg"
            f"(구간 {w4['low']:,.0f}~{w4['high']:,.0f}원)으로 예측됩니다(신뢰도 {fc['confidence']}). "
            f"공급 위험은 '{sup['level']}'입니다: {'; '.join(sup['reasons'])}. "
            f"총비용이 가장 낮은 구매 계획은 {buys}이며, 총비용 {plan['total_cost_won']:,.0f}원으로 "
            f"매주 필요량만 사는 방식({plan['baseline_cost_won']:,.0f}원) 대비 {plan['saving_pct']}% 절감이 예상됩니다. "
            f"기준 시나리오 이익률은 {base_s['margin_pct']}%, 비관 시나리오는 {worst['margin_pct']}%입니다. "
            f"최종 구매는 담당자 승인 후 확정됩니다.")


# 주간 구매계획에 오래된 계절성 기사가 섞이지 않도록 최근 90일만 사용
SOURCE_DAYS = 90


def report_sources(query, base_date):
    end = date.fromisoformat(base_date)
    start = end - timedelta(days=SOURCE_DAYS - 1)
    sources, seen = [], set()
    for hit in search(query, k=100, until=base_date):
        try:
            published = date.fromisoformat(hit["date"])
        except (TypeError, ValueError):
            continue
        link = re.search(r"https?://\S+", hit["source"])
        key = link.group().split("#")[0] if link else (hit["title"], hit["date"])
        if hit.get("is_dummy") or not start <= published <= end or key in seen:
            continue
        seen.add(key)
        sources.append({k: hit[k] for k in ("title", "source", "date", "snippet")})
        if len(sources) == 3:
            break
    return sources


def make_report(base_date: str, **company_kw) -> dict:
    # 1) 도구 (코드)
    fc = tools.price_forecast(base_date)
    sup = tools.supply(base_date)
    plan = tools.purchase_plan(base_date, fc=fc, **company_kw)
    cost = tools.cost_simulation(base_date, plan=plan, fc=fc)
    # 2) 근거 (코드)
    query = "배추 가격 상승 원인 공급 출하 " + " ".join(sup["reasons"])
    sources = report_sources(query, base_date)

    numbers = {"가격예측": fc, "공급위험": sup, "구매계획": {k: plan[k] for k in ("plan", "total_cost_won", "baseline_cost_won", "saving_pct")},
               "원가": cost["scenarios"]}
    allowed = allowed_numbers(numbers, [s["date"] for s in sources])

    # 3)~4) LLM 문장 + 수치 검증 (최대 2회 재생성)
    report, report_source, blocked = None, "template", []
    user = (f"[수치]\n{json.dumps(numbers, ensure_ascii=False)}\n[자료]\n"
            + ("\n".join(f"- {s['title']} ({s['date']}): {s['snippet']}" for s in sources) or "관련 근거 없음"))
    for attempt in range(1 + MAX_RETRY):
        text = llm.generate(SYSTEM, user, purpose="report")
        if text is None:          # demo 모드 또는 LLM 오류 → 정해진 문장 틀
            break
        bad = check_numbers(text, allowed)
        if not bad:
            report, report_source = text, "llm"
            break
        blocked.append({"attempt": attempt + 1, "bad_numbers": bad})
    if report is None:
        if blocked and len(blocked) == 1 + MAX_RETRY:
            report, report_source = "보고서 문장이 수치 검증을 통과하지 못해 수치 표만 제공합니다.", "numbers_only"
        else:
            report = _template(fc, sup, plan, cost)
    if not sources:
        report += " (관련 근거 없음: 가격 변동 원인 자료를 찾지 못했습니다.)"

    payload = {"base_date": base_date, "source_days": SOURCE_DAYS, "forecast": fc, "supply": sup, "plan": plan, "cost": cost, "sources": sources,
               "report": report, "report_source": report_source, "blocked": blocked,
               "number_check_passed": report_source != "numbers_only" and not check_numbers(report, allowed)}
    if report_source == "template":
        company = plan["company"]
        saved = plan["baseline_cost_won"] - plan["total_cost_won"]
        opinion = (f'이번 주 재고 {company["stock_kg"]:,.0f}kg과 주간 필요량 {company["weekly_need_kg"]:,.0f}kg을 반영해 '
                   f'{plan["plan"][0]["buy_kg"]:,.0f}kg 구매를 권장합니다. '
                   f'매주 부족한 물량만 구매할 때의 총비용은 {plan["baseline_cost_won"]:,}원입니다. '
                   f'권장안은 보관비를 포함해 {saved:,}원을 절감할 것으로 예상됩니다.')
        if not check_numbers(opinion, allowed | allowed_numbers(company, saved)):
            payload["purchase_opinion"] = opinion
    pid = db.save_plan(fc["base_week"], payload)
    return {"plan_id": pid, **payload, "needs_review": True, "status": "pending"}
