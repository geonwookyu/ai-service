"""문서 검색: 질문과 가까운 문서 조각을 찾습니다. (LLM 아님, 코드)

담당: (미정)   코드 출처: 직접 작성 (FAISS 부분은 수업 17-2, 24-2 코드 기반으로 확장 예정)

지금은 "단어 겹침" 방식의 간단한 검색이 들어 있어서, 설치 없이 바로 돌아갑니다.
담당자가 할 일:
  1) rag/docs/ 에 실제 자료(수급 보고서, 뉴스 등)를 넣기  → 형식은 rag/docs/README.md
  2) rag/build_index.py 로 FAISS 인덱스 만들기 (임베딩 검색)
  3) 아래 search() 를 FAISS 검색으로 바꾸기. 반환 형식은 그대로 유지
  4) MIN_SCORE(근거로 인정할 최소 점수)를 평가 결과를 보고 조정
"""
import re
from pathlib import Path

DOCS_DIR = Path(__file__).resolve().parent / "docs"
MIN_SCORE = 0.15   # 이보다 낮으면 "근거 없음"으로 처리 (거절 규칙)


def _load_chunks() -> list[dict]:
    """docs 폴더의 .md/.txt 파일을 빈 줄 기준 문단으로 나눔. 맨 위 '키: 값' 줄은 출처 정보."""
    chunks = []
    for path in sorted(DOCS_DIR.glob("*.*")):
        if path.suffix not in (".md", ".txt") or path.name.lower() == "readme.md":
            continue
        text = path.read_text(encoding="utf-8")
        meta = dict(re.findall(r"^(title|source|date):\s*(.+)$", text, flags=re.M))
        body = re.sub(r"^(title|source|date):.*$", "", text, flags=re.M)
        for para in [p.strip() for p in body.split("\n\n") if p.strip()]:
            chunks.append({
                "title": meta.get("title", path.stem),
                "source": meta.get("source", path.name),
                "date": meta.get("date", ""),
                "snippet": para,
                "is_dummy": path.name.startswith("_"),
            })
    return chunks


def _tokens(s: str) -> set[str]:
    return {t for t in re.findall(r"[가-힣A-Za-z0-9]{2,}", s)}


def search(question: str, k: int = 3) -> list[dict]:
    """질문과 가까운 조각 k개를 점수 순으로 돌려줌. 점수가 MIN_SCORE 미만이면 빼고 돌려줌."""
    q = _tokens(question)
    results = []
    for c in _load_chunks():
        d = _tokens(c["snippet"] + " " + c["title"])
        score = len(q & d) / max(1, len(q))
        if score >= MIN_SCORE:
            results.append({**c, "score": round(score, 3)})
    return sorted(results, key=lambda x: x["score"], reverse=True)[:k]


if __name__ == "__main__":
    for r in search("배추 가격이 왜 오르나요?"):
        print(r["score"], r["title"], "-", r["snippet"][:60])
