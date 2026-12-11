"""화면 (Streamlit). 탭 순서 = 데모 장면 D1~D7 순서. 서버(FastAPI)를 불러 결과를 보여 줍니다.
(프론트 / 예시 작성: 백엔드)

실행:  streamlit run ui/app.py   (서버를 먼저 켜 두세요: uvicorn app.main:app --port 8000)
"""
import os
from datetime import date

import pandas as pd
import requests
import streamlit as st

API = os.getenv("API_URL", "http://localhost:8000")

st.set_page_config(page_title="농산물 구매 최적화 AI Agent", layout="wide")
st.title("농산물 구매 최적화 AI Agent")
st.caption("실증: 김치 제조기업의 배추 구매 · 예측과 계산은 코드가, 설명은 LLM이, 결정은 사람이 합니다.")


def call(method: str, path: str, **kw):
    try:
        r = requests.request(method, f"{API}{path}", timeout=120, **kw)
        if r.status_code >= 400:  # 서버가 보낸 안내 문구를 그대로 보여 줌
            try:
                body = r.json()
            except Exception:
                body = {"detail": r.text}
            st.error(f"요청 실패 ({r.status_code}): {body.get('detail')}")
            for x in body.get("relax", []):
                st.write("- 풀어야 할 조건: " + x)
            return None
        return r.json()
    except Exception as e:
        st.error(f"서버 호출 실패: {e}")
        return None


def dummy_note(res):
    if res and res.get("is_dummy"):
        st.caption("※ 연습용(가짜) 데이터 결과입니다.")


# ---------- 공통 입력 (왼쪽) ----------
with st.sidebar:
    st.header("기준 정보")
    base = st.date_input("기준일", value=date(2025, 7, 14)).isoformat()
    st.caption("연습 데이터: 2025-07-14 = 여름 급등 직전 주")

tabs = st.tabs(["D1 가격 예측", "D2 공급 위험", "D3 구매 계획", "D4 원가", "D5 보고서·승인", "D6 성능 관리", "D7 Agent 질문"])

# ---------- D1 가격 예측 (S1) ----------
with tabs[0]:
    if st.button("4주 가격 예측", key="b1"):
        fc = call("POST", "/forecast/price", json={"base_date": base, "weeks": 4})
        hist = call("GET", "/prices", params={"base_date": base, "weeks": 26}) if fc else None
        if fc:
            cols = st.columns(5)
            cols[0].metric(f"이번 주 ({fc['base_week']})", f"{fc['current_price']:,.0f}원")
            for c, w in zip(cols[1:], fc["weeks"]):
                c.metric(f"{w['h']}주 뒤", f"{w['pred']:,}원", f"{(w['pred'] / fc['current_price'] - 1) * 100:+.1f}%")
            st.write(f"신뢰도: **{fc['confidence']}** · 모델 {fc['model_version']}")
            chart = pd.DataFrame(hist["rows"]).set_index("week")[["price"]].rename(columns={"price": "실제 가격"})
            fut = pd.DataFrame([{"week": fc["base_week"], "예측": fc["current_price"], "하한": fc["current_price"],
                                 "상한": fc["current_price"]}] +
                               [{"week": w["week"], "예측": w["pred"], "하한": w["low"], "상한": w["high"]} for w in fc["weeks"]]
                               ).set_index("week")
            st.line_chart(pd.concat([chart, fut]).sort_index())
            dummy_note(fc)

# ---------- D2 공급 위험 (S2) ----------
with tabs[1]:
    if st.button("공급 위험 판정", key="b2"):
        s = call("POST", "/forecast/supply", json={"base_date": base})
        if s:
            color = {"높음": st.error, "보통": st.warning, "낮음": st.success}[s["level"]]
            color(f"공급 위험: {s['level']}")
            for r in s["reasons"]:
                st.write("- " + r)
            c1, c2, c3 = st.columns(3)
            c1.metric("최근 주 거래량", f"{s['volume_recent_ton']:,}톤")
            c2.metric("다음 주 예상", f"{s['volume_next_ton'][0]:,}톤")
            c3.metric("거래량 변화", f"{-s['drop_pct']:+.1f}%")
            hist = call("GET", "/prices", params={"base_date": base, "weeks": 26})
            if hist:
                st.bar_chart(pd.DataFrame(hist["rows"]).set_index("week")[["volume_ton"]].rename(columns={"volume_ton": "거래량(톤)"}))
            dummy_note(s)

# ---------- D3 구매 계획 (S3) ----------
with tabs[2]:
    st.markdown("**가상 김치 공장 정보** (D4 원가·D5 보고서·D7 질문에도 이 값을 씁니다)")
    c1, c2, c3, c4 = st.columns(4)
    company = {
        "stock_kg": c1.number_input("현재 재고 (kg)", 0.0, value=3000.0, step=1000.0),
        "weekly_need_kg": c2.number_input("주간 필요량 (kg)", 1.0, value=10000.0, step=1000.0),
        "max_storage_kg": c3.number_input("저장 한도 (kg)", 1.0, value=25000.0, step=1000.0),
        "holding_won_per_kg_week": c4.number_input("보관비 (원/kg·주)", 0.0, value=25.0, step=5.0),
    }
    scen = st.radio("어떤 예측가로 계획할까요?", ["기준", "비관", "낙관"], horizontal=True)
    if st.button("구매 계획 계산", key="b3"):
        p = call("POST", "/optimize/purchase", json={"base_date": base, "scenario": scen, **company})
        if p:
            df = pd.DataFrame(p["plan"])[["label", "week", "price", "need_kg", "buy_kg", "end_stock_kg", "cost_won"]]
            df.columns = ["주차", "주 시작일", "가격(원/kg)", "필요량(kg)", "구매량(kg)", "주말 재고(kg)", "구매비(원)"]
            st.dataframe(df.style.format("{:,.0f}", subset=df.columns[2:]), hide_index=True)
            c1, c2, c3 = st.columns(3)
            c1.metric("총비용 (보관비 포함)", f"{p['total_cost_won']:,}원")
            c2.metric("매주 필요량만 구매", f"{p['baseline_cost_won']:,}원")
            c3.metric("절감률", f"{p['saving_pct']}%")
            if p["note"]:
                st.warning(p["note"])
            dummy_note(p)

