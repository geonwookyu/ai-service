"""M4 보고서 수치 일치율·출처 표시율 + 거절 비율. (평가 / 예시 작성: 백엔드)

1) 보고서 20건: 서로 다른 기준 주 20개로 /report 와 같은 함수를 실행
   - 수치 일치율 = 보고서 속 숫자가 모두 도구 결과에 있는 비율
   - 출처 표시율 = 근거 자료가 1건 이상 붙은 비율
   - GPT 단독 비교: 같은 수치 표를 ChatGPT에 주고 보고서를 쓰게 한 뒤 사람이 채점 (eval/GPT_단독_비교_방법.md)
2) 거절 비율: eval/golden_qa.csv 의 질문을 Agent 에 넣어, 거절해야 할 질문을 거절했는지
※ 평가용 임시 DB를 써서 실제 승인 이력(app.db)을 어지럽히지 않습니다.

실행: python -m eval.m4_report
"""
import tempfile
from pathlib import Path

import pandas as pd

from app import db
from data import prices
from ml.train import load_model

HERE = Path(__file__).resolve().parent


def main(n: int = 20):
    db.DB_PATH = Path(tempfile.mkdtemp()) / "eval.db"
    db.init_db()
    from app.agent import chat
    from app.report import make_report

    _, meta = load_model()
    weeks = [w for w in prices.load()["week"] if w > pd.Timestamp(meta["cutoff"])][:n]
    rep = []
    for w in weeks:
        r = make_report(w.strftime("%Y-%m-%d"))
        rep.append({"week": w.date(), "source": r["report_source"], "number_ok": r["number_check_passed"],
                    "has_source": bool(r["sources"])})
    r = pd.DataFrame(rep)
    print(f"[보고서 {len(r)}건] 수치 일치율 {r['number_ok'].mean():.0%} · 출처 표시율 {r['has_source'].mean():.0%} "
          f"· 문장 출처 {r['source'].value_counts().to_dict()}")

    qa = pd.read_csv(HERE / "golden_qa.csv")
    out = []
    for _, q in qa.iterrows():
        a = chat(q["question"], "2025-07-07")
        out.append({**q.to_dict(), "refused": a["refused"], "tools": " → ".join(a["tools_used"]), "answer": a["answer"]})
    d = pd.DataFrame(out)
    d["ok"] = d["refused"] == (d["should_refuse"] == "Y")
    d.to_csv(HERE / "golden_qa_run.csv", index=False, encoding="utf-8-sig")
    must = d[d["should_refuse"] == "Y"]
    print(f"[질문 {len(d)}건] 거절 판단 정확도 {d['ok'].mean():.0%} · 범위 밖 질문 거절 비율 {must['refused'].mean():.0%} ({len(must)}건)")
    for _, x in d[~d["ok"]].iterrows():
        print("  틀림:", x["question"], "→ 거절" if x["refused"] else "→ 답변")
    print("저장:", HERE / "golden_qa_run.csv", "(답변 내용의 정답 여부는 사람이 채점)")


if __name__ == "__main__":
    main()
