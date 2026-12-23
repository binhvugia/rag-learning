"""One command for the whole evaluation: answers + retrieval + LLM judge, then results/report.md and results/results.csv.

Steps for every repeat:
  1. evaluate.py           ask the RAG system all questions (answers, keyword check, language check)
  2. eval_retrieval.py     hit@1, hit@k, recall@k, MRR, precision@k on the chunks retrieved in step 1
                           (--from-run: the same chunks, no second search)
  3. eval_generation.py    LLM judge: correct / faithful, and agreement with eval/human_labels.csv

Usage:
  python run_eval.py                          # baseline with config.yaml, judge few-shot
  python run_eval.py --repeat 3               # same config 3 times -> is the score stable?
  python run_eval.py --top-k 8                # any setting of evaluate.py can be passed on
  python run_eval.py --judge-mode both        # judge with zero-shot and few-shot prompts
  python run_eval.py --no-judge               # skip step 3 (faster)
  python run_eval.py --reuse-run runs/2026-12-10_10-46-45   # skip step 1, report on an existing run

Outputs in results/ (also copied into the run_eval folder in runs/):
  report.md     settings, scores of every repeat, mean / min / max, wrong and missed questions
  results.csv   one row per question and repeat, all checks side by side
"""
import argparse
import csv
import json
import shutil
import subprocess
import sys
from pathlib import Path

import config
from run_log import RunLog

RUNS = Path(config.RUNS_DIR)


def run_step(args, label):
    """Run one script, show its output live, return the new folder it created in runs/."""
    before = {p.name for p in RUNS.iterdir()} if RUNS.exists() else set()
    print(f"\n######## {label}: {' '.join(args)}\n", flush=True)
    code = subprocess.call([sys.executable] + args)
    if code != 0:
        raise SystemExit(f"{label} failed (exit code {code}). Fix the error above and run again.")
    new = sorted(p for p in RUNS.iterdir() if p.name not in before and p.is_dir())
    if not new:
        raise SystemExit(f"{label} did not create a folder in {RUNS}/")
    return new[-1]


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8")) if Path(path).exists() else {}


def read_log(run_dir):
    p = Path(run_dir) / "log.jsonl"
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.exists() else []


def ratio(text):
    """'17/18' or '17/18 = 94%' -> 0.944 ; None stays None."""
    if not text:
        return None
    a, b = str(text).split("=")[0].strip().split("/")
    return int(a) / int(b) if int(b) else None


