"""화면 (Streamlit). 담당: 프론트(karo-oo) 디자인·시세 화면 / 통합: 백엔드 (D1~D7 기능 연결). Codex·Claude 작성 보조.

메뉴 순서 = 데모 장면 순서
  가격·공급 위험(D1, D2) · 구매 계획·원가(D3, D4) · 보고서·승인(D5) · 성능 관리(D6) · Agent 질문(D7)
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
SCENARIOS = ["낙관", "기준", "비관"]   # 예측 범위 아래쪽 · 예측값 · 위쪽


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


def kpi(title, value, sub="", tone="", extra=""):
    return (f'<div class="kpi {tone}"><h3>{escape(title)}</h3><div class="v {tone}">{value}</div>'
            + (f'<p class="sub">{sub}</p>' if sub else "") + extra + "</div>")


RISK_TONE = {"높음": "high", "보통": "mid", "낮음": "low"}


def market_page():
    """D1 + D2: 요약 카드 3장(지금 가격 · 4주 뒤 예측 · 공급 위험) → 주 단위 차트 하나 → 자세히."""
    base = base_controls("배추 가격과 공급 위험")
    forecast = call("POST", "/forecast/price", json={"base_date": base, "weeks": 4})
    risk = call("POST", "/forecast/supply", json={"base_date": base})
    weekly = call("GET", "/prices/weekly", params={"base_date": base, "weeks": 26})
    if not forecast or not risk:
        return
    practice_note(forecast)

    # 1) 요약 카드: 왼쪽에서 오른쪽으로 "지금 → 앞으로 → 그래서 위험한가"
    a, b, c = st.columns(3, gap="medium")
    w4 = forecast["weeks"][-1]
    a.markdown(kpi(f"지금 가격 · 기준 주({forecast['base_week'][5:]} 주) 평균",
                   f"{forecast['current_price']:,.0f}<small>원/kg</small>",
                   "가락시장 경락가 · 상 등급 · 주 평균"), unsafe_allow_html=True)
    b.markdown(kpi(f"4주 뒤 예측 ({w4['week'][5:]} 주)",
                   f"{w4['pred']:,.0f}<small>원/kg · {change_text(w4['pred'], forecast['current_price'])}</small>",
                   f"범위 {w4['low']:,.0f} ~ {w4['high']:,.0f}원 · 신뢰도 {forecast['confidence']}", "accent"),
               unsafe_allow_html=True)
    reasons = "".join(f"<li>{escape(r)}</li>" for r in risk["reasons"])
    c.markdown(kpi("공급 위험", escape(risk["level"]), f"판단: {escape(risk['signal'])} + 기상",
                   RISK_TONE.get(risk["level"], ""), f"<ul>{reasons}</ul>"), unsafe_allow_html=True)

    # 2) 주 단위 차트 하나: 실제 주 평균 가격(초록) → 예측(주황, 범위) + 거래량(회색 막대)
    left, right = st.columns([2.1, 1], gap="large")
    with left:
        section("주 평균 가격 · 거래량 · 공급 위험 · 4주 예측", "최근 26주 + 앞으로 4주")
        if weekly and weekly["rows"]:
            frame = pd.DataFrame(weekly["rows"])
            frame["week"] = pd.to_datetime(frame["week"])
            pred = pd.DataFrame([{"week": pd.Timestamp(forecast["base_week"]), "price": forecast["current_price"], "label": "기준 주"}]
                                + [{"week": pd.Timestamp(w["week"]), "price": w["pred"], "label": f"{w['h']}주 뒤"}
                                   for w in forecast["weeks"]])
            x = alt.X("week:T", title=None, axis=alt.Axis(format="%m/%d", labelAngle=0))
            yp = alt.Y("price:Q", title="가격 (원/kg)", scale=alt.Scale(zero=False))
            # 공급 위험이 보통·높음이었던 주를 배경색으로 (그 주 기준 판정) → 경보 뒤에 값이 올랐는지 보임
            risk_weeks = frame[frame["risk"].isin(["높음", "보통"])].copy()
            risk_weeks["end"] = risk_weeks["week"] + pd.Timedelta(days=7)
            band = alt.Chart(risk_weeks).mark_rect(opacity=.16).encode(
                x="week:T", x2="end:T",
                color=alt.Color("risk:N", scale=alt.Scale(domain=["높음", "보통"], range=["#d23c32", "#e0a321"]), legend=None),
                tooltip=[alt.Tooltip("week:T", title="주"), alt.Tooltip("risk:N", title="공급 위험")])
            price_layers = alt.layer(
                alt.Chart(frame).mark_line(color=GREEN, strokeWidth=2.6).encode(
                    x=x, y=yp, tooltip=[alt.Tooltip("week:T", title="주"), alt.Tooltip("price:Q", title="주 평균", format=",.0f"),
                                        alt.Tooltip("risk:N", title="공급 위험")]),
                alt.Chart(pred).mark_line(color=ORANGE, strokeDash=[5, 3],
                                          point=alt.OverlayMarkDef(color=ORANGE, filled=True, size=55)).encode(
                    x=x, y=yp, tooltip=[alt.Tooltip("label:N", title="예측"), alt.Tooltip("price:Q", title="예측가", format=",.0f")]))
            if weekly["has_volume"]:
                vol = alt.Chart(frame).mark_bar(color="#c9d3cc", opacity=.7).encode(
                    x=x, y=alt.Y("volume_ton:Q", title="거래량 (톤)"),
                    tooltip=[alt.Tooltip("week:T", title="주"), alt.Tooltip("volume_ton:Q", title="거래량(톤)", format=",.0f")])
                chart = alt.layer(band, vol, price_layers).resolve_scale(y="independent")
            else:
                chart = alt.layer(band, price_layers)
            st.altair_chart(chart_style(chart, 300), theme=None, use_container_width=True)
            markup('<div class="plot-key"><span class="line-key">실제 주 평균 가격</span>'
                   '<span class="range-key">1~4주 예측가</span><span>회색 막대 = 거래량</span>'
                   '<span style="color:#d23c32">■ 공급 위험 높음</span><span style="color:#c98a12">■ 보통</span></div>')
    with right:
        section("주별 예측", "원/kg")
        markup(detail_list([(f"{w['h']}주 뒤 ({w['week'][5:]})", f"{w['pred']:,} ({w['low']:,}~{w['high']:,})")
                            for w in forecast["weeks"]]))
        section("공급 위험 판단 근거", "최근 2주 vs 이전 4주")
        entries = []
        if risk["drop_pct"] is not None:
            entries.append(("거래량 변화", f"{-risk['drop_pct']:+.1f}%"))
        if risk["price_rise_pct"] is not None:
            entries.append(("가격 변화", f"{risk['price_rise_pct']:+.1f}%"))
        entries += [("폭염 주", f"{risk['hot_weeks']}주"), ("2주 강수", f"{risk['rain2_mm']:,} mm")]
        markup(detail_list(entries))
        st.caption(f"모델 {forecast['model_version']} · 기준값은 logic/rules.yaml")

    # 3) 일별 시세는 필요할 때만
    with st.expander("일별 시세와 최근 거래 보기"):
        prices_section(base)


def prices_section(base):
    period = st.radio("조회 기간", [30, 90, 180], index=1, horizontal=True, format_func=lambda n: f"{n}일",
                      key="price_period")
    recent = call("GET", "/prices", params={"base_date": base, "days": period})
    forecast = call("POST", "/forecast/price", json={"base_date": base, "weeks": 4})
    rows = recent["rows"] if recent else []
    practice_note(recent)
    if recent is not None and not rows:
        st.info(f"기준일 이전 {period}일에 가격 자료가 없습니다. 다른 기준일을 선택하세요.")
        return forecast
    if not rows:
        return forecast

    plot, side = st.columns([1.85, 1], gap="large")
    with plot:
        section("가격 추이와 1~4주 예측", "원/kg")
        markup('<div class="plot-key"><span class="line-key">거래가 (일별)</span>'
               '<span class="range-key">주 평균 예측가 · 범위</span></div>')
        plot_prices(rows, forecast)
    with side:
        section("최근 거래", "원/kg")
        price_ledger(rows)
    return forecast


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
    if st.button("구매 계획 계산 (낙관·기준·비관)", type="primary"):
        plans = {s: call("POST", "/optimize/purchase", json={"base_date": base, "scenario": s, **company})
                 for s in SCENARIOS}
        st.session_state.plans = plans if all(plans.values()) else None
        st.session_state.cost = (call("POST", "/simulate/cost", json={"base_date": base, **company})
                                 if st.session_state.plans else None)
    plans, cost = st.session_state.get("plans"), st.session_state.get("cost")
    if not plans:
        return
    practice_note(plans["기준"])

    margin = {s["scenario"]: s["margin_pct"] for s in cost["scenarios"]} if cost else {}

    # 1) 시나리오 카드 3장: 가장 먼저 알고 싶은 "이번 주에 얼마나 사나"를 크게
    section("배추값이 이렇게 가면, 이렇게 사세요", "D3·D4 · 앞으로 5주")
    tone = {"낙관": "low", "기준": "", "비관": "high"}
    label = {"낙관": "낙관 · 예측보다 덜 오를 때", "기준": "기준 · 예측대로 갈 때", "비관": "비관 · 예측보다 더 오를 때"}
    for col, s in zip(st.columns(3, gap="medium"), SCENARIOS):
        p = plans[s]
        w4 = p["plan"][-1]["price"]
        extra = detail_list([("4주 뒤 배추값", f"{w4:,.0f} 원/kg"),
                             ("5주 총 구매량", f"{sum(r['buy_kg'] for r in p['plan']):,.0f} kg"),
                             ("총비용", f"{p['total_cost_won'] / 1e4:,.0f} 만원"),
                             ("매주 필요량만 살 때보다", f"{p['saving_pct']}% 절감"),
                             ("김치 이익률", f"{margin[s]:.1f}%" if s in margin else "-")])
        col.markdown(kpi(label[s], f"{p['plan'][0]['buy_kg']:,.0f}<small>kg 이번 주 구매</small>",
                         tone=tone[s], extra=extra), unsafe_allow_html=True)
    st.caption("낙관·기준·비관 = 가격 예측 범위의 아래쪽 · 예측값 · 위쪽 가격. 이익률은 기준 계획대로 샀을 때 배추값이 그렇게 가는 경우.")

    # 2) 주차별 구매량 비교 (막대) - 오를수록 앞당겨 사는 모습이 보임
    first = plans["기준"]["plan"]
    section("주차별 구매량 비교", "kg")
    buys = pd.DataFrame([{"주차": r["label"], "시나리오": s, "구매량": plans[s]["plan"][k]["buy_kg"],
                          "가격": plans[s]["plan"][k]["price"]}
                         for k, r in enumerate(first) for s in SCENARIOS])
    bars = alt.Chart(buys).mark_bar().encode(
        x=alt.X("주차:N", sort=[r["label"] for r in first], title=None, axis=alt.Axis(labelAngle=0)),
        xOffset=alt.XOffset("시나리오:N", sort=SCENARIOS),
        y=alt.Y("구매량:Q", title="구매량 (kg)"),
        color=alt.Color("시나리오:N", sort=SCENARIOS, scale=alt.Scale(range=["#7fb59a", GREEN, ORANGE]),
                        legend=alt.Legend(orient="top", title=None)),
        tooltip=["주차:N", "시나리오:N", alt.Tooltip("구매량:Q", format=",.0f"), alt.Tooltip("가격:Q", title="가격(원/kg)", format=",.0f")])
    st.altair_chart(chart_style(bars, 240), theme=None, use_container_width=True)
    for s in SCENARIOS:
        if plans[s]["note"]:
            st.info(plans[s]["note"])
            break

    # 3) 자세한 숫자는 펼쳐서
    with st.expander("주차별 자세한 표 보기"):
        rows = []
        for k, r in enumerate(first):
            row = {"주차": r["label"], "주 시작일": r["week"], "필요량(kg)": r["need_kg"]}
            row.update({f"{s} 가격": plans[s]["plan"][k]["price"] for s in SCENARIOS})
            row.update({f"{s} 구매량": plans[s]["plan"][k]["buy_kg"] for s in SCENARIOS})
            rows.append(row)
        table = pd.DataFrame(rows)
        st.dataframe(table.style.format("{:,.0f}", subset=table.columns[2:]), hide_index=True, use_container_width=True)
        if cost:
            shown = pd.DataFrame(cost["scenarios"]).rename(columns={
                "scenario": "시나리오", "cabbage_cost_won": "배추 구매비(원)",
                "unit_cost_won_per_kg": "김치 1kg 원가(원)", "margin_pct": "이익률(%)"})
            st.dataframe(shown.style.format({"배추 구매비(원)": "{:,.0f}", "김치 1kg 원가(원)": "{:,.0f}",
                                             "이익률(%)": "{:.1f}"}), hide_index=True, use_container_width=True)
            st.caption(f"납품 단가 {cost['delivery_price_won_per_kg']:,}원/kg · 생산량 {cost['kimchi_kg']:,}kg · 단가표는 가정 값")


# ---------- D5 보고서·승인 (S5, C7) ----------
def report_page():
    from purchase_report import review_report

    base = base_controls("구매전략 보고서")
    review_report(call, base, st.session_state.get("company", COMPANY_DEFAULT), STATUS)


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
PAGES = {"가격·공급 위험": market_page, "구매 계획·원가": buying_page,
         "보고서·승인": report_page, "성능 관리": monitor_page, "Agent 질문": questions_page}
choice = nav.radio("업무 메뉴", list(PAGES), horizontal=True, label_visibility="collapsed", key="desk_nav")
if "latest_trade" not in st.session_state:
    st.session_state.latest_trade = latest_trade_day() or DEMO_DATE
if "base" not in st.session_state:
    st.session_state.base = st.session_state.latest_trade
PAGES[choice]()
