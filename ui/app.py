"""화면 (Streamlit). 담당: 프론트(karo-oo) 디자인·시세 화면 / 통합: 백엔드 (D1~D7 기능 연결). Codex·Claude 작성 보조.

메뉴 순서 = 데모 장면 순서
  가격 예측(D1) · 공급 위험(D2) · 구매 계획·원가(D3, D4) · 보고서·승인(D5) · 성능 관리(D6) · Agent 질문(D7)
기준일: 처음에는 최신 거래일(운영 방식). [데모 날짜] 를 누르면 2025-07-12(토) (기준 주 = 07-07 주, 여름 급등 초입).

실행:  streamlit run ui/app.py   (서버를 먼저 켜 두세요: uvicorn app.main:app --port 8000)
"""
import os
from datetime import date, datetime, timedelta, timezone
from html import escape
from pathlib import Path

import altair as alt
import pandas as pd
import requests
import streamlit as st

API = os.getenv("API_URL", "http://localhost:8000").rstrip("/")
DEMO_DATE = date(2025, 7, 12)         # D1~D5 데모: 07-07 주 거래가 끝난 토요일 (여름 급등 초입)
MONITOR_DATE = date(2025, 11, 24)     # D6 데모: 오차 기준 초과 → 재학습
GAP_DATE = date(2023, 6, 26)          # D7 데모: 2023-06-12 주 데이터 누락
STATUS = {"pending": "검토 대기", "approved": "승인", "rejected": "반려"}
LEVEL_BOX = {"높음": st.error, "보통": st.warning, "낮음": st.success}
COMPANY_DEFAULT = {"stock_kg": 3000.0, "weekly_need_kg": 10000.0, "max_storage_kg": 25000.0,
                   "holding_won_per_kg_week": 25.0}
GREEN, ORANGE = "#17634d", "#af6424"


# ---------- 공통 도구 ----------
def call(method, path, **kwargs):
    try:
        response = requests.request(method, f"{API}{path}", timeout=120, **kwargs)
    except requests.RequestException:
        st.error("서버에 연결할 수 없습니다. 서버(uvicorn)가 켜져 있는지 확인하세요.")
        return None
    try:
        body = response.json()
    except ValueError:
        st.error(f"서버 응답을 읽을 수 없습니다 (HTTP {response.status_code}).")
        return None
    if not response.ok:
        detail = body.get("detail") if isinstance(body, dict) else None
        st.error(f"요청 실패 ({response.status_code}): {detail or '요청을 처리할 수 없습니다.'}")
        for item in (body.get("relax", []) if isinstance(body, dict) else []):
            st.write("- 풀어야 할 조건: " + item)
        return None
    return body


def markup(content):
    st.markdown(content, unsafe_allow_html=True)


def change_text(value, previous):
    if not previous or previous <= 0:
        return "비교값 없음"
    return f"{(value / previous - 1) * 100:+.1f}%"


def detail_list(entries):
    pairs = "".join(f"<div><dt>{escape(k)}</dt><dd>{escape(v)}</dd></div>" for k, v in entries)
    return f'<dl class="details">{pairs}</dl>'


def plain(text):
    """마크다운에서 ~ 두 개가 취소선이 되는 것을 막음 (예: 구간 597~862원)."""
    return text.replace("~", "\\~")


def section(title, unit=""):
    markup(f'<div class="section-head"><h2>{escape(title)}</h2><span>{escape(unit)}</span></div>')


def practice_note(result):
    if result and (result.get("is_dummy") or result.get("is_practice")):
        st.warning("연습용(가짜) 데이터 결과입니다. 실제 구매 판단에 사용할 수 없습니다.")


def show_sources(sources):
    for i, source in enumerate(sources, 1):
        st.write(f"[{i}] {source['title']}")
        st.caption(" · ".join(str(v) for v in (source.get("source"), source.get("date")) if v))


def chart_style(chart, height=275):
    return (chart.properties(height=height, background="#fbfcfa",
                             padding={"left": 0, "right": 12, "top": 10, "bottom": 0})
            .configure_view(stroke=None)
            .configure_axis(domain=False, ticks=False, labelPadding=8, gridColor="#e1e6e3", labelColor="#5a6662")
            .configure_axisX(grid=False))


# ---------- 기준일 (모든 화면 공통) ----------
def latest_trade_day():
    today = datetime.now(timezone(timedelta(hours=9))).date()
    recent = call("GET", "/prices", params={"base_date": today.isoformat(), "days": 90})
    if recent and recent["rows"]:
        return date.fromisoformat(recent["rows"][-1]["date"])
    return None