def fmt(v):
    return "-" if v is None else f"{v:.3f}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--judge-mode", choices=["zero", "few", "both"], default="zero",
                    help="zero-shot by default: in week 2 it agreed with the hand grades as well as few-shot, and is faster")
    ap.add_argument("--no-judge", action="store_true")
    ap.add_argument("--reuse-run", help="use the answers of an existing evaluate.py run (skips step 1)")
    ap.add_argument("--judge-model", default=None)
    # settings passed on to evaluate.py
    ap.add_argument("--chunk-size", type=int)
    ap.add_argument("--overlap", type=int)
    ap.add_argument("--top-k", type=int)
    ap.add_argument("--chunker", choices=["fixed", "recursive"])
    ap.add_argument("--prompt-version")
    ap.add_argument("--questions")
    ap.add_argument("--ids", type=int, nargs="+")
    ap.add_argument("--language-guard", choices=["auto", "on", "off"])
    ap.add_argument("--retrieval", choices=["vector", "bm25", "hybrid"])
    ap.add_argument("--rerank", choices=["on", "off"])
    ap.add_argument("--rerank-candidates", type=int)
    ap.add_argument("--decompose", choices=["on", "off"])
    ap.add_argument("--decompose-prompt")
    args = ap.parse_args()

    passthrough = []
    for flag, val in (("--chunk-size", args.chunk_size), ("--overlap", args.overlap), ("--top-k", args.top_k),
                      ("--chunker", args.chunker), ("--prompt-version", args.prompt_version), ("--questions", args.questions),
                      ("--language-guard", args.language_guard), ("--retrieval", args.retrieval), ("--rerank", args.rerank),
                      ("--rerank-candidates", args.rerank_candidates), ("--decompose", args.decompose),
                      ("--decompose-prompt", args.decompose_prompt)):
        if val is not None:
            passthrough += [flag, str(val)]
    if args.ids:
        passthrough += ["--ids"] + [str(i) for i in args.ids]
    if args.reuse_run and args.repeat > 1:
        raise SystemExit("--reuse-run reports on one existing run; it cannot be combined with --repeat")

    repeats = []
    for i in range(1, args.repeat + 1):
        tag = f"repeat {i}/{args.repeat}"
        eval_dir = Path(args.reuse_run) if args.reuse_run else run_step(["evaluate.py"] + passthrough, f"{tag} - answers")
        retr_args = ["eval_retrieval.py", "--from-run", str(eval_dir)]
        if args.questions:
            retr_args += ["--questions", args.questions]
        retr_dir = run_step(retr_args, f"{tag} - retrieval")
        judge_dir = None
        if not args.no_judge:
            judge_args = ["eval_generation.py", "--from-run", str(eval_dir), "--mode", args.judge_mode]
            if args.judge_model:
                judge_args += ["--model", args.judge_model]
            judge_dir = run_step(judge_args, f"{tag} - LLM judge")
        repeats.append({"n": i, "eval": eval_dir, "retr": retr_dir, "judge": judge_dir})

    # ---------- collect ----------
    first_cfg = (repeats[0]["eval"] / "config.yaml").read_text(encoding="utf-8")
    settings_lines = [l for l in first_cfg.splitlines()
                      if l.split(":")[0] in ("chunk_size", "overlap", "chunker", "top_k", "retrieval", "rerank", "rerank_model",
                                             "rerank_candidates", "decompose", "decompose_prompt", "language_guard", "embedding_model", "llm_model",
                                             "temperature", "prompt_version")]
    metric_rows, question_rows = [], []
    for rep in repeats:
        es, rs = read_json(rep["eval"] / "summary.json"), read_json(rep["retr"] / "summary.json")
        js = read_json(rep["judge"] / "summary.json") if rep["judge"] else {}
        k = es.get("top_k", rs.get("top_k"))
        m = {"repeat": rep["n"], "eval_run": rep["eval"].name,
             "answers_ok": ratio(es.get("answer_ok")), "language_ok": ratio(es.get("language_ok")),
             "hit@1": rs.get("hit@1"), f"hit@k": rs.get(f"hit@{k}"), "recall@k": rs.get(f"recall@{k}"),
             "mrr": rs.get("mrr"), "precision@k": rs.get(f"precision@{k}"),
             "multi_recall@k": (rs.get("by_type") or {}).get("multi", {}).get("recall@k"),
             "multi_answers_ok": ratio((es.get("by_type") or {}).get("multi")),
             "seconds_per_question": es.get("avg_seconds"),
             "retrieval_seconds": es.get("avg_retrieval_seconds")}
        for mode, s in js.get("modes", {}).items():
            m[f"judge_{mode}_correct"] = ratio(s.get("correct_rate"))
            m[f"judge_{mode}_faithful"] = ratio(s.get("faithful_rate"))
            m["judge_language_ok"] = ratio(s.get("language_rate"))
            m[f"judge_{mode}_agree_correct"] = ratio(s.get("agreement_correct"))
            m[f"judge_{mode}_agree_faithful"] = ratio(s.get("agreement_faithful"))
        m["_eval"], m["_retr"], m["_judge"] = es, rs, js
        metric_rows.append(m)

        retr = {r["id"]: r for r in read_log(rep["retr"])}
        judge = {r["id"]: r.get("judge", {}) for r in read_log(rep["judge"])} if rep["judge"] else {}
        for r in read_log(rep["eval"]):
            q, rt, jd = r["id"], retr.get(r["id"], {}), judge.get(r["id"], {})
            row = {"repeat": rep["n"], "id": q, "type": r["type"], "question": r["question"],
                   "hit@k": rt.get("hit@k", "-"), "rr": rt.get("rr", "-"),
                   "top1_distance": rt.get("top1_distance", "-"),
                   "answer_ok_keywords": int(bool(r.get("answer_ok"))),
                   "language_ok": int(bool(r.get("language_ok"))), "error_type": r.get("error"),
                   "answer": r["answer"], "expected_answer": r["expected_answer"]}
            for mode, j in jd.items():
                row[f"judge_{mode}_correct"] = j.get("correct")
                row[f"judge_{mode}_faithful"] = j.get("faithful")
                row[f"judge_{mode}_reason"] = j.get("reason") or j.get("judge_error")
                row["human_correct"], row["human_faithful"] = j.get("human_correct"), j.get("human_faithful")
            question_rows.append(row)

    numeric = [key for key in metric_rows[0] if not key.startswith("_") and key not in ("repeat", "eval_run")]
    stats = {}
    for key in numeric:
        vals = [m.get(key) for m in metric_rows if m.get(key) is not None]
        if vals:
            stats[key] = (sum(vals) / len(vals), min(vals), max(vals))

    # ---------- write ----------
    log = RunLog("run_eval", config.snapshot(), "(report of evaluate + eval_retrieval + eval_generation)",
                 {"steps": [{k: str(v) for k, v in r.items()} for r in repeats]})
    log.write_json("summary.json", {"repeats": [{k: v for k, v in m.items() if not k.startswith("_")}
                                                for m in metric_rows],
                                    "mean_min_max": {k: [round(x, 3) for x in v] for k, v in stats.items()}})

    fields = list(dict.fromkeys(k for row in question_rows for k in row))
    out_dir = Path(config.RESULTS_DIR)
    out_dir.mkdir(exist_ok=True)
    with open(out_dir / "results.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(question_rows)

    last = metric_rows[-1]
    es, rs, js = last["_eval"], last["_retr"], last["_judge"]
    k = es.get("top_k")
    L = [f"# Evaluation report", "",
         f"Questions: `{es.get('questions_file')}` ({es.get('questions')}) · repeats: {len(repeats)} · "
         f"judge: {'off' if args.no_judge else {'zero': 'zero-shot', 'few': 'few-shot', 'both': 'zero-shot + few-shot'}[args.judge_mode]}", "",
         "## Settings", "", "```", *settings_lines, "```", "",
         "## Scores per repeat", "",
         "| Repeat | Run | Answers OK | Language OK | hit@1 | hit@k | recall@k | MRR | precision@k |"
         + "".join(f" judge {m} correct | judge {m} faithful | agree (correct) |" for m in js.get("modes", {})),
         "|---|---|---|---|---|---|---|---|---|" + "---|---|---|" * len(js.get("modes", {}))]
    for m in metric_rows:
        L.append(f"| {m['repeat']} | `{m['eval_run']}` | {fmt(m['answers_ok'])} | {fmt(m['language_ok'])} | "
                 f"{fmt(m['hit@1'])} | {fmt(m['hit@k'])} | {fmt(m['recall@k'])} | {fmt(m['mrr'])} | "
                 f"{fmt(m['precision@k'])} |" + "".join(
                     f" {fmt(m.get(f'judge_{mode}_correct'))} | {fmt(m.get(f'judge_{mode}_faithful'))} | "
                     f"{fmt(m.get(f'judge_{mode}_agree_correct'))} |" for mode in js.get("modes", {})))
    L += ["", f"k = {k}. Answers OK = keyword check of evaluate.py. Judge scores are shares of answers graded 1.", ""]
    if len(repeats) > 1:
        L += ["## Stability over repeats (mean / min / max)", "", "| Metric | Mean | Min | Max | Spread |",
              "|---|---|---|---|---|"]
        for key, (mean, lo, hi) in stats.items():
            L.append(f"| {key} | {mean:.3f} | {lo:.3f} | {hi:.3f} | {hi - lo:.3f} |")
        unstable = [key for key, (_, lo, hi) in stats.items() if hi - lo > 1e-9]
        L += ["", "All metrics identical in every repeat." if not unstable else
              f"Metrics that changed between repeats: {', '.join(unstable)}.", ""]
    L += ["## Wrong answers (last repeat)", "",
          f"Keyword check: {es.get('answer_ok')} correct, by type {es.get('by_type')}. "
          f"Wrong: {es.get('wrong_ids') or 'none'}.", ""]
    last_rows = [r for r in question_rows if r["repeat"] == last["repeat"]]
    for r in last_rows:
        if not r["answer_ok_keywords"] or any(r.get(f"judge_{mm}_correct") == 0 for mm in js.get("modes", {})):
            L.append(f"- **Q{r['id']}** ({r['type']}, {r['error_type']}): {r['answer'][:220]}")
    modes = list(js.get("modes", {}))
    if modes:
        L += ["", "## Keyword check and judge disagree (grade these by hand)", "",
              "| Q | Type | Keyword | " + " | ".join(f"Judge {m}" for m in modes) + " | Human | Answer |",
              "|---|---|---|" + "---|" * len(modes) + "---|---|"]
        for r in last_rows:
            verdicts = [r.get(f"judge_{m}_correct") for m in modes]
            if any(v is not None and v != r["answer_ok_keywords"] for v in verdicts):
                L.append(f"| {r['id']} | {r['type']} | {r['answer_ok_keywords']} | "
                         + " | ".join("-" if v is None else str(v) for v in verdicts)
                         + f" | {'-' if r.get('human_correct') is None else r['human_correct']} | "
                         + r["answer"][:160].replace("|", "/").replace("\n", " ") + " |")
    L += ["", "## Retrieval", "",
          f"Missed (no relevant chunk in top-{k}): {rs.get('missed_ids') or 'none'} · "
          f"partly found: {rs.get('partial_ids') or 'none'}", ""]
    if js:
        L += ["## LLM judge vs hand grades", ""]
        for mode, s in js.get("modes", {}).items():
            L.append(f"- **{mode}-shot**: correct {s.get('correct_rate')}, faithful {s.get('faithful_rate')}, "
                     f"agreement correct {s.get('agreement_correct') or '-'}, faithful {s.get('agreement_faithful') or '-'}; "
                     f"disagree on correct {s.get('disagree_correct_ids') or 'none'}, on faithful "
                     f"{s.get('disagree_faithful_ids') or 'none'}; JSON errors {s.get('judge_errors') or 'none'}")
        L.append("")
    L += ["## Run folders", ""] + [
        f"- repeat {r['n']}: answers `{r['eval'].name}`, retrieval `{r['retr'].name}`"
        + (f", judge `{r['judge'].name}`" if r["judge"] else "") for r in repeats]
    (out_dir / "report.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    for name in ("report.md", "results.csv"):
        shutil.copy(out_dir / name, log.dir / name)

    print("\n================ RUN_EVAL ================")
    for key, (mean, lo, hi) in stats.items():
        print(f"{key:<26} mean {mean:.3f}   min {lo:.3f}   max {hi:.3f}")
    print(f"\nSaved: {out_dir}/report.md, {out_dir}/results.csv  and  {log.dir}/")


if __name__ == "__main__":
    main()
