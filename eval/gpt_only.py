"""M1 비교용 "GPT 단독" 예측을 자동으로 채움. (평가 / 예시 작성: 백엔드, AI 지원)

GPT 단독 = 우리 모델 없이, 사람이 ChatGPT에 최근 시세만 주고 "4주 뒤까지 가격을 예측해 줘"라고 묻는 경우.
  - 각 시점(origin)마다 그 주까지의 가락시장 주간 평균가 12주만 보여 줌 (미래 정보 없음)
  - 1~4주 뒤 예측가를 JSON 으로 받아 eval/m1_results.csv 의 gpt_pred 칸에 채움
  - 시점은 --every 주 간격으로 고름 (기본 3주 → 약 25회 호출). 이미 채운 칸은 건너뜀 (--redo 면 다시)

순서: python -m eval.m1_prediction  →  python -m eval.gpt_only  →  python -m eval.m1_prediction (비교표에 GPT 단독 추가)
LLM 설정은 .env 를 그대로 씀 (학교 BAZE gpt-5.4-mini). 호출 기록·비용은 app.db 의 llm_log 에 남음.
"""
import argparse
import json
import re

import pandas as pd

from app import llm
from data import prices
from eval.m1_prediction import OUT

SYSTEM = ("너는 농산물 가격 분석가다. 주어진 주간 배추 도매가격(원/kg)만 보고 앞으로 1~4주 뒤 주간 평균가를 예측한다. "
          '설명 없이 JSON 한 줄로만 답한다. 예: {"h1": 950, "h2": 980, "h3": 1010, "h4": 1040}')


def ask(origin: pd.Timestamp, hist: pd.DataFrame) -> dict | None:
    lines = "\n".join(f"{w:%Y-%m-%d} 주: {p:,.0f}원/kg" for w, p in zip(hist["week"], hist["price"]))
    user = (f"서울 가락시장 배추(상품) 주간 평균 도매가격입니다. 마지막 주는 {origin:%Y-%m-%d} 주입니다.\n{lines}\n\n"
            "1주 뒤, 2주 뒤, 3주 뒤, 4주 뒤 주간 평균가(원/kg)를 예측해 JSON 으로만 답하세요.")
    text = llm.generate(SYSTEM, user, purpose="eval_gpt_only")
    if not text:
        return None
    m = re.search(r"\{.*?\}", text, re.S)
    try:
        d = json.loads(m.group(0)) if m else {}
        return {h: float(str(d[f"h{h}"]).replace(",", "")) for h in (1, 2, 3, 4)}
    except (KeyError, ValueError, TypeError):
        print(f"  답을 읽지 못함: {text[:80]}")
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--every", type=int, default=3, help="몇 주 간격으로 시점을 고를지 (기본 3)")
    ap.add_argument("--redo", action="store_true", help="이미 채운 칸도 다시 예측")
    args = ap.parse_args()

    if not OUT.exists():
        raise SystemExit("먼저 python -m eval.m1_prediction 을 실행하세요.")
    res = pd.read_csv(OUT, parse_dates=["origin", "target"])
    df = prices.load()
    origins = sorted(res["origin"].unique())[::args.every]
    done = 0
    for o in origins:
        o = pd.Timestamp(o)
        mask = res["origin"] == o
        if not args.redo and res.loc[mask, "gpt_pred"].notna().all():
            continue
        hist = df[df["week"] <= o].tail(12)
        pred = ask(o, hist)
        if pred is None:
            print(f"{o.date()} 실패 (건너뜀)")
            continue
        for h, v in pred.items():
            res.loc[mask & (res["h"] == h), "gpt_pred"] = round(v)
        done += 1
        print(f"{o.date()} → " + ", ".join(f"{h}주 뒤 {v:,.0f}" for h, v in pred.items()))

    for c in ("origin", "target"):
        res[c] = res[c].dt.strftime("%Y-%m-%d")
    res.to_csv(OUT, index=False, encoding="utf-8-sig")
    print(f"\n{done}개 시점 채움 → {OUT.name}. 이제 python -m eval.m1_prediction 을 다시 실행하세요.")


if __name__ == "__main__":
    main()
