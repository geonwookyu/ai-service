"""문서 검색: 질문과 가까운 문서 조각을 찾습니다. (LLM 아님, 코드)
(담당: AI / 예시 작성: 백엔드, 수업 17-2·18-2 내용을 가볍게 구현)

동작 방식 (벡터 검색)
  1) rag/docs 의 자료를 문단 단위 조각으로 나눔 (chunk)
  2) 조각과 질문을 숫자 벡터로 바꿈 (TF-IDF, 글자 2~3개 단위 → 한국어 띄어쓰기에 덜 민감)
  3) 코사인 유사도가 높은 순으로 k개 → MIN_SCORE 미만이면 버림 ("근거 없음" 거절 규칙)

더 좋은 검색이 필요하면: 임베딩 모델 + FAISS 로 바꾸기 (rag/build_index.py 참고)
반환 형식은 그대로 유지하세요 → docs/인터페이스.md
"""
import re
from pathlib import Path

DOCS_DIR = Path(__file__).resolve().parent / "docs"
MIN_SCORE = 0.12   # 근거로 인정할 최소 유사도. 질문 20개로 평가하면서 조정하세요.

_cache = {}


def _load_chunks() -> list[dict]:
    """docs 폴더의 .md/.txt 파일을 빈 줄 기준 문단으로 나눔. 맨 위 'title/source/date:' 줄은 출처 정보."""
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


def _index():
    """조각 목록과 벡터를 만들어 둠 (docs 폴더가 바뀌면 다시 만듦)."""
    stamp = tuple((p.name, p.stat().st_mtime) for p in sorted(DOCS_DIR.glob("*.*")))
    if _cache.get("stamp") != stamp:
        from sklearn.feature_extraction.text import TfidfVectorizer

        chunks = _load_chunks()
        vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 3))
        matrix = vec.fit_transform([c["title"] + " " + c["snippet"] for c in chunks]) if chunks else None
        _cache.update(stamp=stamp, chunks=chunks, vec=vec, matrix=matrix)
    return _cache["chunks"], _cache["vec"], _cache["matrix"]


# 같은 뜻 다른 표현 맞추기 (질문을 문서 표현에 맞게 바꿈)
SYNONYMS = {"배춧값": "배추 가격", "배추값": "배추 가격", "시세": "가격", "값이": "가격이"}


def _normalize(question: str) -> str:
    for a, b in SYNONYMS.items():
        question = question.replace(a, b)
    return question


def search(question: str, k: int = 3, until: str | None = None) -> list[dict]:
    """until: 이 날짜(YYYY-MM-DD) 이후에 나온 자료는 쓰지 않음 → 기준일에 몰랐던 미래 자료를 근거로 쓰지 않기 위함."""
    chunks, vec, matrix = _index()
    if not chunks:
        return []
    from sklearn.metrics.pairwise import cosine_similarity

    scores = cosine_similarity(vec.transform([_normalize(question)]), matrix)[0]
    ranked = sorted(zip(scores, chunks), key=lambda x: x[0], reverse=True)
    if until:
        ranked = [(s, c) for s, c in ranked if not c["date"] or c["date"] <= until]
    return [{**c, "score": round(float(s), 3)} for s, c in ranked[:k] if s >= MIN_SCORE]


if __name__ == "__main__":
    for q in ["배추 가격이 왜 오르나요?", "김장철에 배추값", "삼성전자 주가 알려줘", "김치 공장 직원 평균 연봉은?"]:
        hits = search(q)
        print(f"\nQ: {q}  → {len(hits)}건")
        for h in hits:
            print(f"   {h['score']}  {h['snippet'][:50]}")
