"""10 · reranker - re-rank retrieved candidates with Jina's cross-encoder.

Retrieval (08) is fast but rough; the reranker reads the question and each
candidate chunk *together* and re-scores the shortlist. Plain REST call - no
extra SDK beyond `requests`. See https://jina.ai/reranker/
"""

import requests

from hr_assistant import config

JINA_RERANK_URL = "https://api.jina.ai/v1/rerank"


def rerank_with_scores(query: str, candidates: list, top_n: int = config.TOP_K_RESULTS) -> list[tuple]:
    """Re-rank candidates with Jina, returning (Document, relevance_score)
    pairs - the guarded search tool (hr_assistant/tools.py) uses the scores
    to gate on relevance, not just reorder. candidates is typically a wider
    shortlist (see RERANK_CANDIDATE_K)."""
    if not candidates:
        return []

    response = requests.post(
        JINA_RERANK_URL,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {config.JINA_API_KEY}",
        },
        json={
            "model": config.RERANKER_MODEL_NAME,
            "query": query,
            "top_n": top_n,
            "documents": [c.page_content for c in candidates],
            "return_documents": False,
        },
        timeout=30,
    )
    response.raise_for_status()

    payload = response.json()
    rows = payload.get("results") if isinstance(payload, dict) else None
    if not isinstance(rows, list):
        raise TypeError("Invalid reranker result list")

    ranked = []
    seen = set()
    for row in rows:
        index = row.get("index") if isinstance(row, dict) else None
        score = row.get("relevance_score") if isinstance(row, dict) else None
        if (
            type(index) is not int
            or not 0 <= index < len(candidates)
            or index in seen
            or type(score) not in (int, float)
            or not 0 <= score <= 1
        ):
            raise ValueError("Invalid reranker result: index or relevance score")
        seen.add(index)
        ranked.append((candidates[index], score))

    return sorted(ranked, key=lambda result: result[1], reverse=True)[:top_n]


def rerank(query: str,
    candidates: list,
    top_n: int = config.TOP_K_RESULTS) -> list:
    """Just the re-ordered Documents, no scores. Thin wrapper around
    rerank_with_scores()."""
    return [doc for doc, _score in rerank_with_scores(query, candidates, top_n)]
