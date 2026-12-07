"""담당: 프론트(karo-oo). 백엔드 팀의 Streamlit 예시를 수정, Codex 작성 보조."""
import os
from datetime import date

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
    x = alt.X("date:T", title="날짜", axis=alt.Axis(format="%m/%d"))
    y = alt.Y("price:Q", title=prediction["unit"], scale=alt.Scale(zero=False))
    color = alt.Color("구분:N", scale=alt.Scale(domain=[obs_label, "7일 뒤 예측"],
                      range=["#23665B", "#AF521C"]), legend=alt.Legend(title=None))
    line = alt.Chart(observed).mark_line(point=True).encode(
        x=x, y=y, color=color, tooltip=["date:T", "price:Q"])
    bounds = alt.Chart(target).mark_rule(strokeWidth=4).encode(
        x=x, y=alt.Y("low:Q", title=prediction["unit"]), y2="high:Q", color=color)
    point = alt.Chart(target).mark_point(size=110, filled=True).encode(
        x=x, y=y, color=color, tooltip=["date:T", "price:Q", "low:Q", "high:Q"])
    st.altair_chart((line + bounds + point).properties(height=280), use_container_width=True)
    st.caption("점은 7일 뒤 예측가, 세로선은 예측 범위입니다.")


def show_sources(sources):
    for source in sources:
        st.write(source["title"])
        st.caption(" · ".join(str(v) for v in (source["source"], source["date"]) if v))


st.set_page_config(page_title="배추 구매 도우미", layout="wide")
st.title("배추 구매 도우미")
st.caption("가격 단위는 원/kg, 구매 수량은 kg입니다.")
price_tab, buying_tab, question_tab = st.tabs(["가격 예측", "구매 제안·승인", "원인 질문"])

with price_tab:
    day = st.date_input("가격 기준일", DEMO_DATE, key="d1")
    if st.button("예측하기", type="primary"):
        st.session_state.prediction = call("POST", "/predict", json={"base_date": day.isoformat()})
        st.session_state.recent = (
            call("GET", "/prices", params={"base_date": day.isoformat(), "days": 30})
            if st.session_state.prediction else None
        )
    p = st.session_state.get("prediction")
    if p and p["base_date"] == day.isoformat():
        if p["is_dummy"]:
            st.warning("연습용 예측입니다. 실제 구매 판단에 사용할 수 없습니다.")
        first, second, third = st.columns(3)
        first.metric("기준일 기준 최근 가격", f"{p['current_price']:,.1f} {p['unit']}")
        change = (p["pred"] / p["current_price"] - 1) * 100 if p["current_price"] else None
        second.metric(f"7일 뒤 예측 · {p['target_date']}", f"{p['pred']:,.0f} {p['unit']}",
                      f"{change:+.1f}%" if change is not None else None, delta_color="off")
        third.metric("예측 범위", f"{p['low']:,.0f} ~ {p['high']:,.0f} {p['unit']}")
        recent = st.session_state.get("recent")
        if recent and recent["rows"]:
            st.subheader("최근 30일 시세와 예측")
            st.caption(f"마지막 시세 날짜 {recent['rows'][-1]['date']}")
            show_chart(recent["rows"], p, recent["is_practice"])
        elif recent is not None:
            st.info("기준일 이전 30일 동안 등록된 시세가 없습니다.")

with buying_tab:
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
        st.subheader(f"구매 제안 #{pid}")
        if advice["prediction"]["is_dummy"]:
            st.warning("연습용 예측으로 계산한 제안입니다.")
        qty, cost = st.columns(2)
        qty.metric("제안 구매량", f"{advice['qty_kg']:,.0f} kg")
        cost.metric("예상 구매비용", f"{advice['cost_won']:,.0f} 원")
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
        st.info(f"처리 상태 · {STATUS.get(advice['status'], advice['status'])}")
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
