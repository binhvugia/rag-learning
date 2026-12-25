"""Run the test questions and check every answer automatically.

Usage:
  python evaluate.py                                   # settings from config.yaml
  python evaluate.py --chunk-size 300 --overlap 30     # try smaller chunks
  python evaluate.py --top-k 2                         # try fewer retrieved chunks
  python evaluate.py --prompt-version v2               # try another prompt (prompts/prompt_v2.txt)
  python evaluate.py --questions questions.json        # the old 10-question set
  python evaluate.py --ids 13 14 18                    # only some questions (quick re-check)

Questions: eval/questions.jsonl (golden set, one JSON per line) by default; .json lists also work.

For each question it records which chunks were retrieved, the model's answer, and decides:
  Retrieval OK? -> were the expected file/page(s) among the top-k chunks?
  Answer OK?    -> does the answer contain the expected key facts?
                   (for "not_in_docs" questions: did it say it doesn't know?)
  Error type    -> Retrieval (wrong chunks found) or Generation (right chunks, wrong answer)

Outputs:
  results/results_cs<size>_ov<overlap>_k<k>.csv   summary table (opens in Excel)
  runs/<time>/                            full log: config, prompt, every retrieved chunk with
                                          chunk_id + score, answers, grading, summary.json
Each chunk-size setting gets its own index in eval_db/, so your main chroma_db/ is untouched
and re-running with only a different --top-k doesn't re-embed anything.
"""
import argparse
import csv
import json
import re
import shutil
import time
from pathlib import Path

import chromadb

import config
from ingest import build_records, chunk_metadata, docs_fingerprint
from llm import embed
from query import Retriever, generate, language_ok, load_prompt
from run_log import RunLog

EVAL_DB = "eval_db"
INDEX_FORMAT = "chunk_id-v2"  # bump when the id format or stored fields change -> old eval indexes are rebuilt

DONT_KNOW = ["don't know", "do not know", "not mentioned", "not provided", "no information",
             "does not contain", "doesn't contain", "not in the context", "not specified",
             "không biết", "không đề cập", "không có thông tin"]


DEFAULT_QUESTIONS = "eval/questions.jsonl"


def load_questions(path):
    """Read a .jsonl (one question per line) or .json (a list) file; accept 'sources' or 'expected_sources'."""
    text = Path(path).read_text(encoding="utf-8")
    if path.endswith(".jsonl"):
        questions = [json.loads(line) for line in text.splitlines() if line.strip()]
    else:
        questions = json.loads(text)
    for q in questions:
        q["expected_sources"] = q.get("sources", q.get("expected_sources", []))
        q.setdefault("must_contain", [])
    return questions


def get_collection(size, overlap, chunker="fixed"):
    """Eval index for one chunk setting. "fixed" keeps the old name (cs500-ov50-bge-m3), so the
    indexes built before chunk_recursive existed are reused; other chunkers add their name."""
    client = chromadb.PersistentClient(path=EVAL_DB)
    model = re.sub(r"[^a-zA-Z0-9]", "-", config.EMBED_MODEL)
    name = f"cs{size}-ov{overlap}-{model}" + ("" if chunker == "fixed" else f"-{chunker}")
    fingerprint = docs_fingerprint()

    try:
        col = client.get_collection(name)
        meta = col.metadata or {}
        if col.count() > 0 and meta.get("docs") == fingerprint and meta.get("format") == INDEX_FORMAT:
            print(f"Using cached index '{name}' ({col.count()} chunks)")
            return col
        print(f"Index '{name}' is out of date (files in {config.DOCS_DIR}/ or chunk_id format changed) -> rebuilding")
        client.delete_collection(name)
    except Exception:
        pass  # not built yet

    col = client.create_collection(name, metadata={
        "hnsw:space": "cosine", "docs": fingerprint, "format": INDEX_FORMAT,
        "embedding_model": config.EMBED_MODEL, "chunk_size": size, "overlap": overlap, "chunker": chunker,
    })
    records = build_records(size, overlap, chunker=chunker)  # same reader as ingest.py (scanned PDFs / images are OCR'd, cached)
    print(f"Building index '{name}': {len(records)} chunks...")
    for start in range(0, len(records), 32):
        batch = records[start:start + 32]
        col.add(ids=[r["chunk_id"] for r in batch], documents=[r["text"] for r in batch],
                embeddings=embed([r["text"] for r in batch]),
                metadatas=[chunk_metadata(r) for r in batch])
    return col


