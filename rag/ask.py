"""문서 근거로 질문에 답하기 = 검색(코드) + 문장 작성(LLM).

담당: AI   코드 출처: 직접 작성 (프롬프트 구조는 수업 13차시 LCEL 예제 참고)

규칙
  - 근거(검색 결과)가 없으면 답하지 않는다 → found=False, "근거 없음"
  - LLM에게는 찾은 문서 조각만 주고, 그 안에서만 답하게 한다
  - LLM이 실패하거나 demo 모드면 찾은 조각을 그대로 보여 준다
"""
from app import llm
from rag.search import search

SYSTEM_PROMPT = (
    "너는 농산물 수급 자료를 요약해 주는 도우미다. "
    "반드시 아래 [자료] 안의 내용만 근거로 답하고, 자료에 없는 사실이나 숫자는 쓰지 마라. "
    "자료로 답할 수 없으면 '자료에서 근거를 찾을 수 없습니다'라고만 답하라. "
    "답변은 3문장 이내, 끝에 사용한 자료 번호를 [1]처럼 표시하라."
)


def ask(question: str, until: str | None = None) -> dict:
    hits = search(question, until=until)
    if not hits:
        return {"answer": "자료에서 근거를 찾을 수 없습니다. (근거 없음)", "found": False,
                "sources": [], "is_dummy": False}

    context = "\n".join(f"[{i + 1}] {h['title']} ({h['date']}): {h['snippet']}" for i, h in enumerate(hits))
    text = llm.generate(SYSTEM_PROMPT, f"[자료]\n{context}\n\n[질문]\n{question}", purpose="ask")
    if not text:  # demo 모드 또는 LLM 오류
        text = "관련 자료 요약: " + " / ".join(h["snippet"][:80] for h in hits)

    sources = [{k: h[k] for k in ("title", "source", "date", "snippet")} for h in hits]
    return {"answer": text, "found": True, "sources": sources,
            "is_dummy": any(h["is_dummy"] for h in hits)}


if __name__ == "__main__":
    print(ask("배추 가격이 왜 오르나요?"))
    print(ask("삼성전자 주가 알려줘"))
