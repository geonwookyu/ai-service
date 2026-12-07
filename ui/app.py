"""담당: 프론트(karo-oo). 팀의 Streamlit 예시와 API를 사용, Codex 작성 보조."""
import os
from datetime import date, datetime, timedelta, timezone
from html import escape
from pathlib import Path

import altair as alt
import pandas as pd
import requests
import streamlit as st

API = os.getenv("API_URL", "http://localhost:8000").rstrip("/")
DEMO_DATE = date(2025, 11, 3)
STATUS = {"pending": "검토 대기", "approved": "승인", "rejected": "반려"}
CONFIDENCE = {"low": "낮음", "medium": "보통", "high": "높음"}


def call(method, path, **kwargs):
    try:
        response = requests.request(method, f"{API}{path}", timeout=60, **kwargs)
    except requests.RequestException:
        st.error("서버에 연결할 수 없습니다. 잠시 후 다시 시도하세요.")
        return None
    try:
        body = response.json()
    except ValueError:
        st.error(f"서버 응답을 읽을 수 없습니다 (HTTP {response.status_code}).")
        return None
    if not response.ok:
        detail = body.get("detail") if isinstance(body, dict) else None
        st.error(f"요청 실패 ({response.status_code}): {detail or '요청을 처리할 수 없습니다.'}")
        return None
    return body


def markup(content):
    st.markdown(content, unsafe_allow_html=True)


def change_text(value, previous):
    if previous <= 0:
        return "비교값 없음"
    return f"{(value / previous - 1) * 100:+.1f}%"


def detail_list(entries):
    pairs = "".join(f"<div><dt>{escape(k)}</dt><dd>{escape(v)}</dd></div>" for k, v in entries)
    return f'<dl class="details">{pairs}</dl>'


def plot_prices(rows, prediction):
    frame = pd.DataFrame(rows)
    frame["date"] = pd.to_datetime(frame["date"])
    x = alt.X("date:T", title=None, axis=alt.Axis(format="%m/%d", tickCount=5, labelAngle=0))
    y = alt.Y("price:Q", title=None, scale=alt.Scale(zero=False), axis=alt.Axis(tickCount=5))
    day_tip = alt.Tooltip("date:T", title="날짜", format="%Y-%m-%d")
    history = alt.Chart(frame).encode(x=x, y=y)
    layers = [
        history.mark_line(color="#17634d", strokeWidth=2.7),
        history.mark_point(size=65, opacity=0, filled=True).encode(
            tooltip=[day_tip, alt.Tooltip("price:Q", title="거래가 (원/kg)", format=",.1f")]),
        alt.Chart(frame.tail(1)).mark_point(filled=True, color="#17634d", size=52).encode(x=x, y=y),
    ]
    if prediction:
        target = pd.DataFrame([{"date": pd.Timestamp(prediction["target_date"]),
                                "price": prediction["pred"], "low": prediction["low"],
                                "high": prediction["high"]}])
        future = alt.Chart(target).encode(x=x, tooltip=[day_tip,
            alt.Tooltip("price:Q", title="예측가"), alt.Tooltip("low:Q", title="하한"),
            alt.Tooltip("high:Q", title="상한")])
        layers.extend([
            future.mark_rule(color="#af6424", strokeWidth=2).encode(y="low:Q", y2="high:Q"),
            future.mark_tick(color="#af6424", thickness=2, size=12).encode(y="low:Q"),
            future.mark_tick(color="#af6424", thickness=2, size=12).encode(y="high:Q"),
            future.mark_point(color="#af6424", filled=True, shape="diamond", size=115).encode(y=y),
        ])
    chart = (alt.layer(*layers).properties(height=275, background="#fbfcfa", padding={"left": 0, "right": 12, "top": 10, "bottom": 0})
             .configure_view(stroke=None).configure_axis(domain=False, ticks=False, labelPadding=8,
                                                          gridColor="#e1e6e3", labelColor="#5a6662")
             .configure_axisX(grid=False))
    st.altair_chart(chart, theme=None, use_container_width=True)


def price_ledger(rows):
    prices = pd.DataFrame(rows)[["date", "price"]]
    prices["change"] = prices["price"].diff()
    parts = []
    for row in prices.tail(7).iloc[::-1].itertuples():
        delta = "—" if pd.isna(row.change) else format(row.change, "+,.1f")
        if row.change == 0:
            delta = "0.0"
        parts.append(f"<tr><td>{escape(row.date[5:].replace('-', '.'))}</td>"
                     f"<td>{row.price:,.1f}</td><td>{delta}</td></tr>")
    markup('<table class="ledger"><caption>최근 거래일 시세 (원/kg)</caption><thead>'
           '<tr><th>거래일</th><th>경락가</th><th>직전 대비</th></tr></thead><tbody>'
           + "".join(parts) + "</tbody></table>")
    with st.expander(f"전체 {len(prices)}거래일 보기"):
        prices = prices.rename(columns={"date": "거래일", "price": "원/kg", "change": "직전 대비 (원/kg)"})
        st.dataframe(prices.iloc[::-1], hide_index=True, use_container_width=True)


