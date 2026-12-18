from unittest.mock import Mock

import pytest
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_qdrant import QdrantVectorStore
from qdrant_client import QdrantClient, models

from hr_assistant import config, reranker, tools


def policy(source, text, category=None):
    return Document(
        page_content=text,
        metadata={"source": source, "policy_category": category or "Leave"},
    )


def mock_jina(monkeypatch, results):
    response = Mock()
    response.json.return_value = {"results": results}
    post = Mock(return_value=response)
    monkeypatch.setattr(reranker.requests, "post", post)
    return post


class ConstantEmbeddings(Embeddings):
    def embed_query(self, text):
        return [1.0, 0.0]

    def embed_documents(self, texts):
        return [self.embed_query(text) for text in texts]


def test_search_cites_only_relevant_hr_evidence(monkeypatch):
    client = QdrantClient(":memory:")
    try:
        client.create_collection(
            "policies", vectors_config=models.VectorParams(size=2, distance=models.Distance.COSINE)
        )
        store = QdrantVectorStore(client, "policies", embedding=ConstantEmbeddings())
        store.add_documents([
            policy("leave.pdf", "Annual leave accrues monthly."),
            policy("travel.pdf", "Use the travel portal."),
            policy("sales.pdf", "Sales targets are quarterly.", category="Sales"),
        ])
        response = Mock()

        def respond(url, **kwargs):
            documents = kwargs["json"]["documents"]
            assert set(documents) == {"Annual leave accrues monthly.", "Use the travel portal."}
            response.json.return_value = {"results": [
                {"index": documents.index("Annual leave accrues monthly."), "relevance_score": 0.9},
                {"index": documents.index("Use the travel portal."), "relevance_score": 0.1},
            ]}
            return response

        monkeypatch.setattr(reranker.requests, "post", respond)
        answer = tools.create_guarded_search_tool(store).invoke({"question": "How does leave accrue?"})
        assert answer == "[Source: leave.pdf] (relevance: 0.90)\nAnnual leave accrues monthly."
    finally:
        client.close()


def test_search_returns_no_evidence_when_metadata_has_no_source(monkeypatch):
    store = Mock()
    store.as_retriever.return_value.invoke.return_value = [
        policy(None, "Unattributed policy."),
    ]
    post = mock_jina(monkeypatch, [{"index": 0, "relevance_score": 0.9}])
    result = tools.create_guarded_search_tool(store).invoke({"question": "What is our leave policy?"})
    assert result == tools.NOT_FOUND_SENTINEL
    post.assert_not_called()


def test_search_abstains_when_only_attributable_hr_match_is_too_weak(monkeypatch):
    store = Mock()
    store.as_retriever.return_value.invoke.return_value = [
        policy("sales.pdf", "Do not send this to the reranker.", category="Sales"),
        policy("leave.pdf", "Weak evidence."),
    ]
    post = mock_jina(monkeypatch, [{"index": 0, "relevance_score": config.RELEVANCE_THRESHOLD / 2}])
    assert tools.create_guarded_search_tool(store).invoke({"question": "Does this leave carry over?"}) == (
        tools.NOT_FOUND_SENTINEL
    )
    assert post.call_args.kwargs["json"]["documents"] == ["Weak evidence."]


@pytest.mark.parametrize("rows", [
    [{"index": -1, "relevance_score": 0.9}],
    [{"index": 0, "relevance_score": float("nan")}],
    [{"index": 0, "relevance_score": 0.9}, {"index": 0, "relevance_score": 0.8}],
])
def test_reranker_rejects_invalid_candidate_mapping(monkeypatch, rows):
    mock_jina(monkeypatch, rows)
    with pytest.raises(ValueError, match="Invalid reranker result"):
        reranker.rerank_with_scores("leave", [policy("leave.pdf", "Accrues monthly.")])
