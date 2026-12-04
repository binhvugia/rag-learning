"""Run the 10 test questions and check every answer automatically.

Usage:
  python evaluate.py                                   # current settings (500 / 50 / top-k 4)
  python evaluate.py --chunk-size 300 --overlap 30     # try smaller chunks
  python evaluate.py --top-k 2                         # try fewer retrieved chunks

For each question it records which chunks were retrieved, the model's answer, and decides:
  Retrieval OK? -> were the expected file/page(s) among the top-k chunks?
  Answer OK?    -> does the answer contain the expected key facts?
                   (for "not_in_docs" questions: did it say it doesn't know?)
  Error type    -> Retrieval (wrong chunks found) or Generation (right chunks, wrong answer)

Results go to results_cs<size>_ov<overlap>_k<k>.csv (opens in Excel / copy into the sheet).
Each chunk-size setting gets its own index in eval_db/, so your main chroma_db/ is untouched
and re-running with only a different --top-k doesn't re-embed anything.
"""
import argparse
import csv
import hashlib
import json
import re
from pathlib import Path

import chromadb

import config
from ingest import chunk_text, load_pages
from llm import chat, embed
from query import SYSTEM_PROMPT, build_context

DONT_KNOW = ["don't know", "do not know", "not mentioned", "not provided", "no information",
             "does not contain", "doesn't contain", "not in the context", "not specified",
             "không biết", "không đề cập", "không có thông tin"]


def docs_fingerprint(docs_dir=config.DOCS_DIR):
    """Hash of every PDF / image in docs/ (name + content) and the OCR settings.
    If any file is added, removed or changed, the fingerprint changes and the index is rebuilt."""
    h = hashlib.sha256()
    for f in sorted(Path(docs_dir).iterdir()):
        if f.suffix.lower() == ".pdf" or f.suffix.lower() in config.IMAGE_EXTS:
            h.update(f.name.encode("utf-8"))
            h.update(hashlib.sha256(f.read_bytes()).digest())
    h.update(f"{config.OCR_ENABLED}|{config.OCR_ENGINE}|{config.OCR_MIN_CHARS}".encode("utf-8"))
    return h.hexdigest()


def get_collection(size, overlap):
    client = chromadb.PersistentClient(path="eval_db")
    model = re.sub(r"[^a-zA-Z0-9]", "-", config.EMBED_MODEL)
    name = f"cs{size}-ov{overlap}-{model}"
    fingerprint = docs_fingerprint()
    col = client.get_or_create_collection(name, metadata={"hnsw:space": "cosine", "docs": fingerprint})
    if col.count() > 0:
        if (col.metadata or {}).get("docs") == fingerprint:
            print(f"Using cached index '{name}' ({col.count()} chunks)")
            return col
        print(f"Files in {config.DOCS_DIR}/ changed since index '{name}' was built -> rebuilding")
        client.delete_collection(name)
        col = client.create_collection(name, metadata={"hnsw:space": "cosine", "docs": fingerprint})

    records = []
    for pg in load_pages():  # same reader as ingest.py, so scanned PDFs / images are OCR'd too (cached)
        for i, chunk in enumerate(chunk_text(pg["text"], size, overlap)):
            records.append({"id": f"{Path(pg['source']).stem}-p{pg['page']}-c{i}", "text": chunk,
                            "source": pg["source"], "page": pg["page"], "chunk": i, "ocr": pg["ocr"]})
    print(f"Building index '{name}': {len(records)} chunks...")
    for start in range(0, len(records), 32):
        batch = records[start:start + 32]
        col.add(ids=[r["id"] for r in batch], documents=[r["text"] for r in batch],
                embeddings=embed([r["text"] for r in batch]),
                metadatas=[{"source": r["source"], "page": r["page"], "chunk": r["chunk"], "ocr": r["ocr"]}
                           for r in batch])
    return col


def retrieval_ok(expected, metas):
    if not expected:
        return None  # nothing to retrieve for "not in docs" questions
    found = {(m["source"], m["page"]) for m in metas}
    files = {m["source"] for m in metas}
    for e in expected:
        hit = (e["file"], e["page"]) in found if e["page"] else e["file"] in files
        if not hit:
            return False
    return True


def answer_ok(q, answer):
    text = answer.lower()
    if q["type"] == "not_in_docs":
        return any(p in text for p in DONT_KNOW)
    return all(any(alt.lower() in text for alt in group) for group in q["must_contain"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--chunk-size", type=int, default=config.CHUNK_SIZE)
    ap.add_argument("--overlap", type=int, default=config.CHUNK_OVERLAP)
    ap.add_argument("--top-k", type=int, default=config.TOP_K)
    args = ap.parse_args()

    questions = json.loads(Path("questions.json").read_text(encoding="utf-8"))
    col = get_collection(args.chunk_size, args.overlap)

    rows = []
    for q in questions:
        print(f"\n[{q['id']}] {q['question']}")
        res = col.query(query_embeddings=embed([q["question"]]), n_results=args.top_k,
                        include=["documents", "metadatas", "distances"])
        docs, metas, dists = res["documents"][0], res["metadatas"][0], res["distances"][0]
        answer = chat([
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"Context:\n{build_context(docs, metas)}\n\nQuestion: {q['question']}"},
        ])
        r_ok, a_ok = retrieval_ok(q["expected_sources"], metas), answer_ok(q, answer)

        if a_ok:
            error = "OK"
        elif r_ok is False:
            error = "Retrieval"
        else:
            error = "Generation"  # right chunks (or nothing to find) but bad answer

        print(f"    retrieval: {'-' if r_ok is None else ('OK' if r_ok else 'MISS')} | "
              f"answer: {'OK' if a_ok else 'WRONG'} | {error}")
        print(f"    {answer.strip()[:200]}")
        rows.append({
            "ID": q["id"], "Type": q["type"], "Question": q["question"],
            "Expected answer": q["expected_answer"],
            "Expected source": "; ".join(f"{e['file']} p.{e['page'] or '?'}" for e in q["expected_sources"]) or "-",
            "Retrieved (top-k)": "; ".join(f"{m['source']} p.{m['page']} ({d:.2f})" for m, d in zip(metas, dists)),
            "Retrieval OK": "-" if r_ok is None else ("Yes" if r_ok else "No"),
            "Answer": answer.strip(),
            "Answer OK (auto)": "Yes" if a_ok else "No",
            "Error type (auto)": error,
        })

    out = f"results_cs{args.chunk_size}_ov{args.overlap}_k{args.top_k}.csv"
    with open(out, "w", newline="", encoding="utf-8-sig") as f:  # utf-8-sig: Excel shows Vietnamese correctly
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    retr = [r for r in rows if r["Retrieval OK"] != "-"]
    print("\n================ SUMMARY ================")
    print(f"Settings      : chunk_size={args.chunk_size}, overlap={args.overlap}, top_k={args.top_k}")
    print(f"Retrieval OK  : {sum(r['Retrieval OK'] == 'Yes' for r in retr)}/{len(retr)}")
    print(f"Answers OK    : {sum(r['Answer OK (auto)'] == 'Yes' for r in rows)}/{len(rows)}")
    print(f"Retrieval err : {sum(r['Error type (auto)'] == 'Retrieval' for r in rows)}")
    print(f"Generation err: {sum(r['Error type (auto)'] == 'Generation' for r in rows)}")
    print(f"Saved details : {out}")
    print("Note: the auto-check only looks for key words, so read each answer and correct the sheet if needed.")


if __name__ == "__main__":
    main()