def set_base(day):
    st.session_state.base = day             # 화면을 옮겨도 유지되는 값
    st.session_state.base_input = day       # 입력칸에 바로 보이는 값


def base_controls(title):
    """페이지 제목 + 기준일 + [최신 거래일] [데모 날짜]. 기준일은 모든 화면이 함께 씀."""
    head, day_col, latest_col, demo_col = st.columns([2.4, 1.3, .9, .9])
    head.markdown(f'<h1 class="page-title">{escape(title)}</h1>', unsafe_allow_html=True)
    if "base_input" not in st.session_state:   # 다른 화면에서 넘어오면 입력칸이 새로 만들어짐
        st.session_state.base_input = st.session_state.base
    day = day_col.date_input("기준일", key="base_input",
                             on_change=lambda: st.session_state.update(base=st.session_state.base_input))
    latest_col.button("최신 거래일", on_click=lambda: set_base(st.session_state.latest_trade),
                      use_container_width=True)
    demo_col.button("데모 날짜", on_click=lambda: set_base(DEMO_DATE), use_container_width=True,
                    help="2025-07-12(토): 07-07 주 거래가 끝난 날. 8월 초 최고가(약 1,580원) 전, 다음 주 구매를 정하는 시점")
    return day.isoformat()


# ---------- D1 가격 예측 (S1) ----------
def plot_prices(rows, forecast):
    frame = pd.DataFrame(rows)
    frame["date"] = pd.to_datetime(frame["date"])
    x = alt.X("date:T", title=None, axis=alt.Axis(format="%m/%d", tickCount=6, labelAngle=0))
    y = alt.Y("price:Q", title=None, scale=alt.Scale(zero=False), axis=alt.Axis(tickCount=5))
    day_tip = alt.Tooltip("date:T", title="날짜", format="%Y-%m-%d")
    history = alt.Chart(frame).encode(x=x, y=y)
    layers = [
        history.mark_line(color=GREEN, strokeWidth=2.7),
        history.mark_point(size=65, opacity=0, filled=True).encode(
            tooltip=[day_tip, alt.Tooltip("price:Q", title="거래가 (원/kg)", format=",.1f")]),
    ]
    if forecast:
        target = pd.DataFrame([{"date": pd.Timestamp(w["week"]) + pd.Timedelta(days=2), "price": w["pred"],
                                "low": w["low"], "high": w["high"], "label": f"{w['h']}주 뒤"}
                               for w in forecast["weeks"]])
        future = alt.Chart(target).encode(x=x, tooltip=[alt.Tooltip("label:N", title="예측"), day_tip,
            alt.Tooltip("price:Q", title="예측가", format=",.0f"), alt.Tooltip("low:Q", title="하한", format=",.0f"),
            alt.Tooltip("high:Q", title="상한", format=",.0f")])
        layers.extend([
            future.mark_area(color=ORANGE, opacity=.12).encode(y="low:Q", y2="high:Q"),
            future.mark_rule(color=ORANGE, strokeWidth=2).encode(y="low:Q", y2="high:Q"),
            future.mark_line(color=ORANGE, strokeDash=[4, 3]).encode(y=y),
            future.mark_point(color=ORANGE, filled=True, shape="diamond", size=115).encode(y=y),
        ])
    st.altair_chart(chart_style(alt.layer(*layers)), theme=None, use_container_width=True)


def price_ledger(rows):
    prices = pd.DataFrame(rows)[["date", "price"]]
    prices["change"] = prices["price"].diff()
    parts = []
    for row in prices.tail(7).iloc[::-1].itertuples():
        delta = "—" if pd.isna(row.change) else format(row.change, "+,.1f")
        parts.append(f"<tr><td>{escape(row.date[5:].replace('-', '.'))}</td>"
                     f"<td>{row.price:,.1f}</td><td>{delta}</td></tr>")
    markup('<table class="ledger"><caption>최근 거래일 시세 (원/kg)</caption><thead>'
           '<tr><th>거래일</th><th>경락가</th><th>직전 대비</th></tr></thead><tbody>'
           + "".join(parts) + "</tbody></table>")
    with st.expander(f"전체 {len(prices)}거래일 보기"):
        prices = prices.rename(columns={"date": "거래일", "price": "원/kg", "change": "직전 대비 (원/kg)"})
        st.dataframe(prices.iloc[::-1], hide_index=True, use_container_width=True)


