"""Steps 4 & 5 — question -> top-k chunks -> grounded prompt -> LLM answer with sources.

Usage:
  python query.py "What is the refund policy?"     # one question
  python query.py                                  # interactive mode
  python query.py -v "..."                         # also print the retrieved chunks

Every session is logged to runs/<time>/ (config, prompt, question, retrieved chunks, answer).
"""
import json
import math
import re
import sys
import time
from pathlib import Path

import config
from llm import chat, embed
from run_log import RunLog


def load_prompt(version=None):
    """System prompt for a version, read from prompts/prompt_<version>.txt (prompt_version in config.yaml)."""
    version = version or config.PROMPT_VERSION
    path = Path(config.PROMPTS_DIR) / f"prompt_{version}.txt"
    if not path.exists():
        sys.exit(f"Prompt '{version}' not found: {path}. Check prompt_version in config.yaml.")
    return path.read_text(encoding="utf-8").strip()


def open_index():
    """Open the main collection and check it was built with the settings in config.yaml."""
    client = config.chroma_client()
    try:
        col = client.get_collection(config.COLLECTION)
    except Exception:
        sys.exit("No index found. Run ingest.py, then embed_store.py.")
    meta = col.metadata or {}
    built_model = meta.get("embedding_model")
    if built_model and built_model != config.EMBED_MODEL:
        sys.exit(f"The index was built with embedding model '{built_model}' but config.yaml says "
                 f"'{config.EMBED_MODEL}'. Vectors from different models can't be compared: "
                 f"run embed_store.py again (or change config.yaml back).")
    if not built_model:
        print("Warning: index built by an old embed_store.py (no settings saved). Run ingest.py + embed_store.py again.")
    elif ((meta.get("chunk_size"), meta.get("overlap"), meta.get("chunker", "fixed"))
          != (config.CHUNK_SIZE, config.CHUNK_OVERLAP, config.CHUNKER)):
        print(f"Warning: index uses chunker={meta.get('chunker', 'fixed')}, chunk_size={meta.get('chunk_size')}, "
              f"overlap={meta.get('overlap')} but config.yaml says {config.CHUNKER} "
              f"{config.CHUNK_SIZE}/{config.CHUNK_OVERLAP}. Run ingest.py + embed_store.py to apply.")
    return col


def index_info(col):
    meta = {k: v for k, v in (col.metadata or {}).items() if k != "docs"}
    return {"collection": col.name, "chunks": col.count(), **meta}


def retrieve(collection, question, top_k=None):
    """Return the top-k chunks as a list of dicts: chunk_id, text, source, page (or section), chunk, ocr, distance."""
    res = collection.query(
        query_embeddings=embed([question]),
        n_results=top_k or config.TOP_K,
        include=["documents", "metadatas", "distances"],
    )
    return [{"chunk_id": cid, "text": doc, "distance": dist, **meta}
            for cid, doc, meta, dist in zip(res["ids"][0], res["documents"][0],
                                            res["metadatas"][0], res["distances"][0])]


# ------------------------------------------------------------------ retrieval pipeline (week 3)
DECOMPOSE_SCHEMA = {"type": "object", "properties": {"sub_questions": {
    "type": "array", "items": {"type": "string"}, "minItems": 1, "maxItems": 3}}, "required": ["sub_questions"]}
_RERANKERS = {}  # model name -> Reranker, loaded once per process (loading takes about a minute)


def decompose_question(question, prompt_file="decompose_v1"):
    """Ask the LLM to split a question into self-contained sub-questions (1 = not split). Never fails:
    any problem returns [question]."""
    path = Path(config.PROMPTS_DIR) / f"{prompt_file}.txt"
    try:
        raw = chat([{"role": "system", "content": path.read_text(encoding="utf-8").strip()},
                    {"role": "user", "content": question}], temperature=0, fmt=DECOMPOSE_SCHEMA)
        subs = [s.strip() for s in json.loads(raw)["sub_questions"] if isinstance(s, str) and s.strip()]
    except Exception as e:  # bad JSON, missing file...: fall back to the plain question
        print(f"    (decompose failed: {e})")
        return [question]
    return subs[:3] or [question]


# refers_to comes first: the model has to work out what "that person" means before it writes the question
REWRITE_SCHEMA = {"type": "object", "properties": {"refers_to": {"type": "string"}, "question": {"type": "string"}},
                  "required": ["refers_to", "question"]}
HISTORY_TURNS = 3      # how many earlier turns the rewriting sees: older ones rarely matter and slow it down
HISTORY_CHARS = 600    # each earlier answer is cut to this length