def latest_trade_day():
    today = datetime.now(timezone(timedelta(hours=9))).date()
    recent = call("GET", "/prices", params={"base_date": today.isoformat(), "days": 90})
    if recent and recent["rows"]:
        return date.fromisoformat(recent["rows"][-1]["date"])
    return None


def select_latest():
    latest = latest_trade_day()
    if latest:
        st.session_state.d1 = latest
        st.session_state.latest_trade = latest
        st.session_state.refresh_prices = True
    else:
        st.session_state.latest_unavailable = True


def prices_page():
    previous = st.session_state.get("price_query", (st.session_state.latest_trade.isoformat(), 30))
    title, date_filter, window, action = st.columns([2.45, 1.3, 1.35, .8])
    title.markdown('<h1 class="page-title">배추 시세</h1>', unsafe_allow_html=True)
    day = date_filter.date_input("조회 기준일", date.fromisoformat(previous[0]), key="d1")
    periods = [7, 30, 90]
    period = window.radio("조회 기간", periods, index=periods.index(previous[1]), horizontal=True,
                          format_func=lambda n: f"{n}일", key="price_period")
    action.button("최신 거래일", on_click=select_latest, use_container_width=True)
    if st.session_state.pop("latest_unavailable", False):
        st.info("최근 90일의 거래 자료를 찾지 못했습니다. 조회 기준일을 직접 선택하세요.")
    query = (day.isoformat(), period)
    refresh = st.session_state.pop("refresh_prices", False)
    if refresh or st.session_state.get("price_query") != query or st.session_state.get("recent") is None:
        st.session_state.price_query = query
        st.session_state.recent = call("GET", "/prices", params={"base_date": query[0], "days": period})
        st.session_state.prediction = call("POST", "/predict", json={"base_date": query[0]})
    recent = st.session_state.get("recent")
    rows = recent["rows"] if recent else []
    prediction = st.session_state.get("prediction")
    if recent and recent["is_practice"]:
        st.warning("표시된 경락가격은 연습용 자료입니다.")
    if prediction and prediction["is_dummy"]:
        st.warning("연습용 예측입니다. 실제 구매 판단에 사용할 수 없습니다.")
    if recent is not None and not rows:
        st.info(f"기준일 이전 {period}일에 가격 자료가 없습니다. 다른 기준일을 선택하세요.")
        return

    quote, outlook = st.columns([1.65, 1])
    with quote:
        if rows:
            last = rows[-1]
            label = "연습용 시세" if recent["is_practice"] else "가락시장 경락가 · 상 등급 · 10kg 망대 환산"
            markup(f'<div class="quote"><p>{label}</p><strong>{last["price"]:,.1f}</strong>'
                   '<span>원/kg</span></div>')
            comparison = ""
            if len(rows) > 1:
                prev = rows[-2]["price"]
                delta = last["price"] - prev
                comparison = (f' <span class="quote-change">직전 거래일 대비 {delta:+,.1f}원 '
                              f'({change_text(last["price"], prev)})</span>')
            markup(f'<p class="quote-date">{escape(last["date"])} 거래{comparison}</p>')
    with outlook:
        if prediction:
            label = "7일 뒤 예측"
            p = prediction
            markup(f'<section class="outlook"><div class="outlook-heading"><h2>{label}</h2>'
                   f'<time>{escape(p["target_date"])}</time></div>'
                   f'<div class="outlook-value">{p["pred"]:,.0f}<small>원/kg</small></div>'
                   + detail_list([("예측 범위", f"{p['low']:,.0f} ~ {p['high']:,.0f} 원/kg"),
                                  ("모델 기준가 대비", change_text(p["pred"], p["current_price"]))])
                   + '</section>')
    if rows:
        plot, trades = st.columns([1.85, 1], gap="large")
        with plot:
            markup('<div class="section-head"><h2>가격 추이</h2><span>원/kg</span></div>')
            legend = '<span class="line-key">거래가</span>'
            if prediction:
                legend += '<span class="range-key">7일 뒤 예측가 · 범위</span>'
            markup(f'<div class="plot-key">{legend}</div>')
            plot_prices(rows, prediction)
        with trades:
            markup('<div class="section-head"><h2>최근 거래</h2><span>원/kg</span></div>')
            price_ledger(rows)


def show_sources(sources):
    for source in sources:
        st.write(source["title"])
        st.caption(" · ".join(str(v) for v in (source["source"], source["date"]) if v))


