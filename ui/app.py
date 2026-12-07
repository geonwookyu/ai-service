"""담당: 프론트(karo-oo). 백엔드 팀의 Streamlit 예시를 수정, Codex 작성 보조."""
import os
from datetime import date
from html import escape
from pathlib import Path

import altair as alt
import pandas as pd
import requests
import streamlit as st

API = os.getenv("API_URL", "http://localhost:8000").rstrip("/")
DEMO_DATE = date(2025, 11, 3)
STATUS = {"pending": "검토 대기", "approved": "승인", "rejected": "반려"}


def call(method, path, **kwargs):
    try:
        response = requests.request(method, f"{API}{path}", timeout=60, **kwargs)
    except requests.RequestException:
        st.error("서버 호출 실패. 서버가 실행 중인지 확인한 뒤 다시 시도하세요.")
        return None
    try:
        body = response.json()
    except ValueError:
        st.error(f"서버 응답을 읽을 수 없습니다 (HTTP {response.status_code}).")
        return None
    if not response.ok:
        message = body.get("detail") if isinstance(body, dict) else None
        st.error(f"요청 실패 ({response.status_code}): {message or '요청을 처리할 수 없습니다.'}")
        return None
    return body


def show_chart(rows, prediction, practice):
    observed = pd.DataFrame(rows)
    observed["date"] = pd.to_datetime(observed["date"])
    obs_label = "연습용 시세" if practice else "관측 시세"
    observed["구분"] = obs_label
    target = pd.DataFrame([{
        "date": pd.Timestamp(prediction["target_date"]), "price": prediction["pred"],
        "low": prediction["low"], "high": prediction["high"], "구분": "7일 뒤 예측",
    }])
    x = alt.X("date:T", title=None, axis=alt.Axis(format="%m/%d", tickCount=6))
    y = alt.Y("price:Q", title=prediction["unit"], scale=alt.Scale(zero=False))
    color = alt.Color("구분:N", scale=alt.Scale(domain=[obs_label, "7일 뒤 예측"],
                      range=["#23665B", "#AF521C"]), legend=alt.Legend(title=None, orient="top"))
    line = alt.Chart(observed).mark_line(point=len(rows) <= 35, strokeWidth=2.5).encode(
        x=x, y=y, color=color, tooltip=[alt.Tooltip("date:T", title="거래일", format="%Y-%m-%d"),
                                  alt.Tooltip("price:Q", title="시세(원/kg)", format=",.1f")])
    bounds = alt.Chart(target).mark_rule(strokeWidth=4).encode(
        x=x, y=alt.Y("low:Q", title=prediction["unit"]), y2="high:Q", color=color)
    point = alt.Chart(target).mark_point(size=110, filled=True).encode(
        x=x, y=y, color=color, tooltip=[alt.Tooltip("date:T", title="예측일", format="%Y-%m-%d"),
            alt.Tooltip("price:Q", title="예측가"), alt.Tooltip("low:Q", title="하한"),
            alt.Tooltip("high:Q", title="상한")])
    st.altair_chart((line + bounds + point).properties(height=280), use_container_width=True)
    st.caption("오른쪽의 주황색 점은 예측가, 세로선은 예측 범위입니다.")


def show_sources(sources):
    for source in sources:
        st.write(source["title"])
        st.caption(" · ".join(str(v) for v in (source["source"], source["date"]) if v))


def price_card(label, value, unit, note, forecast=False):
    flavor = " forecast" if forecast else ""
    return (
        f'<div class="price-card{flavor}"><span class="label">{escape(label)}</span>'
        f'<strong class="amount">{escape(value)}<span class="unit">{escape(unit)}</span></strong>'
        f'<span class="note">{escape(note)}</span></div>'
    )


def relative_change(current, previous):
    if previous <= 0:
        return "비교값 없음"
    return f"{(current / previous - 1) * 100:+.1f}%"


st.set_page_config(page_title="배추 구매 도우미", layout="wide")
css = Path(__file__).with_name("market.css").read_text(encoding="utf-8-sig")
st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)
header = st.empty()
price_tab, buying_tab, question_tab = st.tabs(["가격 예측", "구매 제안·승인", "원인 질문"])

