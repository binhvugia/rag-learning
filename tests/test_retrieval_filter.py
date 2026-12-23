"""The `sources` filter must be applied before the cut to top_k. Real Chroma (in memory) with a fake embedding:
all chunks of big.pdf are closer to the question than those of small.pdf."""
import chromadb
import pytest

import query
import retrievers


@pytest.fixture
def col(monkeypatch):
    monkeypatch.setattr(query, "embed", lambda texts, model=None: [[1.0, 0.0] for _ in texts])
    client = chromadb.EphemeralClient()
    col = client.create_collection("filter-test", metadata={"hnsw:space": "cosine"})
    rows = [("big.pdf", i, [1.0, 0.01 * i], "nghỉ phép nghỉ phép năm") for i in range(10)]
    rows += [("small.pdf", i, [0.1, 1.0 + 0.1 * i], "nghỉ phép và rất nhiều chữ khác trong câu này") for i in range(3)]
    col.add(ids=[f"{s[:-4]}_p1_c{i}" for s, i, _, _ in rows], embeddings=[v for _, _, v, _ in rows],
            documents=[t for *_, t in rows], metadatas=[{"source": s, "page": 1, "chunk": i} for s, i, _, _ in rows])
    yield col
    client.delete_collection("filter-test")


@pytest.mark.parametrize("method", ["vector", "bm25", "hybrid"])
def test_filter_before_top_k(col, method):
    search = query.Retriever(col, {"retrieval": method})
    if method == "vector":  # without the filter small.pdf never reaches the top 2
        assert {h["source"] for h in search("nghỉ phép", 2)} == {"big.pdf"}
    hits = search("nghỉ phép", 2, ["small.pdf"])
    assert [h["source"] for h in hits] == ["small.pdf"] * 2
    assert all(h["distance"] is not None for h in hits)


def test_rerank_only_sees_the_chosen_files(col, monkeypatch):
    class Fake:
        def rerank(self, question, hits, top_k):
            assert {h["source"] for h in hits} == {"small.pdf"}
            return hits[:top_k]
    search = query.Retriever(col, {"retrieval": "vector", "rerank": True, "rerank_model": "fake"})
    monkeypatch.setitem(query._RERANKERS, "fake", Fake())
    assert len(search("nghỉ phép", 2, ["small.pdf"])) == 2


def test_warm_up_builds_bm25_once(col, monkeypatch):
    first = query.Retriever(col, {"retrieval": "hybrid"}).warm_up()
    monkeypatch.setattr(retrievers.BM25Index, "from_collection", lambda *a: pytest.fail("built twice"))
    assert query.Retriever(col, {"retrieval": "hybrid"}, bm25=first._bm25)("nghỉ phép", 2)
