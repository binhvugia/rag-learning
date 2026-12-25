"""Week 3, day 4 — more ways to find chunks than vector search alone.

  vector_search()   embedding of the question vs embeddings of the chunks (what query.retrieve() does)
  bm25_search()     keyword search: BM25Okapi (rank_bm25) over the words of every chunk
  hybrid_search()   vector top-N + BM25 top-N, merged with Reciprocal Rank Fusion (RRF)
  Reranker          cross-encoder: reads (question, chunk) TOGETHER and scores the pair; used to re-sort
                    the top-N of another method and keep the best k

Every function returns hits in the same shape as query.retrieve(): dicts with chunk_id, text, source, page,
chunk, ocr, distance (cosine distance, None for chunks that vector search did not return) + its own score
("bm25", "rrf" or "rerank").

Why RRF and not "add the scores": BM25 scores (0..20+) and cosine distances (0..1) are on different scales.
RRF only uses the RANK: score(chunk) = sum over the lists of 1 / (rrf_k + rank). rrf_k = 60 comes from
Cormack et al. 2009; a large rrf_k makes rank 1 and rank 5 count almost the same.

Needs:  pip install rank-bm25                 (BM25)
        pip install -r requirements-rerank.txt     (reranker; downloads the model from Hugging Face the first time)
"""
import re

from llm import embed

TOKEN = re.compile(r"\w+", re.UNICODE)  # \w keeps Vietnamese letters with accents: "trả", "thù"


def tokenize(text):
    """Lower-case words. 'Raspberry Pi 5 (8GB)' -> ['raspberry', 'pi', '5', '8gb']."""
    return TOKEN.findall(text.lower())


# ------------------------------------------------------------------ vector
def vector_search(col, question, top_k, query_vec=None, sources=None):
    """Same as query.retrieve(); pass query_vec to reuse an embedding you already have.
    sources: only search in these files. Chroma filters BEFORE taking the top_k, so the result still has
    top_k chunks (filtering the finished top_k could leave none)."""
    vec = query_vec if query_vec is not None else embed([question])[0]
    res = col.query(query_embeddings=[vec], n_results=top_k, where={"source": {"$in": list(sources)}} if sources else None,
                    include=["documents", "metadatas", "distances"])
    return [{"chunk_id": cid, "text": doc, "distance": dist, **meta}
            for cid, doc, meta, dist in zip(res["ids"][0], res["documents"][0],
                                            res["metadatas"][0], res["distances"][0])]


# ------------------------------------------------------------------ BM25
class BM25Index:
    """BM25 over all chunks of a Chroma collection (built in memory: ~1 s for a few thousand chunks).
    k1: how fast repeating a word stops adding score; b: how much long chunks are penalised (0 = not at all)."""

    def __init__(self, chunks, k1=1.5, b=0.75):
        try:
            from rank_bm25 import BM25Okapi
        except ImportError:
            raise SystemExit("rank_bm25 is missing. Run: pip install rank-bm25")
        self.chunks, self.k1, self.b = chunks, k1, b
        self.bm25 = BM25Okapi([tokenize(c["text"]) for c in chunks], k1=k1, b=b)

    @classmethod
    def from_collection(cls, col, **kw):
        data = col.get(include=["documents", "metadatas"])
        chunks = [{"chunk_id": cid, "text": doc, **meta}
                  for cid, doc, meta in zip(data["ids"], data["documents"], data["metadatas"])]
        return cls(chunks, **kw)


def bm25_search(index, question, top_k, sources=None):
    """sources: only rank the chunks of these files (filtered before the cut to top_k, like vector_search)."""
    scores = index.bm25.get_scores(tokenize(question))
    allowed = [i for i, c in enumerate(index.chunks) if not sources or c["source"] in sources]
    order = sorted(allowed, key=lambda i: -scores[i])[:top_k]
    return [{**index.chunks[i], "distance": None, "bm25": round(float(scores[i]), 4)} for i in order]


# ------------------------------------------------------------------ hybrid (RRF)
def rrf_fuse(rankings, rrf_k=60, top_k=None):
    """Merge several ranked lists of hits. A chunk found by both lists gets both contributions."""
    score, first_seen = {}, {}
    for hits in rankings:
        for rank, h in enumerate(hits, start=1):
            score[h["chunk_id"]] = score.get(h["chunk_id"], 0.0) + 1.0 / (rrf_k + rank)
            seen = first_seen.setdefault(h["chunk_id"], dict(h))
            if seen.get("distance") is None and h.get("distance") is not None:
                seen["distance"] = h["distance"]  # keep the vector distance if any list has it
    order = sorted(score, key=lambda cid: -score[cid])[:top_k]
    return [{**first_seen[cid], "rrf": round(score[cid], 5)} for cid in order]


def hybrid_search(col, index, question, top_k, candidates=20, rrf_k=60, query_vec=None, sources=None):
    """Vector top-`candidates` + BM25 top-`candidates`, fused with RRF, keep top_k."""
    vec = vector_search(col, question, candidates, query_vec, sources)
    kw = bm25_search(index, question, candidates, sources)
    return rrf_fuse([vec, kw], rrf_k, top_k)


# ------------------------------------------------------------------ reranker
class Reranker:
    """Cross-encoder reranker. bge-reranker-v2-m3 (~2.3 GB) is multilingual (Vietnamese questions are fine);
    bge-reranker-base (~1.1 GB) is faster but trained on English + Chinese only."""

    def __init__(self, model="BAAI/bge-reranker-v2-m3", max_length=512):
        try:
            from sentence_transformers import CrossEncoder
        except ImportError:
            raise SystemExit("sentence-transformers is missing. Run: pip install -r requirements-rerank.txt "
                             "(or skip the reranker with --no-rerank)")
        self.name = model
        self.model = CrossEncoder(model, max_length=max_length)

    def rerank(self, question, hits, top_k=None):
        if not hits:
            return []
        scores = self.model.predict([(question, h["text"]) for h in hits])
        order = sorted(range(len(hits)), key=lambda i: -float(scores[i]))[:top_k]
        return [{**hits[i], "rerank": round(float(scores[i]), 4)} for i in order]
