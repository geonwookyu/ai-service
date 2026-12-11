"""M2 공급 위험 경보 재현율: 실제로 가격이 급등하기 전에 경보를 냈는가. (평가 / 예시 작성: 백엔드)

정의 (예시 - 팀에서 확정)
  급등 사건 = 그 주 이후 2주 안에 가격이 25% 이상 오름
  경보      = 그 주 판정이 "보통" 또는 "높음"
  재현율    = 급등 사건 중 경보를 낸 비율   (기준선 "경보 없음" = 0%)
  정밀도    = 경보 중 실제 급등이 온 비율 (헛경보가 많은지)
실행: python -m eval.m2_supply
"""
import pandas as pd

from data import prices
from ml.supply import assess

RISE_PCT, WITHIN_WEEKS = 25, 2


def main():
    df = prices.load()
    s = df.set_index("week")["price"]
    rows = []
    for w in df["week"].iloc[6:]:
        future = s[(s.index > w) & (s.index <= w + pd.Timedelta(weeks=WITHIN_WEEKS))]
        if len(future) < WITHIN_WEEKS:
            continue
        try:
            level = assess(df, w)["level"]
        except Exception:
            continue
        rows.append({"week": w.date(), "level": level, "alert": level != "낮음",
                     "event": future.max() >= s[w] * (1 + RISE_PCT / 100)})
    r = pd.DataFrame(rows)
    ev, al = r[r["event"]], r[r["alert"]]
    print(f"기간 {r['week'].min()} ~ {r['week'].max()} ({len(r)}주), 급등 사건 {len(ev)}건, 경보 {len(al)}건")
    print(f"재현율 {ev['alert'].mean():.0%}  (기준선 '경보 없음' 0%)")
    print(f"정밀도 {al['event'].mean():.0%}  (경보 중 실제 급등 비율)")
    print("\n급등 사건별 경보 여부:")
    print(ev[["week", "level"]].to_string(index=False))


if __name__ == "__main__":
    main()