with price_tab:
    day_col, period_col, action_col = st.columns([1.25, 1.6, 1])
    day = day_col.date_input("가격 기준일", DEMO_DATE, key="d1")
    period = period_col.radio("시세 조회 기간", [7, 30, 90], index=1, horizontal=True,
                              format_func=lambda n: f"{n}일")
    refresh = action_col.button("예측하기", type="primary")
    query = (day.isoformat(), period)
    if refresh or st.session_state.get("price_query") != query:
        st.session_state.price_query = query
        st.session_state.recent = call("GET", "/prices", params={"base_date": query[0], "days": period})
        st.session_state.prediction = call("POST", "/predict", json={"base_date": query[0]})
    recent = st.session_state.get("recent")
    rows = recent["rows"] if recent else []
    p = st.session_state.get("prediction")
    market = "식품기업 원재료 구매 · 배추"
    if recent is not None:
        if recent["is_practice"]:
            market = "연습용 시세 · 배추"
            st.warning("연습용 시세입니다.")
        else:
            market = "가락시장 경락가격 · 배추 상 등급 · 10kg 망대 기준"
    header.markdown(f'<header class="market-header"><h1>배추 구매 도우미</h1><p>{market}</p></header>',
                    unsafe_allow_html=True)
    if p and p["is_dummy"]:
        st.warning("연습용 예측입니다. 실제 구매 판단에 사용할 수 없습니다.")

    cards = []
    if rows:
        last = rows[-1]
        comparison = "조회 기간에 이전 거래일 없음"
        if len(rows) >= 2:
            prev = rows[-2]
            change = relative_change(last["price"], prev["price"])
            comparison = f"직전 거래일({prev['date'][5:]}) 대비 {change}"
        cards.append(price_card(f"최근 거래가 · {last['date'][5:]}", f"{last['price']:,.1f}",
                                "원/kg", comparison))
    elif recent is not None:
        st.info(f"선택한 {period}일에 시세가 없습니다. 거래 자료가 있는 기준일을 선택하세요.")
    if p and (rows or recent is None):
        cards.extend([
            price_card(f"7일 뒤 예측 · {p['target_date'][5:]}", f"{p['pred']:,.0f}", p["unit"],
                       f"모델 기준가 대비 {relative_change(p['pred'], p['current_price'])}", forecast=True),
            price_card("예측 범위", f"{p['low']:,.0f}–{p['high']:,.0f}", p["unit"], p["target_date"] + " 기준"),
        ])
    if cards:
        st.markdown('<div class="price-strip">' + "".join(cards) + '</div>', unsafe_allow_html=True)
    if p and rows:
        st.subheader("경락가격 추이와 7일 전망")
        show_chart(rows, p, recent["is_practice"])

    if rows:
        with st.expander(f"거래일별 가격표 · {len(rows)}일"):
            table = pd.DataFrame(rows)[["date", "price"]]
            table["직전 거래일 대비 (원/kg)"] = table["price"].diff().round(1)
            table = table.rename(columns={"date": "거래일", "price": "가격 (원/kg)"})
            st.dataframe(table.iloc[::-1], hide_index=True, use_container_width=True)

with buying_tab:
    st.subheader("주간 구매 계획")
    left, middle, right = st.columns(3)
    base = left.date_input("구매 기준일", DEMO_DATE, key="d2")
    stock = middle.number_input("현재 재고 (kg)", min_value=0.0, value=2000.0, step=100.0)
    usage = right.number_input("주간 사용량 (kg)", min_value=1.0, value=7000.0, step=100.0)
    inputs = {"base_date": base.isoformat(), "stock_kg": stock, "weekly_usage_kg": usage}
    if st.button("이번 주 분석", type="primary"):
        st.session_state.advice = call("POST", "/advise", json=inputs)
        st.session_state.advice_inputs = inputs
    advice = st.session_state.get("advice")
    if advice and st.session_state.advice_inputs == inputs:
        pid = advice["proposal_id"]
        st.subheader(f"구매 제안 #{pid} · {base:%Y.%m.%d}")
        if advice["prediction"]["is_dummy"]:
            st.warning("연습용 예측으로 계산한 제안입니다.")
        status_slot = st.empty()
        st.write(advice["report"])
        with st.expander("계산 근거와 참고 자료"):
            for reason in advice["reasons"]:
                st.write(f"- {reason}")
            st.caption("제안 신뢰도 · " + {"high": "높음", "medium": "보통", "low": "낮음"}.get(
                advice["confidence"], advice["confidence"]))
            show_sources(advice["evidence"])
        accept, reject = st.columns(2)
        decision = None
        if accept.button("승인"):
            decision = "approved"
        if reject.button("반려"):
            decision = "rejected"
        if decision:
            result = call("POST", "/approve", json={"proposal_id": pid, "decision": decision})
            if result:
                advice["status"] = result["status"]
        cards = [
            price_card("제안 구매량", f"{advice['qty_kg']:,.0f}", "kg", f"현재 재고 {stock:,.0f} kg"),
            price_card("예상 구매비용", f"{advice['cost_won']:,.0f}", "원", f"주간 사용량 {usage:,.0f} kg"),
            price_card("처리 상태", STATUS.get(advice["status"], advice["status"]), "", f"제안 #{pid}"),
        ]
        status_slot.markdown('<div class="price-strip">' + "".join(cards) + '</div>', unsafe_allow_html=True)
    with st.expander("제안·승인 이력"):
        history = call("GET", "/history")
        if history:
            table = pd.DataFrame(history)
            table["status"] = table["status"].replace(STATUS)
            table = table.rename(columns={"id": "제안 번호", "created_at": "제안 시각", "status": "상태",
                                          "approver": "담당자", "decided_at": "처리 시각"})
            st.dataframe(table, hide_index=True, use_container_width=True)
        elif history == []:
            st.caption("등록된 구매 제안이 없습니다.")

with question_tab:
    st.subheader("가격 변동 근거 찾기")
    question = st.text_input("배추 가격에 관해 어떤 점이 궁금한가요?", value="이번 주 배추 가격이 왜 오르나요?")
    if st.button("질문하기", type="primary", disabled=not question.strip()):
        st.session_state.answer = call("POST", "/ask", json={"question": question.strip()})
        st.session_state.last_question = question.strip()
    answer = st.session_state.get("answer")
    if answer and st.session_state.last_question == question.strip():
        if answer["is_dummy"]:
            st.warning("예시 자료를 사용한 답변입니다.")
        if answer["found"]:
            st.write(answer["answer"])
            st.subheader("답변에 사용한 자료")
            show_sources(answer["sources"])
        else:
            st.info(answer["answer"])
