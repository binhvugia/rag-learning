"""Week 3, day 4 — compare ways of retrieving on the dev set (no LLM answers).

Part A  top_k sweep: vector search with k = 2 / 4 / 6 / 8 -> hit@1, hit@k, recall@k, MRR, precision@k
        and the context length the LLM would get (sum of the k chunk lengths).
Part B  5 methods at the same k: vector | bm25 | hybrid (RRF) | vector + rerank | hybrid + rerank,
        with the average time per question. Rerank methods re-sort the top-`candidates` (20) of their
        first stage with a cross-encoder and keep the best k.
Part C  per question: rank of the first relevant chunk for every method, and which questions each method
        FIXES (missed by vector, found by it) or BREAKS (found by vector, missed by it).

Usage:
  python compare_retrieval.py                                    # chunk setting from config.yaml, eval/dev.jsonl
  python compare_retrieval.py --chunker recursive --chunk-size 500 --overlap 50   # a given chunk setting
  python compare_retrieval.py --best             # the best chunk setting in results/experiments.csv (day 3)
  python compare_retrieval.py --no-rerank                        # without sentence-transformers
  python compare_retrieval.py --reranker BAAI/bge-reranker-base  # smaller reranker (English/Chinese only)

Needs Ollama (bge-m3), pip install rank-bm25 sentence-transformers. The reranker model is downloaded from
Hugging Face the first time (bge-reranker-v2-m3 ~2.3 GB).
Outputs (tag = cs<size>_ov<overlap>[_recursive]_<questions>):
  results/retrieval_topk_<tag>.csv                 part A
  results/retrieval_methods_<tag>.csv              part B
  results/retrieval_methods_<tag>_per_question.csv part C
  results/retrieval_methods_<tag>.md               A + B + C as markdown tables, ready for the notes
  runs/<time>/                                     config, summary.json, per_question.json (every ranked list)
"""
import argparse
import csv
import time
from pathlib import Path

import config
from eval_retrieval import score
from evaluate import get_collection, load_questions
from llm import embed
from retrievers import BM25Index, Reranker, bm25_search, rrf_fuse, vector_search
from run_log import RunLog

METHODS = ["vector", "bm25", "hybrid", "vector+rerank", "hybrid+rerank"]


def mean(xs):
    return sum(xs) / len(xs) if xs else 0.0


