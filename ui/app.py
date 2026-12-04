"""화면 (Streamlit). 서버(FastAPI)를 불러 결과를 보여 줍니다. (담당: 프론트 / 예시 작성: 백엔드)

실행:  streamlit run ui/app.py   (서버를 먼저 켜 두세요: uvicorn app.main:app --port 8000)
"""
import os
from datetime import date

import requests
import streamlit as st

API = os.getenv("API_URL", "http://localhost:8000")

st.set_page_config(page_title="농산물 구매 의사결정 도우미", layout="wide")
st.title("농산물 구매 의사결정 도우미")
st.caption("실증 품목: 배추 · 과제 시연용 · 가짜 값(is_dummy)이 표시되면 아직 실제 모델·자료가 연결되지 않은 상태입니다.")


def call(method: str, path: str, **kw):
    try:
        r = requests.request(method, f"{API}{path}", timeout=60, **kw)
        if r.status_code >= 400:  # 서버가 보낸 안내 문구를 그대로 보여 줌
            try:
                detail = r.json().get("detail")
            except Exception:
                detail = r.text
            st.error(f"요청 실패 ({r.status_code}): {detail}")
            return None
        return r.json()
    except Exception as e:
        st.error(f"서버 호출 실패: {e}")
        return None


tab1, tab2, tab3 = st.tabs(["① 가격 예측", "② 구매 제안·승인", "③ 원인 질문"])

with tab1:
    d = st.date_input("기준일", value=date(2025, 11, 3), key="d1")
    if st.button("예측하기"):
        p = call("POST", "/predict", json={"base_date": d.isoformat()})
        if p:
            c1, c2, c3 = st.columns(3)
            c1.metric("현재 가격", f"{p['current_price']:,.0f} {p['unit']}")
            c2.metric(f"7일 뒤 예측 ({p['target_date']})", f"{p['pred']:,.0f} {p['unit']}",
                      f"{(p['pred'] - p['current_price']) / p['current_price'] * 100:+.1f}%")
            c3.metric("예측 범위", f"{p['low']:,.0f} ~ {p['high']:,.0f}")
            if p["is_dummy"]:
                st.warning(f"연습용(가짜) 예측입니다 · 모델 {p['model_version']}")

            # 지난 30일 실제 가격 + 7일 뒤 예측(범위) 그래프
            hist = call("GET", "/prices", params={"base_date": d.isoformat(), "days": 30})
            if hist and hist["rows"]:
                import pandas as pd

                chart = pd.DataFrame(hist["rows"]).rename(columns={"price": "실제 가격"})
                chart["date"] = pd.to_datetime(chart["date"])
                future = pd.DataFrame({
                    "date": pd.to_datetime([p["base_date"], p["target_date"]]),
                    "예측": [p["current_price"], p["pred"]],
                    "범위 하한": [p["current_price"], p["low"]],
                    "범위 상한": [p["current_price"], p["high"]],
                })
                chart = pd.concat([chart, future], ignore_index=True).set_index("date").sort_index()
                st.line_chart(chart)
                if hist["is_practice"]:
                    st.caption("그래프의 실제 가격도 연습용 가짜 데이터입니다.")

with tab2:
    c1, c2, c3 = st.columns(3)
    d2 = c1.date_input("기준일", value=date(2025, 11, 3), key="d2")
    stock = c2.number_input("현재 재고 (kg)", min_value=0.0, value=2000.0, step=100.0)
    usage = c3.number_input("주간 사용량 (kg)", min_value=1.0, value=7000.0, step=100.0)
    if st.button("이번 주 분석"):
        st.session_state["advice"] = call("POST", "/advise", json={
            "base_date": d2.isoformat(), "stock_kg": stock, "weekly_usage_kg": usage})

    a = st.session_state.get("advice")
    if a:
        st.subheader(f"제안 #{a['proposal_id']}: {a['qty_kg']:,.0f}kg 구매 (약 {a['cost_won']:,.0f}원)")
        st.write(a["report"])
        st.markdown("**계산 근거**")
        for r in a["reasons"]:
            st.write("- " + r)
        st.markdown("**가격 변동 원인 자료**")
        for e in a["evidence"] or []:
            st.write(f"- {e['title']} ({e['date']}, {e['source']})")
        st.info(f"신뢰도: {a['confidence']} · 최종 결정은 담당자가 합니다 (needs_review)")
        b1, b2, _ = st.columns([1, 1, 4])
        if b1.button("승인"):
            res = call("POST", "/approve", json={"proposal_id": a["proposal_id"], "decision": "approved"})
            if res:
                st.success("승인되어 이력에 저장했습니다.")
        if b2.button("반려"):
            res = call("POST", "/approve", json={"proposal_id": a["proposal_id"], "decision": "rejected"})
            if res:
                st.warning("반려되어 이력에 저장했습니다.")

    with st.expander("제안·승인 이력"):
        h = call("GET", "/history")
        if h:
            st.dataframe(h)

with tab3:
    q = st.text_input("질문", value="이번 주 배추 가격이 왜 오르나요?")
    if st.button("질문하기"):
        res = call("POST", "/ask", json={"question": q})
        if res:
            (st.success if res["found"] else st.error)(res["answer"])
            for i, s in enumerate(res["sources"], 1):
                st.caption(f"[{i}] {s['title']} · {s['source']} · {s['date']}")
            if res["is_dummy"]:
                st.warning("예시(가짜) 자료로 답했습니다.")
