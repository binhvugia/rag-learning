"""Steps 4 & 5 — question -> top-k chunks -> grounded prompt -> LLM answer with sources.

Usage:
  python query.py "What is the refund policy?"     # one question
  python query.py                                  # interactive mode
  python query.py -v "..."                         # also print the retrieved chunks
"""
import sys

import chromadb

import config
from llm import chat, embed

SYSTEM_PROMPT = """You are a question-answering assistant. Answer using ONLY the numbered context passages you are given.

Rules:
1. Use only facts stated in the context. Do not use outside knowledge and do not guess.
2. If the context does not contain the answer, say you don't know based on the provided documents. Write it in the same language as the question, e.g. "I don't know based on the provided documents." / "Tôi không biết, tài liệu không đề cập."
3. Cite the passage numbers you used after each statement, like [1] or [2][3].
4. Answer in the same language as the question, and keep it concise."""


def build_context(docs, metas):
    blocks = []
    for n, (doc, meta) in enumerate(zip(docs, metas), start=1):
        ocr_note = ", read by OCR so it may contain recognition errors" if meta.get("ocr") else ""
        blocks.append(f"[{n}] (source: {meta['source']}, page {meta['page']}{ocr_note})\n{doc}")
    return "\n\n".join(blocks)


def ask(collection, question, verbose=False):
    q_vec = embed([question])[0]
    res = collection.query(
        query_embeddings=[q_vec],
        n_results=config.TOP_K,
        include=["documents", "metadatas", "distances"],
    )
    docs, metas, dists = res["documents"][0], res["metadatas"][0], res["distances"][0]

    if verbose:
        print("\n--- retrieved chunks ---")
        for n, (doc, meta, d) in enumerate(zip(docs, metas, dists), start=1):
            print(f"[{n}] {meta['source']} p.{meta['page']}  distance={d:.3f}\n    {doc[:300]}...")
        print("------------------------")

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"Context:\n{build_context(docs, metas)}\n\nQuestion: {question}"},
    ]
    answer = chat(messages)

    print(f"\n{answer}\n\nSources:")
    for n, (meta, d) in enumerate(zip(metas, dists), start=1):
        ocr_tag = "  [OCR]" if meta.get("ocr") else ""
        print(f"  [{n}] {meta['source']}, page {meta['page']}  (distance {d:.3f}){ocr_tag}")


def main():
    args = sys.argv[1:]
    verbose = "-v" in args
    args = [a for a in args if a != "-v"]

    client = chromadb.PersistentClient(path=config.CHROMA_DIR)
    try:
        collection = client.get_collection(config.COLLECTION)
    except Exception:
        sys.exit("No index found. Run ingest.py, then embed_store.py.")

    if args:
        ask(collection, " ".join(args), verbose)
        return

    print("Ask a question about your PDFs (empty line to quit).")
    while True:
        try:
            q = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not q:
            break
        ask(collection, q, verbose)


if __name__ == "__main__":
    main()
