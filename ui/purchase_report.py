"""구매전략 검토 화면. 저장된 계산 결과만 사용하며 이력 조회 시 재계산하지 않는다."""
from base64 import b64encode
import re
from html import escape
from pathlib import Path

import streamlit as st

from report_pdf import render_pdf


def matches(report, base, company):
    saved = report["plan"]["company"]
    return report.get("base_date") == base and all(saved.get(k) == v for k, v in company.items())


def summary(r, status):
    plan, fc, risk = r["plan"], r["forecast"], r["supply"]
    weeks = plan["plan"]
    saved = plan["baseline_cost_won"] - plan["total_cost_won"]
    now, last = fc["current_price"], fc["weeks"][-1]
    scenarios = r["cost"]["scenarios"]
    pricing = [(w["label"], f'{now:,.1f}' if w["week_index"] == 0 else f'{w["price"]:,}', f'{w["buy_kg"]:,.0f}', f'{w["cost_won"]:,}',
                f'{w["end_stock_kg"]:,.0f}') for w in weeks]
    margins = [(s["scenario"], f'{s["cabbage_cost_won"]:,}', f'{s["unit_cost_won_per_kg"]:,}',
                f'{s["margin_pct"]:.1f}%') for s in scenarios]
    metrics = [
        ("이번 주 권장 구매량", f'{weeks[0]["buy_kg"]:,.0f}', "kg"),
        ("보관비 포함 총비용", f'{plan["total_cost_won"]:,}', "원"),
        (f'예상 절감액 · {plan["saving_pct"]:.1f}%', f'{saved:,}', "원"),
    ]
    sources, seen = [], set()
    for s in r["sources"]:
        link = re.search(r"https?://\S+", s["source"])
        url = link.group() if link else ""
        key = url or s["title"]
        if key not in seen:
            sources.append((s["title"], s["source"].replace(url, "").strip(), s["date"], url))
            seen.add(key)
    practice = fc.get("is_dummy") or fc.get("is_practice")
    mode = {"llm": "AI 작성", "template": "자동 요약", "numbers_only": "수치만 표시"}[r["report_source"]]
    check = "수치 검증 통과" if r["number_check_passed"] and r["report_source"] != "numbers_only" else "수치 검증 실패"
    period = f'기준일 {r["base_date"]}' if r.get("base_date") else "기준일 미기록"
    decision = " · ".join(v for v in [r.get("approver"), (r.get("decided_at") or "").replace("T", " ")] if v)
    note = r.get("purchase_opinion", r["report"])
    return dict(
        title=f'구매 계획 #{r["plan_id"]}   ·   {period}   ·   기준 주 {fc["base_week"]}',
        state=status[r["status"]], decision=decision, practice=practice, metrics=metrics,
        risk=risk["level"], reasons=" · ".join(risk["reasons"]),
        prices=[now]+[w["pred"] for w in fc["weeks"]],
        range_text=f'4주 뒤 {last["low"]:,.0f}~{last["high"]:,.0f}원/kg   ·   신뢰도 {fc["confidence"]}',
        tables=[("주차별 구매 계획", ("시점","단가(원/kg)","구매량(kg)","구매비(원)","기말 재고(kg)"), pricing),
                ("시나리오별 수익성", ("구분","배추 구매비(원)","김치 원가(원/kg)","이익률"), margins)],
        totals=f'총 구매량 {sum(w["buy_kg"] for w in weeks):,.0f}kg   ·   구매비 합계 {sum(w["cost_won"] for w in weeks):,}원',
        delivery=f'김치 납품 단가 {r["cost"]["delivery_price_won_per_kg"]:,}원/kg',
        mode=f"{mode}   ·   {check}", note=note, sources=sources,
        source_title=f'근거 자료 · 기준일 포함 {r["source_days"]}일' if "source_days" in r else "생성 당시 근거 자료",
    )


def trend(values):
    floor, span = min(values), max(values) - min(values)
    ys = [76 - 45 * (v-floor)/span if span else 53 for v in values]
    points = " ".join(f"{x},{y}" for x,y in zip(range(42,523,120),ys))
    marks = []
    for i, (v,y) in enumerate(zip(values,ys)):
        x = 42+i*120
        marks.append(f'<circle cx="{x}" cy="{y}" r="5" fill="#15654e" stroke="white" stroke-width="2"/>'
                     f'<text x="{x}" y="{y-12}" font-weight="700">{v:,}</text>'
                     f'<text x="{x}" y="110" fill="#52695e" font-size="13">{str(i)+"주 뒤" if i else "기준 주"}</text>')
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" font-family="Segoe UI,Malgun Gothic,sans-serif" viewBox="0 0 564 118" width="100%" role="img" aria-label="주별 예상 가격" '
            f'text-anchor="middle" font-size="15" fill="#17382f">'
            f'<polygon points="42,90 {points} 522,90" fill="#e8f5ef"/>'
            f'<polyline points="{points}" fill="none" stroke="#197657" stroke-width="3"/>'
            + "".join(marks) + "</svg>")
    encoded = b64encode(svg.encode()).decode()
    labels = ", ".join(f"{v:,}원" for v in values)
    return f'<img width="100%" src="data:image/svg+xml;base64,{encoded}" alt="기준 주부터 4주 뒤까지 {labels}">'