def prices_page():
    base = base_controls("배추 시세와 4주 예측")
    period = st.radio("조회 기간", [30, 90, 180], index=1, horizontal=True, format_func=lambda n: f"{n}일",
                      key="price_period")
    recent = call("GET", "/prices", params={"base_date": base, "days": period})
    forecast = call("POST", "/forecast/price", json={"base_date": base, "weeks": 4})
    rows = recent["rows"] if recent else []
    practice_note(recent)
    if recent is not None and not rows:
        st.info(f"기준일 이전 {period}일에 가격 자료가 없습니다. 다른 기준일을 선택하세요.")
        return
    if not rows:
        return

    quote, outlook = st.columns([1.65, 1])
    with quote:
        last = rows[-1]
        source = "연습용 시세" if recent["is_practice"] else "가락시장 경락가 · 상 등급 · 10kg 망대 환산"
        comparison = ""
        if len(rows) > 1:
            prev = rows[-2]["price"]
            comparison = (f' <span class="quote-change">직전 거래일 대비 {last["price"] - prev:+,.1f}원 '
                          f'({change_text(last["price"], prev)})</span>')
        if forecast:   # 예측의 기준이 되는 "기준 주 평균"을 크게, 하루 시세는 아래에 작게 (하루 시세는 출렁임이 큼)
            markup(f'<div class="quote"><p>기준 주 평균 ({escape(forecast["base_week"][5:])} 주) · {source}</p>'
                   f'<strong>{forecast["current_price"]:,.1f}</strong><span>원/kg</span></div>')
            markup(f'<p class="quote-date">마지막 거래일 {escape(last["date"])} 시세 {last["price"]:,.1f}원{comparison}</p>')
        else:
            markup(f'<div class="quote"><p>{source}</p><strong>{last["price"]:,.1f}</strong><span>원/kg</span></div>')
            markup(f'<p class="quote-date">{escape(last["date"])} 거래{comparison}</p>')
    with outlook:
        if forecast:
            w4 = forecast["weeks"][-1]
            markup(f'<section class="outlook"><div class="outlook-heading"><h2>4주 뒤 예측 (주 평균)</h2>'
                   f'<time>{escape(w4["week"])} 주</time></div>'
                   f'<div class="outlook-value">{w4["pred"]:,.0f}<small>원/kg</small></div>'
                   + detail_list([("예측 범위", f"{w4['low']:,.0f} ~ {w4['high']:,.0f} 원/kg"),
                                  ("기준 주 평균 대비", change_text(w4["pred"], forecast["current_price"])),
                                  ("신뢰도", forecast["confidence"])])
                   + '</section>')

    plot, side = st.columns([1.85, 1], gap="large")
    with plot:
        section("가격 추이와 1~4주 예측", "원/kg")
        markup('<div class="plot-key"><span class="line-key">거래가 (일별)</span>'
               '<span class="range-key">주 평균 예측가 · 범위</span></div>')
        plot_prices(rows, forecast)
    with side:
        if forecast:
            section("주별 예측", "원/kg")
            markup(detail_list([(f"{w['h']}주 뒤 ({w['week'][5:]})", f"{w['pred']:,} ({w['low']:,}~{w['high']:,})")
                                for w in forecast["weeks"]]))
            st.caption(f"기준 주({forecast['base_week'][5:]} 주, 기준일까지 끝난 마지막 주) 평균 "
                       f"{forecast['current_price']:,.0f}원 · 모델 {forecast['model_version']}")
        section("최근 거래", "원/kg")
        price_ledger(rows)


