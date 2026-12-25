"""Measure retrieval only (no LLM): for every question in eval/questions.jsonl, retrieve the top-k
chunks and compare them with the expected sources.

Usage:
  python eval_retrieval.py                       # settings from config.yaml (chunk 500/50, top_k 4)
  python eval_retrieval.py --top-k 8             # other k
  python eval_retrieval.py --chunk-size 1000 --overlap 100
  python eval_retrieval.py --chunker recursive --questions eval/dev.jsonl   # chunks cut at sentence ends
  python eval_retrieval.py --from-run runs/2026-12-09_15-38-07   # re-score chunks saved in an old log,
                                                                  # no Ollama needed

A retrieved chunk is RELEVANT if its file + page (for .docx: file + section) match one of the question's expected sources
(or one of that source's "alt" places). Questions of type not_in_docs are skipped in the scores.

Metrics (averaged over the questions that have sources):
  hit@1        the first chunk is relevant (1) or not (0)
  hit@k        at least one of the k chunks is relevant
  recall@k     share of the expected sources that were found (matters for multi questions)
  MRR          1 / rank of the first relevant chunk (0 if none)
  precision@k  share of the k chunks that are relevant

Also prints the missed questions with their chunks, and the top-1 distance of every question,
answerable vs not_in_docs, to see if a distance threshold could detect "not in the documents".
Everything is logged to runs/<time>/ (kind "eval_retrieval") + results/results_retrieval_*.csv.
"""
import argparse
import csv
import json
import shutil
import time
from pathlib import Path

import config
from evaluate import (DEFAULT_QUESTIONS, add_pipeline_args, load_questions, pipeline_overrides, pipeline_tag,
                      source_label, source_matches)
from run_log import RunLog


def score(q, hits):
    """Metrics for one question; hits are in rank order."""
    expected = q["expected_sources"]
    rel = [any(source_matches(e, h) for e in expected) for h in hits]
    first = next((i + 1 for i, r in enumerate(rel) if r), None)
    found = sum(any(source_matches(e, h) for h in hits) for e in expected)
    return {
        "relevant": rel,
        "first_rank": first,
        "hit@1": 1.0 if rel and rel[0] else 0.0,
        "hit@k": 1.0 if first else 0.0,
        "recall@k": found / len(expected),
        "rr": 1 / first if first else 0.0,
        "precision@k": sum(rel) / len(hits) if hits else 0.0,
    }


def hits_from_run(run_dir):
    """question text -> retrieved chunks, read from a log.jsonl written by evaluate.py or query.py."""
    out = {}
    for line in (Path(run_dir) / "log.jsonl").read_text(encoding="utf-8").splitlines():
        rec = json.loads(line)
        out[rec["question"]] = [{**h, "distance": h["distance"]} for h in rec["retrieved"]]
    return out


