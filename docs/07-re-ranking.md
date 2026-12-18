# 07. Re-ranking

## The idea

Retrieval is built for **speed** across thousands of chunks, so it's a bit
rough. Re-ranking takes just the shortlist retrieval returned and re-scores
each chunk with a slower, more accurate model that reads the question and
the chunk *together*.

Cheap-and-fast first, expensive-and-accurate on the survivors - the
standard RAG pattern.

```mermaid
flowchart LR
    A["Question"] --> B["Retrieval<br/>(fast, wide - ~12 candidates)"]
    B --> C["Jina Reranker<br/>(scores each question+chunk pair)"]
    C --> D["Re-ordered top 5"]
    D --> E["Passed to the model"]
```

## How it works here

- Retrieval pulls a **wide** shortlist (`RERANK_CANDIDATE_K = 12`).
- The **Jina Reranker** (`jina-reranker-v2-base-multilingual`), called over
  a plain REST API, scores every pair and returns the best.
- The top `TOP_K_RESULTS = 5` go to the model.

```python
from hr_assistant.reranker import rerank

candidates = get_retriever(vector_store, k=12).invoke(
    "Can I take annual leave right before my last day?"
)
top = rerank("Can I take annual leave right before my last day?", candidates, top_n=5)
```

The guarded search tool checks the category and source label before sending
an excerpt to the reranker. It applies the **relevance score** cutoff to
each excerpt and returns `NOT_FOUND` if none qualify. A malformed reranker
response raises an error instead of being mistaken for no matching policy.
Source labels identify the retrieved excerpts; the tool does not verify
citations in the model's final answer.

Run `python -m pytest -q tests/test_retrieval.py` after installing the
retrieval dependencies and pytest. These tests use an in-memory Qdrant
collection with fixed dense vectors and a simulated Jina HTTP response.
They do not call a live provider or validate hybrid search or score calibration.

## Watch out for

- Re-ranking can only re-order what retrieval already found - it can't
  bring back a chunk retrieval missed.
- Only re-rank a modest shortlist (10–20), never the whole store - the
  model is slow per pair.

Next: **[doc 08 - The Agent](08-the-agent.md)**.