# ---------- D2 공급 위험 (S2) ----------
def supply_page():
    base = base_controls("공급 위험 경보")
    risk = call("POST", "/forecast/supply", json={"base_date": base})
    weekly = call("GET", "/prices/weekly", params={"base_date": base, "weeks": 26})
    if not risk:
        return
    practice_note(risk)
    left, right = st.columns([1.2, 1], gap="large")
    with left:
        LEVEL_BOX[risk["level"]](f"공급 위험: {risk['level']}  ·  {risk['base_week']} 주")
        for reason in risk["reasons"]:
            st.write("- " + reason)
        st.caption(f"판단 근거: {risk['signal']} + 기상 · 기준값은 logic/rules.yaml")
    with right:
        entries = [("최근 2주 강수", f"{risk['rain2_mm']:,} mm"), ("폭염 주(최근 2주)", f"{risk['hot_weeks']}주")]
        if risk["drop_pct"] is not None:
            entries = [("거래량 변화", f"{-risk['drop_pct']:+.1f}%"),
                       ("다음 주 예상 거래량", f"{risk['volume_next_ton'][0]:,} 톤")] + entries
        if risk["price_rise_pct"] is not None:
            entries = [("최근 2주 가격 변화", f"{risk['price_rise_pct']:+.1f}%")] + entries
        markup(detail_list(entries))
    if weekly and weekly["rows"]:
        section("최근 26주 가격과 기온" if not weekly["has_volume"] else "최근 26주 가격과 거래량", "주 단위")
        frame = pd.DataFrame(weekly["rows"])
        frame["week"] = pd.to_datetime(frame["week"])
        x = alt.X("week:T", title=None, axis=alt.Axis(format="%m/%d", labelAngle=0))
        price = alt.Chart(frame).mark_line(color=GREEN, strokeWidth=2.5).encode(
            x=x, y=alt.Y("price:Q", title="가격 (원/kg)", scale=alt.Scale(zero=False)),
            tooltip=[alt.Tooltip("week:T", title="주"), alt.Tooltip("price:Q", title="가격", format=",.0f")])
        if weekly["has_volume"]:
            second = alt.Chart(frame).mark_bar(color="#b9c7bf", opacity=.6).encode(
                x=x, y=alt.Y("volume_ton:Q", title="거래량 (톤)"))
        else:
            second = alt.Chart(frame).mark_line(color=ORANGE, strokeDash=[4, 3]).encode(
                x=x, y=alt.Y("temp:Q", title="기온 (℃)"),
                tooltip=[alt.Tooltip("week:T", title="주"), alt.Tooltip("temp:Q", title="기온", format=".1f")])
        st.altair_chart(chart_style(alt.layer(second, price).resolve_scale(y="independent"), 240),
                        theme=None, use_container_width=True)


# ---------- D3 구매 계획 (S3) + D4 원가 (S4) ----------
def company_inputs():
    saved = st.session_state.get("company", COMPANY_DEFAULT)
    a, b, c, d = st.columns(4)
    company = {
        "stock_kg": a.number_input("현재 재고 (kg)", 0.0, value=saved["stock_kg"], step=1000.0),
        "weekly_need_kg": b.number_input("주간 필요량 (kg)", 1.0, value=saved["weekly_need_kg"], step=1000.0),
        "max_storage_kg": c.number_input("저장 한도 (kg)", 1.0, value=saved["max_storage_kg"], step=1000.0),
        "holding_won_per_kg_week": d.number_input("보관비 (원/kg·주)", 0.0, value=saved["holding_won_per_kg_week"], step=5.0),
    }
    st.session_state.company = company
    return company


def buying_page():
    base = base_controls("구매 계획과 원가")
    section("가상 김치 공장 정보", "보고서·질문에도 이 값을 씁니다")
    company = company_inputs()
    scen = st.radio("어떤 예측가로 계획할까요?", ["기준", "비관", "낙관"], horizontal=True, key="scenario")
    if st.button("구매 계획 계산", type="primary"):
        st.session_state.plan = call("POST", "/optimize/purchase", json={"base_date": base, "scenario": scen, **company})
        st.session_state.cost = (call("POST", "/simulate/cost", json={"base_date": base, **company})
                                 if st.session_state.plan else None)
    plan, cost = st.session_state.get("plan"), st.session_state.get("cost")
    if not plan:
        return
    practice_note(plan)
    section(f"주차별 구매 계획 ({plan['scenario']} 시나리오)", "D3")
    table = pd.DataFrame(plan["plan"])[["label", "week", "price", "need_kg", "buy_kg", "end_stock_kg", "cost_won"]]
    table.columns = ["주차", "주 시작일", "가격(원/kg)", "필요량(kg)", "구매량(kg)", "주말 재고(kg)", "구매비(원)"]
    st.dataframe(table.style.format("{:,.0f}", subset=table.columns[2:]), hide_index=True, use_container_width=True)
    markup(detail_list([("총비용 (구매비 + 보관비)", f"{plan['total_cost_won']:,} 원"),
                        ("매주 필요량만 구매할 때", f"{plan['baseline_cost_won']:,} 원"),
                        ("절감률", f"{plan['saving_pct']}%")]))
    if plan["note"]:
        st.warning(plan["note"])
    if cost:
        section("시나리오별 원가와 이익률", "D4 · 김치 1kg 기준")
        frame = pd.DataFrame(cost["scenarios"])
        left, right = st.columns([1.3, 1], gap="large")
        with left:
            shown = frame.rename(columns={"scenario": "시나리오", "cabbage_cost_won": "배추 구매비(원)",
                                          "unit_cost_won_per_kg": "김치 1kg 원가(원)", "margin_pct": "이익률(%)"})
            st.dataframe(shown.style.format({"배추 구매비(원)": "{:,.0f}", "김치 1kg 원가(원)": "{:,.0f}",
                                             "이익률(%)": "{:.1f}"}), hide_index=True, use_container_width=True)
            st.caption(f"납품 단가 {cost['delivery_price_won_per_kg']:,}원/kg · 생산량 {cost['kimchi_kg']:,}kg · 단가표는 가정 값")
        with right:
            bars = alt.Chart(frame).mark_bar(color=GREEN).encode(
                x=alt.X("scenario:N", sort=["낙관", "기준", "비관"], title=None, axis=alt.Axis(labelAngle=0)),
                y=alt.Y("margin_pct:Q", title="이익률 (%)"),
                tooltip=[alt.Tooltip("scenario:N", title="시나리오"), alt.Tooltip("margin_pct:Q", title="이익률", format=".1f")])
            st.altair_chart(chart_style(bars, 200), theme=None, use_container_width=True)