# ---------- D4 원가 (S4) ----------
with tabs[3]:
    st.caption("D3 구매 계획 탭의 공장 정보로 계산합니다.")
    if st.button("시나리오별 원가 계산", key="b4"):
        c = call("POST", "/simulate/cost", json={"base_date": base, **company})
        if c:
            df = pd.DataFrame(c["scenarios"])
            df.columns = ["시나리오", "배추 구매비(원)", "김치 1kg 원가(원)", "이익률(%)"]
            st.dataframe(df.style.format({"배추 구매비(원)": "{:,.0f}", "김치 1kg 원가(원)": "{:,.0f}", "이익률(%)": "{:.1f}"}),
                         hide_index=True)
            bar = df.assign(시나리오=["1 낙관", "2 기준", "3 비관"])  # 막대 순서 고정 (이름순 정렬 방지)
            st.bar_chart(bar.set_index("시나리오")[["이익률(%)"]])
            st.caption(f"납품 단가 {c['delivery_price_won_per_kg']:,}원/kg · 생산량 {c['kimchi_kg']:,}kg · 단가표는 가상 값")

# ---------- D5 보고서·승인 (S5, C7) ----------
with tabs[4]:
    st.caption("D3 구매 계획 탭의 공장 정보로 계산합니다.")
    if st.button("구매전략 보고서 만들기", key="b5"):
        st.session_state["report"] = call("POST", "/report", json={"base_date": base, **company})
    r = st.session_state.get("report")
    if r:
        st.subheader(f"구매 계획 #{r['plan_id']} · 상태: 승인 대기")
        st.write(r["report"])
        st.caption(f"문장 출처: {r['report_source']} · 수치 검증 {'통과' if r['number_check_passed'] else '실패'}")
        st.markdown("**근거 자료**")
        if r["sources"]:
            for i, s in enumerate(r["sources"], 1):
                st.write(f"[{i}] {s['title']} · {s['source']} · {s['date']}")
        else:
            st.write("관련 근거 없음")
        b1, b2, _ = st.columns([1, 1, 4])
        if b1.button("승인"):
            if call("POST", f"/approval/{r['plan_id']}", json={"decision": "approved"}):
                st.success("승인되어 구매 계획이 확정되었습니다.")
        if b2.button("반려"):
            if call("POST", f"/approval/{r['plan_id']}", json={"decision": "rejected"}):
                st.warning("반려했습니다.")
    with st.expander("구매 계획·승인 이력"):
        h = call("GET", "/history")
        if h:
            st.dataframe(h, hide_index=True)

# ---------- D6 성능 관리 (S6) ----------
with tabs[5]:
    mdate = st.date_input("감시 기준일", value=date(2025, 8, 25), key="m").isoformat()
    if st.button("최근 8주 예측 성능 확인", key="b6"):
        st.session_state["metrics"] = call("GET", "/monitor/metrics", params={"base_date": mdate})
    m = st.session_state.get("metrics")
    if m:
        (st.error if m["status"] == "기준 초과" else st.success)(
            f"최근 8주 WAPE {m['wape']:.1%} (기준 {m['threshold']:.0%}) → {m['status']}")
        st.write(f"모델 {m['model_version']} (학습 마감 {m['model_cutoff']}) · Bias {m['bias']:+.1%}")
        st.line_chart(pd.DataFrame(m["weekly"]).set_index("week").rename(columns={"wape": "주별 WAPE"}))
        if st.button("재학습 실행", key="b6r"):
            rr = call("POST", "/model/retrain", json={"base_date": mdate})
            if rr:
                st.info(f"비교 구간 {rr['compare_weeks']}: 기존 {rr['old_wape']:.1%} vs 새 모델 {rr['new_wape']:.1%}")
                (st.success if rr["adopted"] else st.warning)(rr["decision"])
    with st.expander("재학습 이력"):
        ev = call("GET", "/model/events")
        if ev:
            st.dataframe(ev, hide_index=True)

# ---------- D7 Agent 질문 (S5, 거절 규칙) ----------
with tabs[6]:
    st.caption("예: 다음 4주 배추 가격 어때? / 다음 달 배추 얼마나 사 둘까? / 삼성전자 주가 알려줘 / 양파 가격은?")
    q = st.text_input("질문", value="다음 달 배추 얼마나 사 둘까?")
    if st.button("보내기", key="b7"):
        st.session_state["chat"] = call("POST", "/agent/chat", json={"message": q, "base_date": base, **company})
    a = st.session_state.get("chat")
    if a:
        (st.error if a["refused"] else st.success)(a["answer"])
        if a["tools_used"]:
            st.caption("사용한 도구: " + " → ".join(a["tools_used"]))
        for i, s in enumerate(a["sources"], 1):
            st.caption(f"[{i}] {s['title']} · {s['source']} · {s['date']}")
    st.divider()
    st.markdown("**데이터 누락 처리** (D7)")
    gap = st.date_input("누락 구간이 있는 기준일", value=date(2025, 3, 24), key="gap").isoformat()
    if st.button("이 날짜로 예측 시도", key="b7g"):
        call("POST", "/forecast/price", json={"base_date": gap})