def grid(table, footer):
    title, headers, rows = table
    head = "".join(f"<th>{escape(v)}</th>" for v in headers)
    body = ""
    for row in rows:
        cells = "".join(f"<td>{escape(v)}</td>" for v in row)
        style = "focus" if row[0] in ("기준", "이번 주") else ""
        body += f'<tr class="{style}">{cells}</tr>'
    return (f'<section><h3>{title}</h3><div class="scroll"><table><thead><tr>{head}</tr></thead>'
            f'<tbody>{body}</tbody></table></div><small>{footer}</small></section>')


def display(d):
    css = Path(__file__).with_name("report.css").read_text(encoding="utf8")
    metrics = "".join(f'<div>{k}<strong>{v}<em>{u}</em></strong></div>' for k,v,u in d["metrics"])
    refs = []
    for title, source, day, url in d["sources"]:
        label = escape(title)
        if url:
            label = f'<a href="{escape(url)}" target="_blank" rel="noopener noreferrer">{label}</a>'
        refs.append(f'<div>{label}<small>{escape(source)} · {escape(day)}</small></div>')
    refs = "".join(refs) or "해당 기간에 일치하는 자료가 없습니다."
    level = {"높음":"high", "보통":"medium"}.get(d["risk"], "low")
    st.html(f'''<style>{css}</style>
    <article class="purchase">
      <header><div class="stamp"><span>{escape(d["title"])}</span><b>{d["state"]}</b></div>
        <div class="figures">{metrics}</div></header>
      <div class="pair market">
        <section><h3>배추 가격 전망 <small>원/kg</small></h3>{trend(d["prices"])}
          <small>{escape(d["range_text"])}</small></section>
        <section><h3>공급 위험 <b class="{level}">{escape(d["risk"])}</b></h3>
          <div class="reason">{escape(d["reasons"])}</div>
          <h3>구매 의견 <small>{d["mode"]}</small></h3><div>{escape(d["note"])}</div></section>
      </div>
      <div class="pair">{grid(d["tables"][0], d["totals"])}{grid(d["tables"][1], d["delivery"])}</div>
      <footer><h3>{escape(d["source_title"])}</h3>{refs}</footer>
    </article>''')


def review_report(call, base, company, status):
    ss = st.session_state
    context = (base, tuple(sorted(company.items())))
    changed = ss.get("review_context") != context and ss.get("review_id") is not None
    if ss.get("review_context") != context:
        ss.review_context = context
        ss.review_id = None
    create, info, download = st.columns([1.1, 4.4, 1.1])
    info.write(f'재고 {company["stock_kg"]:,.0f}kg　·　주간 필요량 {company["weekly_need_kg"]:,.0f}kg　·　'
                 f'저장 한도 {company["max_storage_kg"]:,.0f}kg　·　보관비 {company["holding_won_per_kg_week"]:g}원/kg·주')
    if create.button("보고서 만들기", type="primary", use_container_width=True):
        ss.review_id = None
        with st.spinner("구매 계획과 근거 자료를 정리하고 있습니다."):
            created = call("POST", "/report", json={"base_date": base, **company})
        if created:
            ss.review_id = created["plan_id"]
    if ss.review_id is None:
        if changed:
            st.info("조회 조건이 바뀌어 이전 보고서를 닫았습니다. 새 조건으로 보고서를 만들어 주세요.")
        else:
            st.caption("기준일과 공장 정보를 확인한 뒤 보고서를 만들거나, 이력에서 저장된 계획을 선택하세요.")
    else:
        r = call("GET", f"/report/{ss.review_id}")
        if r:
            d = summary(r, status)
            valid = matches(r, base, company)
            if not valid:
                st.warning("이력 열람 전용입니다. 기준일 또는 공장 조건이 다르거나 기존 보고서에 기준일이 없습니다.")
            if d["practice"]:
                st.warning("연습용 데이터입니다. 실제 구매에 사용하지 마세요.")
            display(d)
            try:
                pdf = render_pdf(d)
            except (ImportError, OSError) as e:
                st.warning(f"PDF 저장 환경을 확인해 주세요. {e}")
            else:
                download.download_button("PDF 저장", pdf, f'배추_구매전략_{r.get("base_date", r["forecast"]["base_week"])}_{r["plan_id"]}.pdf',
                                         "application/pdf", use_container_width=True)
            if r["status"] == "pending" and valid:
                a,b,c = st.columns([1,1,5])
                pid = r["plan_id"]
                c.caption(f'구매 계획 #{pid} · {base} 기준　승인하면 구매 계획이 확정됩니다.')
                yes = a.button("승인", key=f"approve_{pid}", type="primary", use_container_width=True)
                no = b.button("반려", key=f"reject_{pid}", use_container_width=True)
                if yes or no:
                    result = call("POST", f"/approval/{pid}", json={"decision": "approved" if yes else "rejected"})
                    if result:
                        st.rerun()
            elif r["status"] != "pending":
                st.write(f'{d["state"]} 완료 · {d["decision"]}')
    history = call("GET", "/history")
    with st.expander("구매 계획·승인 이력", expanded=ss.review_id is None):
        if history:
            for row in history:
                pid = row["plan_id"]
                view, details = st.columns([1,5])
                if view.button(f"#{pid} 열기", key=f"view_{pid}", use_container_width=True):
                    ss.review_id = pid
                    st.rerun()
                details.write(f'{row["base_week"]} 기준 주　·　{status[row["status"]]}　·　'
                              f'{row.get("approver") or "미지정"}　·　{(row.get("decided_at") or "처리 전").replace("T"," ")}')
        elif history == []:
            st.caption("아직 등록된 계획이 없습니다.")
