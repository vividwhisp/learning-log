import pytest

from src.self_corrective_rag import SelfCorrectiveRAG


class FakeSearcher:
    def __init__(self, results):
        self.results = results
        self.calls = []

    def search(self, query, tenant_id, limit=5, source=None):
        self.calls.append({
            "query": query,
            "tenant_id": tenant_id,
            "limit": limit,
            "source": source,
        })
        return self.results


def test_retrieve_and_grade_relevant_results(monkeypatch):
    results = [{"source": "kubernetes.md", "chunk_index": 1, "text": "Deployment manages replicas."}]
    expected_grade = {"relevant": True, "score": 0.9, "reason": "Directly answers the question."}
    expected_results = [
        {
            "source": "kubernetes.md",
            "chunk_index": 1,
            "text": "Deployment manages replicas.",
        }
    ]

    searcher = FakeSearcher(expected_results)
    def fake_grade_relevance(question, results):
        assert question == "How does a Deployment manage replicas?"
        assert results == expected_results
        return expected_grade

    

    monkeypatch.setattr(
        "src.self_corrective_rag.grade_relevance",
        fake_grade_relevance,
    )

    rag = SelfCorrectiveRAG(searcher=searcher)
    response = rag.retrieve_and_grade(
        query="How does a Deployment manage replicas?",
        tenant_id="alice_001",
        limit=3,
        source="kubernetes.md",
    )

    assert response == {"results": results, "grade": expected_grade}
    assert searcher.calls == [{
        "query": "How does a Deployment manage replicas?",
        "tenant_id": "alice_001",
        "limit": 3,
        "source": "kubernetes.md",
    }]


def test_retrieve_and_grade_irrelevant_results(monkeypatch):
    results = [{"source": "python.md", "chunk_index": 2, "text": "Python lists are mutable."}]
    expected_grade = {"relevant": False, "score": 0.1, "reason": "Does not answer the question."}
    searcher = FakeSearcher(results)

    monkeypatch.setattr(
        "src.self_corrective_rag.grade_relevance",
        lambda question, results: expected_grade,
    )

    rag = SelfCorrectiveRAG(searcher=searcher)
    response = rag.retrieve_and_grade(
        query="How do Kubernetes Services expose applications?",
        tenant_id="alice_001",
    )

    assert response["results"] == results
    assert response["grade"]["relevant"] is False


def test_empty_query_raises_value_error():
    rag = SelfCorrectiveRAG(searcher=FakeSearcher([]))

    with pytest.raises(ValueError, match="Query cannot be empty"):
        rag.retrieve_and_grade(
            query="   ",
            tenant_id="alice_001",
        )

def test_relevant_initial_results_skip_fallback(monkeypatch):
    results = [
        {
            "source": "kubernetes.md",
            "chunk_index": 1,
            "text": "A Deployment manages ReplicaSets.",
        }
    ]
    searcher = FakeSearcher(results)
    expected_grade = {
        "relevant": True,
        "score": 0.9,
        "reason": "The context answers the question.",
    }

    monkeypatch.setattr(
        "src.self_corrective_rag.grade_relevance",
        lambda question, results: expected_grade,
    )

    def fail_if_rewritten(query):
        raise AssertionError("Rewrite should not be called")

    monkeypatch.setattr(
        "src.self_corrective_rag.rewrite_query",
        fail_if_rewritten,
    )

    rag = SelfCorrectiveRAG(searcher=searcher)

    response = rag.retrieve_with_fallback(
        query="How does a Deployment manage replicas?",
        tenant_id="alice_001",
    )

    assert response["results"] == results
    assert response["grade"] == expected_grade
    assert response["used_fallback"] is False
    assert response["rewritten_query"] is None
    assert len(searcher.calls) == 1