def stats(values):
    return f"min {min(values):.3f} | mean {sum(values) / len(values):.3f} | max {max(values):.3f}" if values else "-"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--chunk-size", type=int, default=None, help=f"default from config.yaml: {config.CHUNK_SIZE}")
    ap.add_argument("--overlap", type=int, default=None, help=f"default from config.yaml: {config.CHUNK_OVERLAP}")
    ap.add_argument("--top-k", type=int, default=None, help=f"default from config.yaml: {config.TOP_K}")
    ap.add_argument("--chunker", choices=["fixed", "recursive"], default=None,
                    help=f"default from config.yaml: {config.CHUNKER}")
    ap.add_argument("--questions", default=DEFAULT_QUESTIONS)
    add_pipeline_args(ap)
    ap.add_argument("--from-run", help="re-score the chunks saved in runs/<time>/log.jsonl instead of retrieving")
    args = ap.parse_args()

    settings = config.snapshot(chunk_size=args.chunk_size, overlap=args.overlap, top_k=args.top_k,
                               chunker=args.chunker, **pipeline_overrides(args))
    settings.setdefault("chunker", config.CHUNKER)
    size, overlap, top_k, chunker = settings["chunk_size"], settings["overlap"], settings["top_k"], settings["chunker"]
    questions = load_questions(args.questions)

    if args.from_run:
        saved = hits_from_run(args.from_run)
        missing = [q["id"] for q in questions if q["question"] not in saved]
        questions = [q for q in questions if q["question"] in saved]
        if missing:
            print(f"Not in {args.from_run} (skipped): {missing}")
        top_k = len(next(iter(saved.values())))
        settings["top_k"] = top_k
        import yaml  # the pipeline of the saved run, so the result file is named after it
        run_cfg = yaml.safe_load((Path(args.from_run) / "config.yaml").read_text(encoding="utf-8")) or {}
        for key in ("chunk_size", "overlap", "chunker", "retrieval", "rerank", "decompose"):
            if key in run_cfg:
                settings[key] = run_cfg[key]
        size, overlap, chunker = settings["chunk_size"], settings["overlap"], settings.get("chunker", "fixed")
        saved_seconds = {}
        for line in (Path(args.from_run) / "log.jsonl").read_text(encoding="utf-8").splitlines():
            rec = json.loads(line) if line.strip() else {}
            if rec.get("retrieval_seconds") is not None:
                saved_seconds[rec["question"]] = rec["retrieval_seconds"]
        index_info = {"from_run": args.from_run}
        get_hits = lambda q: saved[q["question"]]
    else:
        from evaluate import get_collection
        from query import Retriever
        col = get_collection(size, overlap, chunker)
        retriever = Retriever(col, settings)
        print(f"Retrieval: {retriever.describe()}")
        lengths = [len(d) for d in col.get(include=["documents"])["documents"]]
        index_info = {"collection": col.name, "chunks": col.count(),
                      "avg_chunk_chars": round(sum(lengths) / len(lengths)) if lengths else 0}
        get_hits = lambda q: retriever(q["question"], top_k)

    log = RunLog("eval_retrieval", settings, "(retrieval only, no prompt)", index_info)
    print(f"Questions: {args.questions} ({len(questions)}) | {chunker} chunk {size}/{overlap} | top_k {top_k}\n")

    rows, scored, top1 = [], [], {"answerable": [], "not_in_docs": []}
    seconds = []
    for q in questions:
        t0 = time.perf_counter()
        hits = get_hits(q)
        seconds.append(saved_seconds.get(q["question"]) if args.from_run else time.perf_counter() - t0)
        d1 = hits[0]["distance"] if hits else None
        group = "not_in_docs" if q["type"] == "not_in_docs" else "answerable"
        if d1 is not None:
            top1[group].append(d1)

        if group == "not_in_docs":
            s = None
            print(f"[{q['id']:>2}] not_in_docs  top-1 distance {d1:.3f}  (not scored)")
        else:
            s = score(q, hits)
            scored.append((q, hits, s))
            marks = "".join("✓" if r else "·" for r in s["relevant"])
            print(f"[{q['id']:>2}] {q['type']:<6} {marks}  hit@1 {s['hit@1']:.0f}  hit@{top_k} {s['hit@k']:.0f}  "
                  f"recall {s['recall@k']:.2f}  RR {s['rr']:.2f}  P@{top_k} {s['precision@k']:.2f}  "
                  f"top-1 distance {d1:.3f}")

        log.add(q["question"], hits, "", seconds=time.perf_counter() - t0, id=q["id"], type=q["type"],
                expected_sources=q["expected_sources"], top1_distance=d1,
                **(s or {}))
        rows.append({
            "ID": q["id"], "Type": q["type"], "Question": q["question"],
            "Expected source": "; ".join(source_label(e) + "".join(
                f" (or {source_label(a)})" for a in e.get("alt", [])) for e in q["expected_sources"]) or "-",
            "Retrieved (rank: chunk_id, distance)": "; ".join(
                f"{i}: {h['chunk_id']} ({h['distance']:.3f})" for i, h in enumerate(hits, 1)),
            "Relevant": "".join("1" if r else "0" for r in s["relevant"]) if s else "-",
            "hit@1": s["hit@1"] if s else "-", f"hit@{top_k}": s["hit@k"] if s else "-",
            f"recall@{top_k}": round(s["recall@k"], 3) if s else "-",
            "RR": round(s["rr"], 3) if s else "-", f"precision@{top_k}": round(s["precision@k"], 3) if s else "-",
            "Top-1 distance": round(d1, 4) if d1 is not None else "-",
        })

    n = len(scored)
    mean = lambda key: sum(s[key] for _, _, s in scored) / n if n else 0.0
    by_type = {}
    for t in dict.fromkeys(q["type"] for q, _, _ in scored):
        grp = [s for q, _, s in scored if q["type"] == t]
        by_type[t] = {"n": len(grp), "hit@k": round(sum(s["hit@k"] for s in grp) / len(grp), 3),
                      "recall@k": round(sum(s["recall@k"] for s in grp) / len(grp), 3),
                      "mrr": round(sum(s["rr"] for s in grp) / len(grp), 3)}
    secs = [x for x in seconds if x is not None]
    summary = {
        "questions_file": args.questions, "scored_questions": n,
        "skipped_not_in_docs": [q["id"] for q in questions if q["type"] == "not_in_docs"],
        "chunk_size": size, "overlap": overlap, "chunker": chunker, "top_k": top_k,
        "retrieval": settings.get("retrieval", "vector"), "rerank": bool(settings.get("rerank")),
        "decompose": bool(settings.get("decompose")),
        "ms_per_question": round(1000 * sum(secs) / len(secs)) if secs else None,
        "by_type": by_type,
        "chunks": index_info.get("chunks"), "avg_chunk_chars": index_info.get("avg_chunk_chars"),
        "hit@1": round(mean("hit@1"), 3), f"hit@{top_k}": round(mean("hit@k"), 3),
        f"recall@{top_k}": round(mean("recall@k"), 3), "mrr": round(mean("rr"), 3),
        f"precision@{top_k}": round(mean("precision@k"), 3),
        "missed_ids": [q["id"] for q, _, s in scored if not s["hit@k"]],
        "partial_ids": [q["id"] for q, _, s in scored if s["hit@k"] and s["recall@k"] < 1],
        "top1_distance": {g: [round(d, 4) for d in v] for g, v in top1.items()},
    }
    log.write_json("summary.json", summary)

    tag = f"cs{size}_ov{overlap}_k{top_k}" + ("" if chunker == "fixed" else f"_{chunker}") + pipeline_tag(settings)
    if args.questions != DEFAULT_QUESTIONS:
        tag += "_" + Path(args.questions).stem  # e.g. _dev: don't overwrite the golden-set file
    out = Path(config.RESULTS_DIR) / f"results_retrieval_{tag}.csv"
    out.parent.mkdir(exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    shutil.copy(out, log.dir / out.name)

    print("\n================ RETRIEVAL SUMMARY ================")
    print(f"Scored questions : {n} (skipped not_in_docs: {summary['skipped_not_in_docs']})")
    print(f"hit@1            : {summary['hit@1']:.3f}")
    print(f"hit@{top_k}            : {summary[f'hit@{top_k}']:.3f}")
    print(f"recall@{top_k}         : {summary[f'recall@{top_k}']:.3f}")
    print(f"MRR              : {summary['mrr']:.3f}")
    for t, v in by_type.items():
        print(f"  {t:<15}: n {v['n']}, hit@{top_k} {v['hit@k']:.3f}, recall@{top_k} {v['recall@k']:.3f}, MRR {v['mrr']:.3f}")
    print(f"Time / question  : {summary['ms_per_question']} ms")
    print(f"precision@{top_k}      : {summary[f'precision@{top_k}']:.3f}")

    print("\n---- Hand check: MRR of the first 3 scored questions ----")
    first3 = scored[:3]
    for q, _, s in first3:
        print(f"  Q{q['id']}: first relevant chunk at rank {s['first_rank']} -> RR = "
              f"{'1/' + str(s['first_rank']) if s['first_rank'] else '0'} = {s['rr']:.3f}")
    if first3:
        terms = " + ".join("%.3f" % s["rr"] for _, _, s in first3)
        print(f"  MRR(first 3) = ({terms}) / {len(first3)} = {sum(s['rr'] for _, _, s in first3) / len(first3):.3f}")

    print(f"\n---- Missed questions (no relevant chunk in top-{top_k}) ----")
    missed = [(q, hits, s) for q, hits, s in scored if not s["hit@k"]]
    partial = [(q, hits, s) for q, hits, s in scored if s["hit@k"] and s["recall@k"] < 1]
    for title, group in (("MISSED", missed), ("PARTIAL (some sources missing)", partial)):
        for q, hits, s in group:
            print(f"\n[{q['id']}] {title}: {q['question']}")
            print(f"     expected: {rows[[r['ID'] for r in rows].index(q['id'])]['Expected source']}")
            for i, h in enumerate(hits, 1):
                print(f"     {i}. {h['chunk_id']}  (distance {h['distance']:.3f})  {h['text'][:90]!r}")
    if not missed and not partial:
        print("  none")

    print("\n---- Top-1 distance: answerable vs not_in_docs (smaller = closer) ----")
    print(f"  answerable  ({len(top1['answerable'])}): {stats(top1['answerable'])}")
    print(f"  not_in_docs ({len(top1['not_in_docs'])}): {stats(top1['not_in_docs'])}")
    if top1["answerable"] and top1["not_in_docs"]:
        overlap_q = [r["ID"] for r in rows if r["Type"] != "not_in_docs"
                     and r["Top-1 distance"] != "-" and r["Top-1 distance"] >= min(top1["not_in_docs"])]
        print(f"  answerable questions as far as or farther than the closest not_in_docs one: {overlap_q or 'none'}")
        print("  -> a distance threshold " + ("can" if not overlap_q else "can NOT") +
              " separate the two groups on this set")
    print(f"\nSaved: {out}  and  {log.dir}/")


if __name__ == "__main__":
    main()
