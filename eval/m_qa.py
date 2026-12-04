"""평가: 문서 근거 답변을 GPT 단독과 비교 (평가 기준 A3). 담당: 팀장 / 예시 작성: 백엔드

eval/golden_qa.csv 의 질문을 우리 /ask 로 돌려 결과를 저장합니다.
채점(정답 여부)은 사람이 golden_qa_scored.csv 에 표시하는 방식을 권장합니다.
  열: id, question, expected, has_answer(Y/N), our_answer, our_found, our_sources, gpt_answer, our_correct, gpt_correct

실행: python -m eval.m_qa
"""
from pathlib import Path

import pandas as pd

from rag.ask import ask

HERE = Path(__file__).resolve().parent


def main():
    qa = pd.read_csv(HERE / "golden_qa.csv")
    out = []
    for _, r in qa.iterrows():
        res = ask(r["question"])
        out.append({**r.to_dict(), "our_answer": res["answer"], "our_found": res["found"],
                    "our_sources": "; ".join(s["title"] for s in res["sources"])})
    df = pd.DataFrame(out)
    df.to_csv(HERE / "golden_qa_run.csv", index=False, encoding="utf-8-sig")
    # 근거 없음 판단이 맞았는지 (답이 없어야 하는 질문에서 found=False 인가)
    no_ans = df[df["has_answer"] == "N"]
    if len(no_ans):
        print("근거 없음 정확도:", f"{(~no_ans['our_found']).mean() * 100:.0f}%", f"({len(no_ans)}건)")
    print("저장:", HERE / "golden_qa_run.csv", "→ 정답 여부를 사람이 채점하세요.")


if __name__ == "__main__":
    main()