def add_pipeline_args(ap):
    """Week 3: the retrieval / generation switches, shared by evaluate.py, eval_retrieval.py and run_eval.py."""
    ap.add_argument("--retrieval", choices=["vector", "bm25", "hybrid"], help=f"default from config.yaml: {config.RAW.get('retrieval', 'vector')}")
    ap.add_argument("--rerank", choices=["on", "off"], help=f"default from config.yaml: {config.RAW.get('rerank', False)}")
    ap.add_argument("--rerank-candidates", type=int)
    ap.add_argument("--decompose", choices=["on", "off"], help=f"default from config.yaml: {config.RAW.get('decompose', False)}")
    ap.add_argument("--decompose-prompt", help="prompts/<name>.txt used by --decompose, e.g. decompose_v2")


def pipeline_overrides(args):
    onoff = lambda v: None if v is None else v == "on"
    return {"retrieval": args.retrieval, "rerank": onoff(args.rerank), "rerank_candidates": args.rerank_candidates,
            "decompose": onoff(args.decompose), "decompose_prompt": args.decompose_prompt}


def pipeline_tag(settings):
    """Suffix for result file names when the retrieval pipeline is not the plain vector search."""
    tag = ""
    if settings.get("retrieval", "vector") != "vector":
        tag += f"_{settings['retrieval']}"
    if settings.get("rerank"):
        tag += "_rerank"
    if settings.get("decompose"):
        prompt = settings.get("decompose_prompt") or "decompose_v1"
        tag += "_decompose" if prompt == "decompose_v1" else f"_{prompt}"  # v1 keeps the old file names
    return tag


def source_matches(e, hit):
    """Does a retrieved chunk satisfy one expected source? A source may list "alt" places that hold
    the same answer, e.g. {"file": "lewis2020_rag.pdf", "page": 3, "alt": [{"file": ..., "page": 2}]}.
    A .docx source names a section instead of a page: {"file": "x.docx", "section": "2. Benefits"} matches the
    chunks of that section and of the sections below it ("2. Benefits > 2.1 Leave")."""
    for place in [e] + e.get("alt", []):
        if hit["source"] != place["file"]:
            continue
        if place.get("section"):
            section = hit.get("section") or ""
            if section == place["section"] or section.startswith(place["section"] + " > "):
                return True
        elif not place.get("page") or hit.get("page") == place["page"]:
            return True
    return False


def source_label(e):
    """'handbook.pdf p.2' or 'policy.docx § 2. Benefits', for the result tables."""
    return f"{e['file']} § {e['section']}" if e.get("section") else f"{e['file']} p.{e.get('page') or '?'}"


def retrieval_ok(expected, hits):
    if not expected:
        return None  # nothing to retrieve for "not in docs" questions
    # every expected source must be found (multi questions need all of them)
    return all(any(source_matches(e, h) for h in hits) for e in expected)