# ---------- D5 보고서·승인 (S5, C7) ----------
def report_page():
    base = base_controls("구매전략 보고서와 승인")
    company = st.session_state.get("company", COMPANY_DEFAULT)
    review, archive = st.columns([1.75, 1], gap="large")
    with review:
        st.caption(f"공장 정보: 재고 {company['stock_kg']:,.0f}kg · 주간 필요량 {company['weekly_need_kg']:,.0f}kg · "
                   f"저장 한도 {company['max_storage_kg']:,.0f}kg (구매 계획 화면에서 변경)")
        if st.button("보고서 만들기", type="primary"):
            st.session_state.report = call("POST", "/report", json={"base_date": base, **company})
        r = st.session_state.get("report")
        if r:
            section(f"구매 계획 #{r['plan_id']}", STATUS.get(r["status"], r["status"]))
            practice_note(r["forecast"])
            st.write(plain(r["report"]))
            writer = {"llm": "LLM", "template": "정해진 문장 틀 (LLM 미연결)", "numbers_only": "수치 표만"}
            st.caption(f"문장 작성: {writer.get(r['report_source'], r['report_source'])}"
                       f" · 수치 검증 {'통과' if r['number_check_passed'] else '실패'}")
            with st.expander("근거 자료"):
                if r["sources"]:
                    show_sources(r["sources"])
                else:
                    st.write("관련 근거 없음")
            if r["status"] == "pending":
                yes, no, _ = st.columns([1, 1, 3])
                decision = None
                if yes.button("승인", type="primary"):
                    decision = "approved"
                if no.button("반려"):
                    decision = "rejected"
                if decision:
                    result = call("POST", f"/approval/{r['plan_id']}", json={"decision": decision})
                    if result:
                        r["status"] = result["status"]
                        st.rerun()
            elif r["status"] == "approved":
                st.success("승인되어 구매 계획이 확정되었습니다.")
            else:
                st.warning("반려했습니다.")
    with archive:
        section("구매 계획·승인 이력")
        history = call("GET", "/history")
        if history:
            table = pd.DataFrame(history).rename(columns={"plan_id": "번호", "base_week": "기준 주", "status": "상태",
                                                          "approver": "담당자", "decided_at": "처리 시각"})
            table["상태"] = table["상태"].replace(STATUS)
            st.dataframe(table[["번호", "기준 주", "상태", "담당자", "처리 시각"]], hide_index=True,
                         use_container_width=True)
        elif history == []:
            st.caption("아직 등록된 계획이 없습니다.")