def rewrite_question(question, history, prompt_file="rewrite_v2"):
    """Turn a follow-up question ("and for new employees?") into one that can be searched on its own.
    history: [(question, answer), ...], oldest first. Without history the question is returned unchanged and no
    LLM is called. A bad rewrite (no JSON, empty, other language) also returns the original question."""
    if not history:
        return question
    talk = "\n".join(f"User: {q}\nAssistant: {a[:HISTORY_CHARS]}" for q, a in history[-HISTORY_TURNS:])
    path = Path(config.PROMPTS_DIR) / f"{prompt_file}.txt"
    try:
        raw = chat([{"role": "system", "content": path.read_text(encoding="utf-8").strip()},
                    {"role": "user", "content": f"Conversation:\n{talk}\nNew question: {question}"}],
                   temperature=0, fmt=REWRITE_SCHEMA)
        new = " ".join(json.loads(raw)["question"].split())
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        print(f"    (rewrite failed: {e})")
        return question
    if not new or len(new) > 1000 or answer_language(new) != answer_language(question):
        return question
    return new


def _cosine_distance(a, b):
    dot = sum(x * y for x, y in zip(a, b))
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(y * y for y in b))
    return 1 - dot / (na * nb) if na and nb else 1.0


class Retriever:
    """Finds the chunks for a question, with the retrieval settings of config.yaml (or a snapshot of it):
      retrieval: vector | bm25 | hybrid      how candidates are found (retrievers.py)
      rerank: true/false                     re-sort `rerank_candidates` candidates with a cross-encoder, keep top_k
      decompose: true/false                  LLM splits a multi-part question; each part is searched on its own
                                             and the lists are merged in turns (1st of each, 2nd of each, ...)
                                             up to top_k chunks, so the context stays as long as without it
    Every hit gets a cosine `distance` (also BM25-only hits) so logs and metrics work the same for every method.
    After each call, self.last holds what happened: sub-questions and time per step."""

    def __init__(self, col, settings=None, bm25=None):
        """bm25: a BM25Index that is already built, to share one between several Retrievers."""
        s = settings or config.RAW
        self.col = col
        self.method = s.get("retrieval", "vector")
        if self.method not in ("vector", "bm25", "hybrid"):
            raise SystemExit(f"retrieval must be vector, bm25 or hybrid, not '{self.method}'")
        self.rerank = bool(s.get("rerank", False))
        self.rerank_model = s.get("rerank_model", "BAAI/bge-reranker-v2-m3")
        self.decompose_prompt = s.get("decompose_prompt") or "decompose_v1"  # prompts/<name>.txt
        self.candidates = int(s.get("rerank_candidates", 20))
        self.rrf_k = int(s.get("rrf_k", 60))
        self.decompose = bool(s.get("decompose", False))
        self._bm25 = bm25
        self.last = {}

    def describe(self):
        return (self.method + (f" + rerank ({self.rerank_model}, {self.candidates} candidates)" if self.rerank else "")
                + (f" + {self.decompose_prompt}" if self.decompose else ""))

    def warm_up(self):
        """Load now what the first question would otherwise wait for: the BM25 index and the reranker."""
        if self.method != "vector":
            self._bm25_index()
        if self.rerank:
            self._reranker()
        return self

    def _bm25_index(self):
        if self._bm25 is None:
            from retrievers import BM25Index
            self._bm25 = BM25Index.from_collection(self.col)
        return self._bm25

    def _reranker(self):
        if self.rerank_model not in _RERANKERS:
            from retrievers import Reranker
            print(f"Loading reranker {self.rerank_model} (first time downloads it)...", flush=True)
            _RERANKERS[self.rerank_model] = Reranker(self.rerank_model)
        return _RERANKERS[self.rerank_model]

    def _search(self, question, n, qvec, sources=None):
        from retrievers import bm25_search, hybrid_search, vector_search
        if self.method == "vector":
            return vector_search(self.col, question, n, qvec, sources)
        if self.method == "bm25":
            return bm25_search(self._bm25_index(), question, n, sources)
        return hybrid_search(self.col, self._bm25_index(), question, n, candidates=max(n, self.candidates),
                             rrf_k=self.rrf_k, query_vec=qvec, sources=sources)

    def _fill_distances(self, hits, qvec):
        missing = [h["chunk_id"] for h in hits if h.get("distance") is None]
        if missing:
            got = self.col.get(ids=missing, include=["embeddings"])
            emb = dict(zip(got["ids"], got["embeddings"]))
            for h in hits:
                if h.get("distance") is None and h["chunk_id"] in emb:
                    h["distance"] = _cosine_distance(qvec, list(emb[h["chunk_id"]]))
        return hits

    def _one(self, question, top_k, sources=None):
        t0 = time.perf_counter()
        qvec = embed([question])[0]  # also needed for the distance of BM25 hits
        self.last["embed_s"] = self.last.get("embed_s", 0) + time.perf_counter() - t0
        if self.rerank:
            t0 = time.perf_counter()
            candidates = self._search(question, max(self.candidates, top_k), qvec, sources)
            self.last["search_s"] = self.last.get("search_s", 0) + time.perf_counter() - t0
            t0 = time.perf_counter()
            hits = self._reranker().rerank(question, candidates, top_k)
            self.last["rerank_s"] = self.last.get("rerank_s", 0) + time.perf_counter() - t0
        else:
            t0 = time.perf_counter()
            hits = self._search(question, top_k, qvec, sources)
            self.last["search_s"] = self.last.get("search_s", 0) + time.perf_counter() - t0
        return self._fill_distances([dict(h) for h in hits], qvec)

    def __call__(self, question, top_k=None, sources=None):
        """sources: list of file names to search in (None = all files)."""
        top_k = top_k or config.TOP_K
        self.last = {}
        subs = [question]
        if self.decompose:
            t0 = time.perf_counter()
            subs = decompose_question(question, self.decompose_prompt)
            self.last["decompose_s"] = time.perf_counter() - t0
        if len(subs) <= 1:
            hits = self._one(question, top_k, sources)
        else:
            lists = [self._one(sub, top_k, sources) for sub in subs]
            hits, seen = [], set()
            for rank in range(top_k):  # take turns: best of each sub-question first
                for lst in lists:
                    if rank < len(lst) and lst[rank]["chunk_id"] not in seen and len(hits) < top_k:
                        seen.add(lst[rank]["chunk_id"])
                        hits.append({**lst[rank], "sub_question": subs[lists.index(lst)]})
        self.last["sub_questions"] = subs if len(subs) > 1 else []
        self.last = {k: (round(v, 3) if isinstance(v, float) else v) for k, v in self.last.items()}
        return hits


