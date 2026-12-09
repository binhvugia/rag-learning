"""Steps 4 & 5 — question -> top-k chunks -> grounded prompt -> LLM answer with sources.

Usage:
  python query.py "What is the refund policy?"     # one question
  python query.py                                  # interactive mode
  python query.py -v "..."                         # also print the retrieved chunks

Every session is logged to runs/<time>/ (config, prompt, question, retrieved chunks, answer).
"""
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
    elif (meta.get("chunk_size"), meta.get("overlap")) != (config.CHUNK_SIZE, config.CHUNK_OVERLAP):
        print(f"Warning: index uses chunk_size={meta.get('chunk_size')}, overlap={meta.get('overlap')} but "
              f"config.yaml says {config.CHUNK_SIZE}/{config.CHUNK_OVERLAP}. Run ingest.py + embed_store.py to apply.")
    return col


def index_info(col):
    meta = {k: v for k, v in (col.metadata or {}).items() if k != "docs"}
    return {"collection": col.name, "chunks": col.count(), **meta}


def retrieve(collection, question, top_k=None):
    """Return the top-k chunks as a list of dicts: chunk_id, text, source, page, chunk, ocr, distance."""
    res = collection.query(
        query_embeddings=embed([question]),
        n_results=top_k or config.TOP_K,
        include=["documents", "metadatas", "distances"],
    )
    return [{"chunk_id": cid, "text": doc, "distance": dist, **meta}
            for cid, doc, meta, dist in zip(res["ids"][0], res["documents"][0],
                                            res["metadatas"][0], res["distances"][0])]


def build_context(hits):
    blocks = []
    for n, h in enumerate(hits, start=1):
        ocr_note = ", read by OCR so it may contain recognition errors" if h.get("ocr") else ""
        blocks.append(f"[{n}] (source: {h['source']}, page {h['page']}{ocr_note})\n{h['text']}")
    return "\n\n".join(blocks)


VIETNAMESE = re.compile(r"[àáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđ]", re.I)
CJK = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af\uff00-\uffef]")
LANGUAGE_LINE = "Answer language:"  # a prompt that mentions this line gets the language guard (prompt v3+)
VI_SECTION = "=== VIETNAMESE ==="   # prompt v4+: the part after this line is the Vietnamese system prompt


def answer_language(question):
    """Decided by code, not by the model: Vietnamese if the question has Vietnamese letters, else English."""
    return "Vietnamese" if VIETNAMESE.search(question) else "English"


def language_ok(question, answer):
    """False if the answer has Chinese/Japanese/Korean characters or is not in the question's language."""
    if CJK.search(answer):
        return False
    is_vi = bool(VIETNAMESE.search(answer))
    return is_vi if answer_language(question) == "Vietnamese" else not is_vi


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


def generate(question, hits, prompt):
    user = f"Context:\n{build_context(hits)}\n\nQuestion: {question}"
    guard = LANGUAGE_LINE in prompt
    lang = answer_language(question)
    if guard:
        user += f"\n\n{LANGUAGE_LINE} {lang}"
    messages = [{"role": "system", "content": system_prompt(prompt, lang)}, {"role": "user", "content": user}]
    answer = chat(messages).strip()

    if guard and not language_ok(question, answer):
        # One retry: show the model its answer and ask for a rewrite in the right language only.
        messages += [
            {"role": "assistant", "content": answer},
            {"role": "user", "content": f"Your answer is not fully in {lang} (it contains other languages or "
                                        f"Chinese characters). Rewrite the same answer entirely in {lang}, "
                                        f"keep the citations, add nothing else."},
        ]
        retry = chat(messages).strip()
        if language_ok(question, retry) or not CJK.search(retry):
            answer = retry
        if VI_SECTION in prompt and CJK.search(answer):
            answer = translate(answer, lang)  # v4+: never hand Chinese characters to the user
    return answer


def ask(collection, question, prompt, log, verbose=False):
    t0 = time.perf_counter()
    hits = retrieve(collection, question)

    if verbose:
        print("\n--- retrieved chunks ---")
        for n, h in enumerate(hits, start=1):
            print(f"[{n}] {h['chunk_id']}  distance={h['distance']:.3f}  score={1 - h['distance']:.3f}\n"
                  f"    {h['text'][:300]}...")
        print("------------------------")

    answer = generate(question, hits, prompt)
    log.add(question, hits, answer, seconds=time.perf_counter() - t0)

    print(f"\n{answer}\n\nSources:")
    for n, h in enumerate(hits, start=1):
        ocr_tag = "  [OCR]" if h.get("ocr") else ""
        print(f"  [{n}] {h['source']}, page {h['page']}  ({h['chunk_id']}, score {1 - h['distance']:.3f}){ocr_tag}")


def main():
    args = sys.argv[1:]
    verbose = "-v" in args
    args = [a for a in args if a != "-v"]

    collection = open_index()
    prompt = load_prompt()
    log = RunLog("query", config.snapshot(), prompt, index_info(collection))

    if args:
        ask(collection, " ".join(args), prompt, log, verbose)
    else:
        print("Ask a question about your PDFs (empty line to quit).")
        while True:
            try:
                q = input("\n> ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if not q:
                break
            ask(collection, q, prompt, log, verbose)

    if log.count:
        print(f"\nLog saved to {log.dir}/")


if __name__ == "__main__":
    main()