def write_csv(path, rows):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def md_table(rows):
    keys = list(rows[0])
    return "\n".join(["| " + " | ".join(keys) + " |", "|" + "---|" * len(keys)] +
                     ["| " + " | ".join(str(r[k]) for k in keys) + " |" for r in rows])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--chunk-size", type=int, default=config.CHUNK_SIZE)
    ap.add_argument("--overlap", type=int, default=config.CHUNK_OVERLAP)
    ap.add_argument("--chunker", choices=["fixed", "recursive"], default=config.CHUNKER)
    ap.add_argument("--questions", default="eval/dev.jsonl")
    ap.add_argument("--top-k", type=int, default=4, help="k used to compare the 5 methods (part B)")
    ap.add_argument("--k-values", type=int, nargs="+", default=[2, 4, 6, 8], help="k values of part A")
    ap.add_argument("--candidates", type=int, default=20, help="top-N of each first stage for RRF and rerank")
    ap.add_argument("--rrf-k", type=int, default=60)
    ap.add_argument("--bm25-k1", type=float, default=1.5)
    ap.add_argument("--bm25-b", type=float, default=0.75)
    ap.add_argument("--reranker", default="BAAI/bge-reranker-v2-m3")
    ap.add_argument("--no-rerank", action="store_true")
    ap.add_argument("--best", action="store_true",
                    help="use the chunk setting ranked first by run_experiments.py (results/experiments.csv)")
    args = ap.parse_args()
    if args.best:
        from run_experiments import read_log, rank_key
        latest = {r["name"]: r for r in read_log()}
        if not latest:
            raise SystemExit("results/experiments.csv is empty: run run_experiments.py first (or drop --best)")
        best = min(latest.values(), key=rank_key)
        args.chunker, args.chunk_size, args.overlap = best["chunker"], int(best["chunk_size"]), int(best["overlap"])
        print(f"--best: '{best['name']}' from results/experiments.csv -> {args.chunker} {args.chunk_size}/{args.overlap}")

    k, N = args.top_k, max(args.candidates, max(args.k_values), args.top_k)
    methods = METHODS[:3] if args.no_rerank else METHODS
    questions = load_questions(args.questions)
    col = get_collection(args.chunk_size, args.overlap, args.chunker)
    index = BM25Index.from_collection(col, k1=args.bm25_k1, b=args.bm25_b)
    reranker, load_s = None, 0.0
    if not args.no_rerank:
        print(f"Loading reranker {args.reranker} (downloads the first time)...", flush=True)
        t0 = time.perf_counter()
        reranker = Reranker(args.reranker)
        load_s = time.perf_counter() - t0

    tag = f"cs{args.chunk_size}_ov{args.overlap}" + ("" if args.chunker == "fixed" else f"_{args.chunker}") \
          + f"_{Path(args.questions).stem}"
    settings = config.snapshot(chunk_size=args.chunk_size, overlap=args.overlap, top_k=k, chunker=args.chunker)
    settings["retrieval_compare"] = {
        "questions": args.questions, "k_values": args.k_values, "candidates": args.candidates, "rrf_k": args.rrf_k,
        "bm25": {"k1": args.bm25_k1, "b": args.bm25_b, "tokenizer": r"lower-case \w+"},
        "reranker": None if args.no_rerank else args.reranker}
    log = RunLog("compare_retrieval", settings, "(retrieval only, no prompt)",
                 {"collection": col.name, "chunks": col.count()})
    print(f"Questions: {args.questions} ({len(questions)}) | {args.chunker} {args.chunk_size}/{args.overlap} | "
          f"{col.count()} chunks | methods at k={k}: {', '.join(methods)}\n")

    per_q = []  # one record per question: ranked lists (top-N) and seconds per method
    for q in questions:
        t0 = time.perf_counter()
        qvec = embed([q["question"]])[0]
        vec = vector_search(col, q["question"], N, qvec)
        t_vec = time.perf_counter() - t0
        t0 = time.perf_counter()
        kw = bm25_search(index, q["question"], N)
        t_bm25 = time.perf_counter() - t0
        t0 = time.perf_counter()
        hyb = rrf_fuse([vec[:args.candidates], kw[:args.candidates]], args.rrf_k, N)
        t_fuse = time.perf_counter() - t0
        lists = {"vector": vec, "bm25": kw, "hybrid": hyb}
        secs = {"vector": t_vec, "bm25": t_bm25, "hybrid": t_vec + t_bm25 + t_fuse}
        if reranker:
            t0 = time.perf_counter()
            lists["vector+rerank"] = reranker.rerank(q["question"], vec[:args.candidates])
            secs["vector+rerank"] = t_vec + time.perf_counter() - t0
            t0 = time.perf_counter()
            lists["hybrid+rerank"] = reranker.rerank(q["question"], hyb[:args.candidates])
            secs["hybrid+rerank"] = secs["hybrid"] + time.perf_counter() - t0
        per_q.append({"q": q, "lists": lists, "secs": secs})
        line = "  ".join(f"{m} {secs[m] * 1000:.0f}ms" for m in methods)
        print(f"[{q['id']:>2}] {q['type']:<11} {line}", flush=True)

    scored = [r for r in per_q if r["q"]["type"] != "not_in_docs"]

    # ---------------- part A: top_k sweep (vector)
    sweep = []
    for kk in args.k_values:
        s = [score(r["q"], r["lists"]["vector"][:kk]) for r in scored]
        ctx = mean([sum(len(h["text"]) for h in r["lists"]["vector"][:kk]) for r in per_q])
        sweep.append({"k": kk, "hit@1": round(mean([x["hit@1"] for x in s]), 3),
                      "hit@k": round(mean([x["hit@k"] for x in s]), 3),
                      "recall@k": round(mean([x["recall@k"] for x in s]), 3),
                      "MRR": round(mean([x["rr"] for x in s]), 3),
                      "precision@k": round(mean([x["precision@k"] for x in s]), 3),
                      "context chars": round(ctx),
                      "missed": " ".join(str(r["q"]["id"]) for r, x in zip(scored, s) if not x["hit@k"]) or "-"})

    # ---------------- part B: methods at k
    S = {m: [score(r["q"], r["lists"][m][:k]) for r in scored] for m in methods}
    summary_rows = []
    for m in methods:
        s = S[m]
        summary_rows.append({
            "method": m, "hit@1": round(mean([x["hit@1"] for x in s]), 3),
            f"hit@{k}": round(mean([x["hit@k"] for x in s]), 3),
            f"recall@{k}": round(mean([x["recall@k"] for x in s]), 3),
            "MRR": round(mean([x["rr"] for x in s]), 3),
            f"precision@{k}": round(mean([x["precision@k"] for x in s]), 3),
            "ms/question": round(mean([r["secs"][m] for r in per_q]) * 1000),
            "missed": " ".join(str(r["q"]["id"]) for r, x in zip(scored, s) if not x["hit@k"]) or "-",
            "partial": " ".join(str(r["q"]["id"]) for r, x in zip(scored, s) if x["hit@k"] and x["recall@k"] < 1) or "-",
        })

    # ---------------- part C: per question, fixed / broken vs vector
    rank = lambda x: x["first_rank"] or "-"
    pq_rows, changes = [], {m: {"fixed": [], "broken": [], "up": [], "down": []} for m in methods[1:]}
    for i, r in enumerate(scored):
        qid, base = r["q"]["id"], S["vector"][i]
        row = {"ID": qid, "type": r["q"]["type"], "question": r["q"]["question"][:80]}
        for m in methods:
            x = S[m][i]
            row[f"{m} rank"] = rank(x)
            row[f"{m} recall"] = round(x["recall@k"], 2)
        pq_rows.append(row)
        for m in methods[1:]:
            x = S[m][i]
            if x["hit@k"] > base["hit@k"] or x["recall@k"] > base["recall@k"]:
                changes[m]["fixed"].append(qid)
            elif x["hit@k"] < base["hit@k"] or x["recall@k"] < base["recall@k"]:
                changes[m]["broken"].append(qid)
            elif x["rr"] > base["rr"]:
                changes[m]["up"].append(qid)
            elif x["rr"] < base["rr"]:
                changes[m]["down"].append(qid)
    change_rows = [{"method": m, "fixes (missed or partial → found)": " ".join(map(str, c["fixed"])) or "-",
                    "breaks (found → missed or partial)": " ".join(map(str, c["broken"])) or "-",
                    "rank better": " ".join(map(str, c["up"])) or "-",
                    "rank worse": " ".join(map(str, c["down"])) or "-"} for m, c in changes.items()]

    # reranker / RRF top-1 score: answerable vs not_in_docs (can a threshold say "not in the documents"?)
    top1 = {}
    for m, key in (("vector", "distance"), ("vector+rerank", "rerank"), ("hybrid+rerank", "rerank")):
        if m not in methods:
            continue
        grp = {"answerable": [], "not_in_docs": []}
        for r in per_q:
            grp["not_in_docs" if r["q"]["type"] == "not_in_docs" else "answerable"].append(r["lists"][m][0][key])
        top1[f"{m} top-1 {key}"] = {g: [round(v, 3) for v in sorted(vals)] for g, vals in grp.items()}

    # ---------------- save
    out = Path(config.RESULTS_DIR)
    out.mkdir(exist_ok=True)
    files = {"topk": out / f"retrieval_topk_{tag}.csv", "methods": out / f"retrieval_methods_{tag}.csv",
             "per_q": out / f"retrieval_methods_{tag}_per_question.csv", "md": out / f"retrieval_methods_{tag}.md"}
    write_csv(files["topk"], sweep)
    write_csv(files["methods"], summary_rows)
    write_csv(files["per_q"], pq_rows)
    log.write_json("summary.json", {"settings": settings["retrieval_compare"], "topk": sweep, "methods": summary_rows,
                                    "changes_vs_vector": change_rows, "top1_scores": top1,
                                    "reranker_load_seconds": round(load_s, 1)})
    log.write_json("per_question.json", [
        {"id": r["q"]["id"], "question": r["q"]["question"], "type": r["q"]["type"],
         "seconds": {m: round(v, 3) for m, v in r["secs"].items()},
         "ranked": {m: [{"chunk_id": h["chunk_id"], "source": h["source"], "page": h.get("page"), "section": h.get("section"),
                         **{s: h[s] for s in ("distance", "bm25", "rrf", "rerank") if h.get(s) is not None}}
                        for h in hits] for m, hits in r["lists"].items()}} for r in per_q])
    md = [f"# So sánh truy xuất: {args.chunker} {args.chunk_size}/{args.overlap}, {args.questions}", "",
          f"{len(scored)} câu có nguồn ({len(per_q) - len(scored)} câu not_in_docs không tính điểm), "
          f"{col.count()} chunk. Tạo bởi `compare_retrieval.py`, log: `{log.dir.as_posix() if log.dir else '-'}`.", "",
          "## A. top_k (vector)", "", md_table(sweep), "",
          f"## B. 5 cách truy xuất, k = {k}", "",
          f"Ứng viên cho RRF / rerank: top-{args.candidates} mỗi bên, RRF k = {args.rrf_k}, BM25 k1 = {args.bm25_k1}, "
          f"b = {args.bm25_b}" + ("" if args.no_rerank else f", reranker `{args.reranker}` (tải model: {load_s:.0f} s, "
                                  "không tính vào thời gian mỗi câu)") + ". Thời gian vector đã gồm embed câu hỏi.", "",
          md_table(summary_rows), "",
          "## C. Từng câu: hạng của chunk đúng đầu tiên (\"-\" = không có trong top-k)", "",
          md_table([{k_: v for k_, v in r.items() if not k_.endswith("recall")} for r in pq_rows]), "",
          "So với vector:", "", md_table(change_rows), ""]
    if top1:
        md += ["## D. Điểm top-1: câu có đáp án vs not_in_docs", ""]
        for name, g in top1.items():
            md.append(f"- {name}: answerable {g['answerable']} | not_in_docs {g['not_in_docs']}")
        md.append("")
    files["md"].write_text("\n".join(md), encoding="utf-8")
    for f in files.values():
        (log.dir / f.name).write_bytes(f.read_bytes())

    print("\n================ A. TOP_K (vector) ================")
    for r in sweep:
        print(f"k={r['k']}: hit@1 {r['hit@1']:.3f}  hit@k {r['hit@k']:.3f}  recall {r['recall@k']:.3f}  "
              f"MRR {r['MRR']:.3f}  P@k {r['precision@k']:.3f}  context {r['context chars']} chars  missed {r['missed']}")
    print(f"\n================ B. METHODS (k={k}) ================")
    for r in summary_rows:
        print(f"{r['method']:<14} hit@1 {r['hit@1']:.3f}  hit@{k} {r[f'hit@{k}']:.3f}  recall {r[f'recall@{k}']:.3f}  "
              f"MRR {r['MRR']:.3f}  {r['ms/question']:>5} ms  missed {r['missed']}  partial {r['partial']}")
    print("\n================ C. VS VECTOR ================")
    for r in change_rows:
        print(f"{r['method']:<14} fixes {r['fixes (missed or partial → found)']:<10} breaks "
              f"{r['breaks (found → missed or partial)']:<10} rank better {r['rank better']:<12} rank worse {r['rank worse']}")
    print(f"\nSaved: {files['md']} (+ 3 csv)  and  {log.dir}/")


if __name__ == "__main__":
    main()