def buying_page():
    markup('<h1 class="page-title">주간 구매 검토</h1>')
    saved = st.session_state.get("purchase_inputs", {})
    review, archive = st.columns([1.75, 1], gap="large")
    with review:
        markup('<div class="section-head"><h2>구매 조건</h2></div>')
        d, s, u = st.columns(3)
        base = d.date_input("구매 기준일", date.fromisoformat(saved.get("base_date", st.session_state.latest_trade.isoformat())), key="d2")
        stock = s.number_input("현재 재고 (kg)", min_value=0.0, value=saved.get("stock_kg", 2000.0), step=100.0)
        usage = u.number_input("주간 사용량 (kg)", min_value=1.0, value=saved.get("weekly_usage_kg", 7000.0), step=100.0)
        inputs = {"base_date": base.isoformat(), "stock_kg": stock, "weekly_usage_kg": usage}
        st.session_state.purchase_inputs = inputs
        if st.button("이번 주 분석", type="primary"):
            st.session_state.advice = call("POST", "/advise", json=inputs)
            st.session_state.advice_inputs = inputs
        advice = st.session_state.get("advice")
        if advice and inputs == st.session_state.advice_inputs:
            pid = advice["proposal_id"]
            markup(f'<div class="section-head"><h2>구매 제안 #{pid}</h2></div>')
            if advice["prediction"]["is_dummy"]:
                st.warning("연습용 예측으로 계산한 제안입니다.")
            receipt = st.empty()
            st.write(advice["report"])
            with st.expander("계산 근거와 참고 자료"):
                for reason in advice["reasons"]:
                    st.write(f"- {reason}")
                st.caption("제안 신뢰도 · " + CONFIDENCE.get(advice["confidence"], advice["confidence"]))
                show_sources(advice["evidence"])
            decision = None
            if advice["status"] == "pending":
                yes, no = st.columns(2)
                if yes.button("승인", type="primary"):
                    decision = "approved"
                if no.button("반려"):
                    decision = "rejected"
            if decision:
                result = call("POST", "/approve", json={"proposal_id": pid, "decision": decision})
                if result:
                    advice["status"] = result["status"]
                    st.rerun()
            receipt.markdown(detail_list([("제안 구매량", f"{advice['qty_kg']:,.0f} kg"),
                                          ("예상 구매비용", f"{advice['cost_won']:,.0f} 원"),
                                          ("처리 상태", STATUS.get(advice["status"], advice["status"]))]),
                             unsafe_allow_html=True)
    with archive:
        markup('<div class="section-head"><h2>제안·승인 이력</h2></div>')
        history = call("GET", "/history")
        if history:
            table = pd.DataFrame(history).rename(columns={"id": "번호", "created_at": "제안 시각",
                "status": "상태", "approver": "담당자", "decided_at": "처리 시각"})
            table["상태"] = table["상태"].replace(STATUS)
            st.dataframe(table, hide_index=True, use_container_width=True)
        elif history == []:
            st.caption("아직 등록된 제안이 없습니다.")


def questions_page():
    markup('<h1 class="page-title">가격 변동 근거</h1>')
    search, sources = st.columns([1.75, 1], gap="large")
    with search:
        markup('<div class="section-head"><h2>수급 자료에 질문</h2></div>')
        with st.form("source_query"):
            question = st.text_input("질문", value=st.session_state.get("last_question", "이번 주 배추 가격이 왜 오르나요?"))
            submitted = st.form_submit_button("질문하기", type="primary")
        if submitted:
            st.session_state.last_question = question.strip()
            st.session_state.answer = call("POST", "/ask", json={"question": question.strip()}) if question.strip() else None
            if not question.strip():
                st.info("질문을 입력하세요.")
        answer = st.session_state.get("answer")
        if answer:
            if answer["is_dummy"]:
                st.warning("예시 자료를 사용한 답변입니다.")
            if answer["found"]:
                st.write(answer["answer"])
            else:
                st.info(answer["answer"])
    with sources:
        markup('<div class="section-head"><h2>답변 출처</h2></div>')
        if answer and answer["sources"]:
            show_sources(answer["sources"])
        else:
            st.caption("답변에 사용된 자료가 있으면 여기에 표시합니다.")


st.set_page_config(page_title="배추 구매 도우미", layout="wide")
css = Path(__file__).with_name("market.css").read_text(encoding="utf-8")
markup(f"<style>{css}</style>")
brand, nav = st.columns([1.2, 2.4])
brand.markdown('<div class="brand"><i aria-hidden="true"></i>배추 구매 도우미</div>', unsafe_allow_html=True)
section = nav.radio("업무 메뉴", ["가격 예측", "구매 제안·승인", "원인 질문"], horizontal=True,
                    label_visibility="collapsed", key="desk_nav")
if "latest_trade" not in st.session_state:
    st.session_state.latest_trade = latest_trade_day() or DEMO_DATE
if section == "가격 예측":
    prices_page()
elif section == "구매 제안·승인":
    buying_page()
else:
    questions_page()