def test_irrelevant_initial_results_trigger_one_fallback(monkeypatch):
    initial_results = [
        {
            "source": "python.md",
            "chunk_index": 2,
            "text": "Python lists are mutable.",
        }
    ]
    fallback_results = [
        {
            "source": "kubernetes.md",
            "chunk_index": 1,
            "text": "A Deployment manages ReplicaSets.",
        }
    ]

    class SequentialFakeSearcher:
        def __init__(self):
            self.calls = []

        def search(self, query, tenant_id, limit=5, source=None):
            self.calls.append({
                "query": query,
                "tenant_id": tenant_id,
                "limit": limit,
                "source": source,
            })

            if len(self.calls) == 1:
                return initial_results
            return fallback_results

    searcher = SequentialFakeSearcher()
    grades = [
        {
            "relevant": False,
            "score": 0.1,
            "reason": "Initial context is unrelated.",
        },
        {
            "relevant": True,
            "score": 0.9,
            "reason": "Fallback context answers the question.",
        },
    ]

    def fake_grade_relevance(question, results):
        return grades.pop(0)

    monkeypatch.setattr(
        "src.self_corrective_rag.grade_relevance",
        fake_grade_relevance,
    )
    monkeypatch.setattr(
        "src.self_corrective_rag.rewrite_query",
        lambda query: "Kubernetes Deployment ReplicaSet desired replicas",
    )

    rag = SelfCorrectiveRAG(searcher=searcher)

    response = rag.retrieve_with_fallback(
        query="How does it manage replicas?",
        tenant_id="alice_001",
        limit=3,
        source="kubernetes.md",
    )

    assert response["results"] == fallback_results
    assert response["grade"]["relevant"] is True
    assert response["used_fallback"] is True
    assert response["rewritten_query"] == (
        "Kubernetes Deployment ReplicaSet desired replicas"
    )
    assert len(searcher.calls) == 2

    # Ensure tenant and other retrieval constraints carry over to fallback.
    assert searcher.calls[1] == {
        "query": "Kubernetes Deployment ReplicaSet desired replicas",
        "tenant_id": "alice_001",
        "limit": 3,
        "source": "kubernetes.md",
    }

def test_fallback_still_irrelevant_cannot_answer(monkeypatch):
    results = [{"source": "docs", "text": "Some retrieved content"}]
    fake_searcher = FakeSearcher(results)

    grades = iter([
        {"relevant": False, "score": 0.2, "reason": "Initial results irrelevant"},
        {"relevant": False, "score": 0.1, "reason": "Fallback still irrelevant"},
    ])

    monkeypatch.setattr(
        "src.self_corrective_rag.grade_relevance",
        lambda question, results: next(grades),
    )

    rewrite_calls = []
    monkeypatch.setattr(
        "src.self_corrective_rag.rewrite_query",
        lambda query: rewrite_calls.append(query) or "rewritten query",
    )

    rag = SelfCorrectiveRAG(searcher=fake_searcher)
    result = rag.retrieve_with_fallback(
        query="original query",
        tenant_id="tenant-1",
        limit=5,
        source="docs",
    )

    assert result["can_answer"] is False
    assert result["used_fallback"] is True
    assert result["grade"]["relevant"] is False
    assert len(fake_searcher.calls) == 2
    assert rewrite_calls == ["original query"]

def test_relevant_fallback_can_answer(monkeypatch):
    results = [{"source": "docs", "text": "Relevant retrieved content"}]
    fake_searcher = FakeSearcher(results)

    grades = iter([
        {"relevant": False, "score": 0.2, "reason": "Initial results irrelevant"},
        {"relevant": True, "score": 0.9, "reason": "Fallback is relevant"},
    ])

    monkeypatch.setattr(
        "src.self_corrective_rag.grade_relevance",
        lambda question, results: next(grades),
    )
    monkeypatch.setattr(
        "src.self_corrective_rag.rewrite_query",
        lambda query: "rewritten query",
    )

    rag = SelfCorrectiveRAG(searcher=fake_searcher)
    result = rag.retrieve_with_fallback(
        query="original query",
        tenant_id="tenant-1",
        limit=5,
        source="docs",
    )

    assert result["can_answer"] is True
    assert result["grade"]["relevant"] is True
    assert len(fake_searcher.calls) == 2