def place(hit):
    """Where a chunk comes from inside its file: "page 3", or "section \"2. Benefits > 2.1 Leave\"" for a .docx
    (Word files have no fixed page numbers)."""
    if hit.get("page") is not None:
        return f"page {hit['page']}"
    return f"section \"{hit['section']}\"" if hit.get("section") else "beginning of the document"


def build_context(hits):
    blocks = []
    for n, h in enumerate(hits, start=1):
        ocr_note = ", read by OCR so it may contain recognition errors" if h.get("ocr") else ""
        blocks.append(f"[{n}] (source: {h['source']}, {place(h)}{ocr_note})\n{h['text']}")
    return "\n\n".join(blocks)


VIETNAMESE = re.compile(r"[àáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđ]", re.I)
CJK = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af\uff00-\uffef]")
LANGUAGE_LINE = "Answer language:"  # a prompt that mentions this line gets the language guard (prompt v3+)
VI_SECTION = "=== VIETNAMESE ==="   # prompt v4+: the part after this line is the Vietnamese system prompt


# Vietnamese typed without accents ("bao nhieu ngay nghi phep?"): common words that are not English.
VI_NO_ACCENT = re.compile(r"\b(khong|bao nhieu|bao lau|la gi|nhu the nao|tai sao|o dau|duoc|nhung|nguoi|cong ty|"
                          r"tai lieu|thoi gian|trong vong|phai|cua|nhan vien|ngay)\b", re.I)


def answer_language(question):
    """Decided by code, not by the model: Vietnamese if the question has Vietnamese letters, or at least
    two common Vietnamese words typed without accents; else English."""
    if VIETNAMESE.search(question) or len(VI_NO_ACCENT.findall(question)) >= 2:
        return "Vietnamese"
    return "English"


WORD = re.compile(r"[^\W\d_]+")
EN_WORDS = set("the an is are was were be of to in and or for on at by with from that this it its not no you your can may must "
               "should do does based provided documents have has who which what when how if as".split())


def language_ok(question, answer):
    """False if the answer has Chinese/Japanese/Korean characters or is not in the question's language.

    Counts words instead of looking for a single Vietnamese letter, because names keep their letters in any language:
    "The CEO is Nguyễn Văn An" is English. Vietnamese words = words with Vietnamese letters that are not capitalised
    (so not names); English words = common small words. An answer without either ("62 host [1]") fits both."""
    if CJK.search(answer):
        return False
    words = WORD.findall(answer)
    vietnamese = sum(bool(VIETNAMESE.search(w)) and not w[0].isupper() for w in words)
    english = sum(w.lower() in EN_WORDS for w in words)
    if answer_language(question) == "Vietnamese":
        return vietnamese > english or (vietnamese == english == 0 and len(words) <= 6)
    return vietnamese == 0 or (vietnamese < 3 and vietnamese <= english)


def is_refusal(answer):
    """True if the whole answer is "I don't know" (the exact sentences the prompts ask for). An answer that covers a
    part of the question and says the rest is missing is not a refusal: its sources are still evidence."""
    text = re.sub(r"\[\d+\]", "", answer).replace("’", "'").strip().lower()
    return text.startswith(("i don't know", "i do not know", "tôi không biết")) and len(text) < 120