def answer_ok(q, answer):
    text = answer.lower()
    if q["type"] == "not_in_docs":
        return any(p in text for p in DONT_KNOW)
    return all(any(alt.lower() in text for alt in group) for group in q["must_contain"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--chunk-size", type=int, default=None, help=f"default from config.yaml: {config.CHUNK_SIZE}")
    ap.add_argument("--overlap", type=int, default=None, help=f"default from config.yaml: {config.CHUNK_OVERLAP}")
    ap.add_argument("--top-k", type=int, default=None, help=f"default from config.yaml: {config.TOP_K}")
    ap.add_argument("--chunker", choices=["fixed", "recursive"], default=None,
                    help=f"default from config.yaml: {config.CHUNKER}")
    ap.add_argument("--prompt-version", default=None, help=f"default from config.yaml: {config.PROMPT_VERSION}")
    ap.add_argument("--language-guard", choices=["auto", "on", "off"],
                    help=f"default from config.yaml: {config.RAW.get('language_guard', 'auto')}")
    add_pipeline_args(ap)
    ap.add_argument("--ids", type=int, nargs="+", help="only run these question ids, e.g. --ids 13 14 18")
    ap.add_argument("--questions", default=DEFAULT_QUESTIONS, help=f"question file (default {DEFAULT_QUESTIONS})")
    args = ap.parse_args()

    settings = config.snapshot(chunk_size=args.chunk_size, overlap=args.overlap,
                               top_k=args.top_k, prompt_version=args.prompt_version, chunker=args.chunker,
                               language_guard=args.language_guard, **pipeline_overrides(args))
    settings.setdefault("chunker", config.CHUNKER)
    settings.setdefault("language_guard", "auto")
    size, overlap, top_k = settings["chunk_size"], settings["overlap"], settings["top_k"]
    chunker = settings["chunker"]
    if overlap >= size:
        raise SystemExit("--overlap must be smaller than --chunk-size")
    prompt = load_prompt(str(settings["prompt_version"]))

    questions = load_questions(args.questions)
    if args.ids:
        questions = [q for q in questions if q["id"] in args.ids]
        if not questions:
            raise SystemExit(f"No question with id {args.ids} in {args.questions}")
    print(f"Questions: {args.questions} ({len(questions)})")
    col = get_collection(size, overlap, chunker)
    index_info = {k: v for k, v in (col.metadata or {}).items() if k != "docs"}
    log = RunLog("evaluate", settings, prompt, {"collection": col.name, "chunks": col.count(), **index_info})
    retriever = Retriever(col, settings)
    from query import guard_on
    print(f"Retrieval: {retriever.describe()} | top_k {top_k} | prompt {settings['prompt_version']} | "
          f"language guard {'on' if guard_on(prompt, settings['language_guard']) else 'off'}")

    rows = []
    for q in questions:
        print(f"\n[{q['id']}] {q['question']}")
        t0 = time.perf_counter()
        hits = retriever(q["question"], top_k)
        t_retrieval = time.perf_counter() - t0
        answer = generate(q["question"], hits, prompt, settings["language_guard"])
        r_ok, a_ok = retrieval_ok(q["expected_sources"], hits), answer_ok(q, answer)
        l_ok = language_ok(q["question"], answer)

        if a_ok:
            error = "OK"
        elif r_ok is False:
            error = "Retrieval"
        else:
            error = "Generation"  # right chunks (or nothing to find) but bad answer

        log.add(q["question"], hits, answer, seconds=time.perf_counter() - t0,
                id=q["id"], type=q["type"], expected_answer=q["expected_answer"],
                expected_sources=q["expected_sources"], retrieval_ok=r_ok, answer_ok=a_ok,
                language_ok=l_ok, error=error, retrieval=retriever.last,
                retrieval_seconds=round(t_retrieval, 3))
        if retriever.last.get("sub_questions"):
            print(f"    sub-questions: {' | '.join(retriever.last['sub_questions'])}")

        print(f"    retrieval: {'-' if r_ok is None else ('OK' if r_ok else 'MISS')} | "
              f"answer: {'OK' if a_ok else 'WRONG'} | {error} | language: {'OK' if l_ok else 'WRONG'}")
        print(f"    {answer[:200]}")
        rows.append({
            "ID": q["id"], "Type": q["type"], "Question": q["question"],
            "Expected answer": q["expected_answer"],
            "Expected source": "; ".join(source_label(e) for e in q["expected_sources"]) or "-",
            "Retrieved (top-k)": "; ".join(f"{h['chunk_id']} ({1 - h['distance']:.2f})" for h in hits),
            "Retrieval OK": "-" if r_ok is None else ("Yes" if r_ok else "No"),
            "Answer": answer,
            "Answer OK (auto)": "Yes" if a_ok else "No",
            "Language OK (auto)": "Yes" if l_ok else "No",
            "Error type (auto)": error,
            "Seconds": round(time.perf_counter() - t0, 2), "Retrieval seconds": round(t_retrieval, 3),
            "Sub-questions": " | ".join(retriever.last.get("sub_questions", [])),
        })

    out = f"results_cs{size}_ov{overlap}_k{top_k}" + ("" if chunker == "fixed" else f"_{chunker}") + pipeline_tag(settings)
    if args.language_guard:
        out += f"_lg{args.language_guard}"
    if args.prompt_version:
        out += f"_{args.prompt_version}"
    if args.questions not in (DEFAULT_QUESTIONS, "eval/dev.jsonl"):  # these two never had their name in the file name
        out += "_" + Path(args.questions).stem
    if args.ids:
        out += "_ids" + "-".join(str(i) for i in args.ids)  # don't overwrite the full-set results
    out = Path(config.RESULTS_DIR) / (out + ".csv")
    out.parent.mkdir(exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8-sig") as f:  # utf-8-sig: Excel shows Vietnamese correctly
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    shutil.copy(out, log.dir / out.name)

    retr = [r for r in rows if r["Retrieval OK"] != "-"]
    summary = {
        "questions_file": args.questions, "questions": len(rows),
        "chunk_size": size, "overlap": overlap, "chunker": chunker, "top_k": top_k,
        "prompt_version": settings["prompt_version"], "language_guard": settings["language_guard"],
        "retrieval": settings.get("retrieval", "vector"), "rerank": bool(settings.get("rerank")),
        "decompose": bool(settings.get("decompose")),
        "avg_seconds": round(sum(r["Seconds"] for r in rows) / len(rows), 2),
        "avg_retrieval_seconds": round(sum(r["Retrieval seconds"] for r in rows) / len(rows), 3),
        "retrieval_ok": f"{sum(r['Retrieval OK'] == 'Yes' for r in retr)}/{len(retr)}",
        "answer_ok": f"{sum(r['Answer OK (auto)'] == 'Yes' for r in rows)}/{len(rows)}",
        "retrieval_errors": sum(r["Error type (auto)"] == "Retrieval" for r in rows),
        "generation_errors": sum(r["Error type (auto)"] == "Generation" for r in rows),
        "language_ok": f"{sum(r['Language OK (auto)'] == 'Yes' for r in rows)}/{len(rows)}",
        "wrong_language_ids": [r["ID"] for r in rows if r["Language OK (auto)"] != "Yes"],
        "wrong_ids": [r["ID"] for r in rows if r["Answer OK (auto)"] != "Yes"],
    }
    summary["by_type"] = {
        t: f"{sum(r['Answer OK (auto)'] == 'Yes' for r in rows if r['Type'] == t)}/{sum(r['Type'] == t for r in rows)}"
        for t in dict.fromkeys(r["Type"] for r in rows)}
    log.write_json("summary.json", summary)

    print("\n================ SUMMARY ================")
    print(f"Settings      : chunker={chunker}, chunk_size={size}, overlap={overlap}, top_k={top_k}, "
          f"prompt={settings['prompt_version']}, llm={settings['llm_model']}, temperature={settings['temperature']}")
    print(f"Questions     : {args.questions} ({len(rows)})")
    print(f"Retrieval OK  : {summary['retrieval_ok']}")
    print(f"Answers OK    : {summary['answer_ok']}")
    print(f"Retrieval err : {summary['retrieval_errors']}")
    print(f"Generation err: {summary['generation_errors']}")
    print(f"Language OK   : {summary['language_ok']}  (wrong: {summary['wrong_language_ids'] or 'none'})")
    print(f"Answers by type: " + ", ".join(f"{t} {v}" for t, v in summary["by_type"].items()))
    print(f"Time / question: {summary['avg_seconds']} s (retrieval {summary['avg_retrieval_seconds']} s)")
    print(f"Saved details : {out}  and  {log.dir}/")
    print("Note: the auto-check only looks for key words, so read each answer and correct the sheet if needed.")


if __name__ == "__main__":
    main()