# ---------- D6 성능 관리 (S6) ----------
def monitor_page():
    head, day_col = st.columns([3.5, 1.3])
    head.markdown('<h1 class="page-title">예측 성능 감시와 재학습</h1>', unsafe_allow_html=True)
    day = day_col.date_input("감시 기준일", MONITOR_DATE, key="monitor_date").isoformat()
    if st.button("최근 8주 성능 확인", type="primary"):
        st.session_state.metrics = call("GET", "/monitor/metrics", params={"base_date": day})
        st.session_state.retrain = None
    m = st.session_state.get("metrics")
    if m:
        (st.error if m["status"] == "기준 초과" else st.success)(
            f"최근 8주 WAPE {m['wape']:.1%} (기준 {m['threshold']:.0%}) → {m['status']}")
        left, right = st.columns([1.6, 1], gap="large")
        with left:
            frame = pd.DataFrame(m["weekly"])
            frame["week"] = pd.to_datetime(frame["week"])
            line = alt.Chart(frame).mark_line(color=GREEN, point=True).encode(
                x=alt.X("week:T", title=None, axis=alt.Axis(format="%m/%d", labelAngle=0)),
                y=alt.Y("wape:Q", title="주별 WAPE", axis=alt.Axis(format="%")))
            rule = alt.Chart(pd.DataFrame({"y": [m["threshold"]]})).mark_rule(color=ORANGE, strokeDash=[4, 3]).encode(y="y:Q")
            st.altair_chart(chart_style(alt.layer(line, rule), 220), theme=None, use_container_width=True)
        with right:
            markup(detail_list([("모델", m["model_version"]), ("학습 마감", m["model_cutoff"]),
                                ("Bias (+ 과대 / − 과소)", f"{m['bias']:+.1%}")]
                               + [(f"{h}주 뒤 WAPE", f"{v:.1%}") for h, v in m["wape_by_h"].items()]))
        if st.button("재학습 실행"):
            st.session_state.retrain = call("POST", "/model/retrain", json={"base_date": day})
        rr = st.session_state.get("retrain")
        if rr:
            st.info(f"비교 구간 {rr['compare_weeks']}: 기존 모델 {rr['old_wape']:.1%} vs 새 모델 {rr['new_wape']:.1%}")
            (st.success if rr["adopted"] else st.warning)(rr["decision"])
    with st.expander("재학습 이력"):
        events = call("GET", "/model/events")
        if events:
            st.dataframe(events, hide_index=True, use_container_width=True)


# ---------- D7 Agent 질문 (S5, C7 거절 규칙) ----------
def questions_page():
    base = base_controls("Agent에게 질문")
    company = st.session_state.get("company", COMPANY_DEFAULT)
    ask, sources = st.columns([1.75, 1], gap="large")
    with ask:
        section("구매 담당자 질문")
        st.caption("예: 다음 4주 배추 가격 어때? · 다음 달 배추 얼마나 사 둘까? · 삼성전자 주가 알려줘 · 양파 가격은?")
        with st.form("agent_query"):
            question = st.text_input("질문", value=st.session_state.get("last_question", "다음 달 배추 얼마나 사 둘까?"))
            submitted = st.form_submit_button("보내기", type="primary")
        if submitted and question.strip():
            st.session_state.last_question = question.strip()
            st.session_state.answer = call("POST", "/agent/chat",
                                           json={"message": question.strip(), "base_date": base, **company})
        answer = st.session_state.get("answer")
        if answer:
            (st.error if answer["refused"] else st.success)(plain(answer["answer"]))
            if answer["tools_used"]:
                st.caption("사용한 도구: " + " → ".join(answer["tools_used"]))
        section("데이터 누락 처리", "D7")
        gap = st.date_input("누락 구간이 있는 기준일", GAP_DATE, key="gap_date").isoformat()
        if st.button("이 날짜로 예측 시도"):
            if call("POST", "/forecast/price", json={"base_date": gap}):
                st.info("이 날짜는 누락 구간이 없어 정상 예측되었습니다.")
    with sources:
        section("답변 출처")
        answer = st.session_state.get("answer")
        if answer and answer["sources"]:
            show_sources(answer["sources"])
        else:
            st.caption("답변에 사용된 자료가 있으면 여기에 표시합니다.")


# ---------- 화면 구성 ----------
st.set_page_config(page_title="배추 구매 도우미", layout="wide")
css = Path(__file__).with_name("market.css").read_text(encoding="utf-8")
markup(f"<style>{css}</style>")
brand, nav = st.columns([1, 3])
brand.markdown('<div class="brand"><i aria-hidden="true"></i>배추 구매 도우미</div>', unsafe_allow_html=True)
PAGES = {"가격 예측": prices_page, "공급 위험": supply_page, "구매 계획·원가": buying_page,
         "보고서·승인": report_page, "성능 관리": monitor_page, "Agent 질문": questions_page}
choice = nav.radio("업무 메뉴", list(PAGES), horizontal=True, label_visibility="collapsed", key="desk_nav")
if "latest_trade" not in st.session_state:
    st.session_state.latest_trade = latest_trade_day() or DEMO_DATE
if "base" not in st.session_state:
    st.session_state.base = st.session_state.latest_trade
PAGES[choice]()