def system_prompt(prompt, lang):
    """v4+: one prompt file holds an English and a Vietnamese system prompt; pick the one for the answer language."""
    if VI_SECTION not in prompt:
        return prompt
    english, vietnamese = prompt.split(VI_SECTION, 1)
    return (vietnamese if lang == "Vietnamese" else english).strip()


def translate(text, lang):
    """Last resort: a separate, translation-only call to put the answer fully into the target language."""
    return chat([
        {"role": "system", "content": f"You are a translator. Translate the user's text into {lang}. "
                                      f"Keep citations like [1] and names like DPR or BLEU unchanged. "
                                      f"Use only Latin letters. Output only the translation."},
        {"role": "user", "content": text},
    ]).strip()


def guard_on(prompt, setting=None):
    """language_guard in config.yaml: "auto" = on for prompts built for it (v3, v4 mention the language line),
    "on" / "off" force it, so its effect can be measured on its own (week 3 ablation)."""
    setting = str(setting if setting is not None else config.RAW.get("language_guard", "auto")).lower()
    if setting in ("on", "true", "1", "yes"):
        return True
    if setting in ("off", "false", "0", "no"):
        return False
    return LANGUAGE_LINE in prompt


def build_messages(question, hits, prompt, guard):
    """The messages sent to the LLM. guard: also tell it which language to answer in."""
    user = f"Context:\n{build_context(hits)}\n\nQuestion: {question}"
    lang = answer_language(question)
    if guard:
        user += f"\n\n{LANGUAGE_LINE} {lang}"
    return [{"role": "system", "content": system_prompt(prompt, lang)}, {"role": "user", "content": user}]


def fix_language(question, answer, messages, prompt):
    """The language guard, for an answer that failed language_ok(). Returns the corrected answer.
    One retry: show the model its answer and ask for a rewrite in the right language only."""
    lang = answer_language(question)
    retry = chat(messages + [
        {"role": "assistant", "content": answer},
        {"role": "user", "content": f"Your answer is not fully in {lang} (it contains other languages or "
                                    f"Chinese characters). Rewrite the same answer entirely in {lang}, "
                                    f"keep the citations, add nothing else."},
    ]).strip()
    if language_ok(question, retry) or not CJK.search(retry):
        answer = retry
    if VI_SECTION in prompt and CJK.search(answer):
        answer = translate(answer, lang)  # v4+: never hand Chinese characters to the user
    return answer


def generate(question, hits, prompt, language_guard=None):
    guard = guard_on(prompt, language_guard)
    messages = build_messages(question, hits, prompt, guard)
    answer = chat(messages).strip()
    if guard and not language_ok(question, answer):
        answer = fix_language(question, answer, messages, prompt)
    return answer


def ask(collection, question, prompt, log, verbose=False, retriever=None):
    t0 = time.perf_counter()
    retriever = retriever or Retriever(collection)
    hits = retriever(question)
    if verbose and retriever.last.get("sub_questions"):
        print("sub-questions:", " | ".join(retriever.last["sub_questions"]))

    if verbose:
        print("\n--- retrieved chunks ---")
        for n, h in enumerate(hits, start=1):
            print(f"[{n}] {h['chunk_id']}  distance={h['distance']:.3f}  score={1 - h['distance']:.3f}\n"
                  f"    {h['text'][:300]}...")
        print("------------------------")

    answer = generate(question, hits, prompt)
    log.add(question, hits, answer, seconds=time.perf_counter() - t0, retrieval=retriever.last)

    print(f"\n{answer}\n\nSources:")
    for n, h in enumerate(hits, start=1):
        ocr_tag = "  [OCR]" if h.get("ocr") else ""
        print(f"  [{n}] {h['source']}, {place(h)}  ({h['chunk_id']}, score {1 - h['distance']:.3f}){ocr_tag}")


def main():
    args = sys.argv[1:]
    verbose = "-v" in args
    args = [a for a in args if a != "-v"]

    collection = open_index()
    prompt = load_prompt()
    log = RunLog("query", config.snapshot(), prompt, index_info(collection))

    retriever = Retriever(collection)
    print(f"Retrieval: {retriever.describe()} | top_k {config.TOP_K} | prompt {config.PROMPT_VERSION}")
    if args:
        ask(collection, " ".join(args), prompt, log, verbose, retriever)
    else:
        print("Ask a question about your PDFs (empty line to quit).")
        while True:
            try:
                q = input("\n> ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if not q:
                break
            ask(collection, q, prompt, log, verbose, retriever)

    if log.count:
        print(f"\nLog saved to {log.dir}/")


if __name__ == "__main__":
    main()
