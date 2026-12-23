"""Run the experiments listed in a YAML file and keep a log of every result (week 3).

Each experiment = the file's baseline + the settings it lists. The "changed" column is worked out automatically,
so a row always says exactly what differs from the baseline.

Two kinds of experiment (key `kind`, default from the file's baseline, else "retrieval"):
  retrieval   eval_retrieval.py only: hit@1, hit@k, MRR, recall@k, precision@k. No LLM answer, takes seconds
              (the first run of a new chunk setting builds its own index in eval_db/).
  answer      run_eval.py: answers + retrieval metrics + LLM judge, `repeat` times (several minutes each).

Usage:
  python run_experiments.py                                   # experiments.yaml (chunking, day 3)
  python run_experiments.py --file experiments_answer.yaml    # prompt / language guard / decompose / rerank (days 4-5)
  python run_experiments.py --file experiments_answer.yaml --only baseline prompt_v5
  python run_experiments.py --skip-done                       # skip names that already have a row
  python run_experiments.py --table                           # only rebuild the markdown table from the csv

Outputs (named after the YAML file, e.g. experiments_answer.yaml -> results/experiments_answer.*):
  results/<file>.csv   one row per run (appended, never overwritten)
  results/<file>.md    latest row of every experiment, best first, difference to baseline, hypotheses
  runs/<time>/         full logs of every run
"""
import argparse
import csv
import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import yaml

import config

RUNS = Path(config.RUNS_DIR)
PARAMS = ["chunker", "chunk_size", "overlap", "top_k", "questions", "retrieval", "rerank", "rerank_candidates",
          "decompose", "decompose_prompt", "prompt_version", "language_guard", "repeat"]
DEFAULTS = {"retrieval": "vector", "rerank": False, "rerank_candidates": 20, "decompose": False, "decompose_prompt": None,
            "prompt_version": None, "language_guard": "auto", "repeat": 1}
RETRIEVAL_COLUMNS = ["date", "name", "changed", "chunker", "chunk_size", "overlap", "top_k", "questions", "scored",
                     "chunks", "avg_chunk_chars", "context_chars", "hit@1", "hit@k", "mrr", "recall@k", "precision@k",
                     "missed_ids", "partial_ids", "hypothesis", "seconds", "run_dir",
                     "retrieval", "rerank", "decompose", "multi_recall@k", "ms_per_question"]
ANSWER_COLUMNS = ["date", "name", "kind", "changed", "chunker", "chunk_size", "overlap", "top_k", "questions",
                  "retrieval", "rerank", "decompose", "prompt_version", "language_guard", "repeat",
                  "answers_ok", "answers_ok_spread", "language_ok", "judge_correct", "judge_correct_spread",
                  "judge_faithful", "judge_agree_correct", "judge_language_ok", "multi_answers_ok", "hit@1", "hit@k", "mrr", "recall@k",
                  "multi_recall@k", "precision@k", "seconds_per_question", "retrieval_seconds", "wrong_ids",
                  "missed_ids", "hypothesis", "seconds", "run_dir"]


def onoff(v):
    return "on" if v in (True, "on", "true", 1) else "off"


def load_experiments(path):
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    base = {**DEFAULTS, **data["baseline"]}
    base.setdefault("kind", "retrieval")
    missing = [p for p in ("chunker", "chunk_size", "overlap", "top_k", "questions") if p not in base]
    if missing:
        raise SystemExit(f"{path}: baseline is missing {missing}")
    out, names = [], set()
    for e in data["experiments"]:
        if e["name"] in names:
            raise SystemExit(f"{path}: experiment name '{e['name']}' is used twice")
        names.add(e["name"])
        unknown = set(e) - set(PARAMS) - {"name", "hypothesis", "kind"}
        if unknown:
            raise SystemExit(f"{path}: experiment '{e['name']}' has unknown key(s) {sorted(unknown)}")
        exp = {**base, **{k: v for k, v in e.items() if k in PARAMS or k == "kind"}, "name": e["name"],
               "hypothesis": e.get("hypothesis", "")}
        if exp["overlap"] >= exp["chunk_size"]:
            raise SystemExit(f"{path}: '{e['name']}': overlap must be smaller than chunk_size")
        exp["changed"] = ", ".join(f"{p}={exp[p]}" for p in PARAMS if p != "repeat" and exp.get(p) != base.get(p)) \
            or "(baseline)"
        out.append(exp)
    return out


def common_args(exp):
    args = ["--chunker", exp["chunker"], "--chunk-size", str(exp["chunk_size"]), "--overlap", str(exp["overlap"]),
            "--top-k", str(exp["top_k"]), "--questions", exp["questions"], "--retrieval", exp["retrieval"],
            "--rerank", onoff(exp["rerank"]), "--rerank-candidates", str(exp["rerank_candidates"]),
            "--decompose", onoff(exp["decompose"])]
    if exp.get("decompose_prompt"):
        args += ["--decompose-prompt", exp["decompose_prompt"]]
    return args


def run_script(cmd, name, wanted):
    """Run a script, return (folder it created that contains `wanted`, seconds)."""
    before = {p.name for p in RUNS.iterdir()} if RUNS.exists() else set()
    print(f"\n######## {name}: {' '.join(cmd)}\n", flush=True)
    t0 = time.perf_counter()
    if subprocess.call([sys.executable] + cmd) != 0:
        raise SystemExit(f"{cmd[0]} failed for '{name}'. Fix the error above and run again "
                         f"(--skip-done skips the experiments that already finished).")
    seconds = time.perf_counter() - t0
    new = sorted(p for p in RUNS.iterdir() if p.name not in before and (p / wanted).exists())
    if not new:
        raise SystemExit(f"{cmd[0]} did not write {wanted} in {RUNS}/")
    return new[-1], seconds


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8")) if Path(path).exists() else {}


def run_retrieval(exp):
    run_dir, seconds = run_script(["eval_retrieval.py"] + common_args(exp), exp["name"], "summary.json")
    s = read_json(run_dir / "summary.json")
    k = s["top_k"]
    return {
        "date": datetime.now().strftime("%Y-%m-%d %H:%M"), "name": exp["name"], "changed": exp["changed"],
        "chunker": exp["chunker"], "chunk_size": exp["chunk_size"], "overlap": exp["overlap"], "top_k": k,
        "questions": exp["questions"], "scored": s["scored_questions"],
        "chunks": s.get("chunks"), "avg_chunk_chars": s.get("avg_chunk_chars"),
        "context_chars": (s.get("avg_chunk_chars") or 0) * k,
        "hit@1": s["hit@1"], "hit@k": s[f"hit@{k}"], "mrr": s["mrr"], "recall@k": s[f"recall@{k}"],
        "precision@k": s[f"precision@{k}"],
        "missed_ids": " ".join(map(str, s["missed_ids"])), "partial_ids": " ".join(map(str, s["partial_ids"])),
        "hypothesis": exp["hypothesis"], "seconds": round(seconds, 1), "run_dir": run_dir.as_posix(),
        "retrieval": exp["retrieval"], "rerank": onoff(exp["rerank"]), "decompose": onoff(exp["decompose"]),
        "multi_recall@k": (s.get("by_type") or {}).get("multi", {}).get("recall@k", ""),
        "ms_per_question": s.get("ms_per_question", ""),
    }


FAST = {}  # set from the command line: {"ids": [...], "no_judge": bool, "repeat": int}


def run_answer(exp):
    repeat = FAST.get("repeat") or exp["repeat"]
    cmd = ["run_eval.py", "--repeat", str(repeat), "--judge-mode", "zero",
           "--language-guard", exp["language_guard"]] + common_args(exp)
    if exp.get("prompt_version"):
        cmd += ["--prompt-version", str(exp["prompt_version"])]
    subset = FAST.get("ids") and exp["questions"] != "eval/test.jsonl"  # the test set is always run in full
    if subset:
        cmd += ["--ids"] + [str(i) for i in FAST["ids"]]
    if FAST.get("no_judge"):
        cmd += ["--no-judge"]
    run_dir, seconds = run_script(cmd, exp["name"], "report.md")
    s = read_json(run_dir / "summary.json")
    stats = s.get("mean_min_max", {})
    mean = lambda key: stats.get(key, [None])[0]
    spread = lambda key: round(stats[key][2] - stats[key][1], 3) if key in stats else ""
    last = (s.get("repeats") or [{}])[-1]
    ev = read_json(RUNS / last.get("eval_run", "-") / "summary.json")
    rows = {k: mean(k) for k in ("answers_ok", "language_ok", "hit@1", "hit@k", "mrr", "recall@k", "precision@k",
                                 "multi_recall@k", "multi_answers_ok", "seconds_per_question", "retrieval_seconds")}
    return {
        "date": datetime.now().strftime("%Y-%m-%d %H:%M"), "name": exp["name"], "kind": "answer",
        "changed": exp["changed"] + (f" [ids {' '.join(map(str, FAST['ids']))}]" if subset else ""),
        **{p: exp.get(p) for p in ("chunker", "chunk_size", "overlap", "top_k", "questions", "retrieval",
                                   "language_guard")}, "repeat": repeat,
        "rerank": onoff(exp["rerank"]), "decompose": onoff(exp["decompose"]),
        "prompt_version": exp.get("prompt_version") or ev.get("prompt_version"),
        **rows, "answers_ok_spread": spread("answers_ok"),
        "judge_correct": mean("judge_zero_correct"), "judge_correct_spread": spread("judge_zero_correct"),
        "judge_faithful": mean("judge_zero_faithful"), "judge_agree_correct": mean("judge_zero_agree_correct"),
        "judge_language_ok": mean("judge_language_ok"),
        "wrong_ids": " ".join(map(str, ev.get("wrong_ids", []))),
        "missed_ids": "", "hypothesis": exp["hypothesis"], "seconds": round(seconds, 1), "run_dir": run_dir.as_posix(),
    }


def append_row(log_csv, row, columns):
    """Append a row; if the file has older columns, rewrite it once with the union of columns."""
    log_csv.parent.mkdir(exist_ok=True)
    old = read_log(log_csv)
    old_cols = list(old[0].keys()) if old else []
    cols = old_cols + [c for c in columns if c not in old_cols] if old_cols else columns
    if old and cols != old_cols:
        with open(log_csv, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            w.writerows(old)
    new_file = not log_csv.exists()
    with open(log_csv, "a", newline="", encoding="utf-8-sig" if new_file else "utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        if new_file:
            w.writeheader()
        w.writerow(row)


def read_log(log_csv):
    if not log_csv.exists():
        return []
    return list(csv.DictReader(open(log_csv, encoding="utf-8-sig")))


def num(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def write_table(log_csv, table_md, names, title):
    latest = {}
    for r in read_log(log_csv):
        latest[r["name"]] = r  # later rows win
    rows = [r for n, r in latest.items() if n in names]
    if not rows:
        return None
    answer = any(r.get("kind") == "answer" for r in rows)
    base = latest.get("baseline")

    def cell(r, key, fmt="{:.3f}"):
        if r.get(key) in (None, ""):
            return "-"
        # compare with the baseline run on the same questions: full_* rows with full_baseline, test_* with test_baseline
        prefix = next((p for p in ("full_", "test_") if r["name"].startswith(p)), "")
        base = latest.get(prefix + "baseline") or latest.get("baseline")
        same_set = base and r.get("questions") == base.get("questions") and \
            ("[ids" in r.get("changed", "")) == ("[ids" in base.get("changed", ""))
        d = "" if not same_set or r is base or base.get(key) in (None, "") else f" ({num(r[key]) - num(base[key]):+.3f})"
        return fmt.format(num(r[key])) + d

    if answer:
        rows.sort(key=lambda r: (-num(r.get("judge_correct")), -num(r.get("answers_ok")), num(r.get("seconds_per_question"))))
        head = ["# " + title, "",
                f"Tạo bởi `run_experiments.py` từ `{log_csv.as_posix()}` (dòng mới nhất của mỗi thí nghiệm), xếp theo "
                "tỷ lệ đúng của giám khảo → đúng theo từ khoá → nhanh hơn. Số trong ngoặc: chênh lệch so với baseline. "
                "Tỷ lệ là trung bình của các lần lặp; 'dao động' = cao nhất − thấp nhất.", "",
                "| # | Thí nghiệm | Thay đổi | Lặp | Đúng (từ khoá) | Dao động | Judge correct | Judge faithful | "
                "Ngôn ngữ (code) | Ngôn ngữ (LLM) | Multi đúng | Multi recall@k | MRR | s/câu | Câu sai |",
                "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
        body = [f"| {i} | {r['name']} | {r['changed']} | {r.get('repeat')} | {cell(r, 'answers_ok')} | "
                f"{r.get('answers_ok_spread') or '-'} | {cell(r, 'judge_correct')} | {cell(r, 'judge_faithful')} | "
                f"{cell(r, 'language_ok')} | {cell(r, 'judge_language_ok')} | {cell(r, 'multi_answers_ok')} | {cell(r, 'multi_recall@k')} | {cell(r, 'mrr')} | "
                f"{cell(r, 'seconds_per_question', '{:.1f}')} | {r.get('wrong_ids') or '-'} |"
                for i, r in enumerate(rows, 1)]
    else:
        rows.sort(key=lambda r: (-num(r["mrr"]), -num(r["hit@k"]), -num(r["hit@1"]), num(r.get("context_chars"))))
        head = ["# " + title, "",
                f"Tạo bởi `run_experiments.py` từ `{log_csv.as_posix()}` (dòng mới nhất của mỗi thí nghiệm), "
                "xếp theo MRR → hit@k → hit@1 → context ngắn hơn. Số trong ngoặc: chênh lệch so với baseline.", "",
                "| # | Thí nghiệm | Thay đổi | Số chunk | Độ dài TB | Context (ký tự) | hit@1 | hit@k | MRR | recall@k | "
                "Multi recall@k | ms/câu | Câu trượt | Thiếu nguồn |",
                "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
        body = [f"| {i} | {r['name']} | {r['changed']} | {r.get('chunks') or '-'} | {r.get('avg_chunk_chars') or '-'} | "
                f"{r.get('context_chars') or '-'} | {cell(r, 'hit@1')} | {cell(r, 'hit@k')} | {cell(r, 'mrr')} | "
                f"{cell(r, 'recall@k')} | {cell(r, 'multi_recall@k')} | {r.get('ms_per_question') or '-'} | "
                f"{r.get('missed_ids') or '-'} | {r.get('partial_ids') or '-'} |" for i, r in enumerate(rows, 1)]
    L = head + body + ["", "## Giả thuyết (ghi trước khi chạy)", ""]
    L += [f"- **{r['name']}**: {r['hypothesis']}" for r in rows if r.get("hypothesis")]
    table_md.write_text("\n".join(L) + "\n", encoding="utf-8")
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default="experiments.yaml")
    ap.add_argument("--only", nargs="+", help="run only these experiment names")
    ap.add_argument("--skip-done", action="store_true", help="skip experiments that already have a row in the csv")
    ap.add_argument("--table", action="store_true", help="only rebuild the markdown table from the csv")
    ap.add_argument("--ids", type=int, nargs="+", help="answer experiments: only these dev questions (faster)")
    ap.add_argument("--no-judge", action="store_true", help="answer experiments: skip the LLM judge (faster)")
    ap.add_argument("--repeat", type=int, help="answer experiments: override `repeat` of the YAML file")
    args = ap.parse_args()
    FAST.update(ids=args.ids, no_judge=args.no_judge, repeat=args.repeat)

    stem = Path(args.file).stem
    log_csv, table_md = Path(config.RESULTS_DIR) / f"{stem}.csv", Path(config.RESULTS_DIR) / f"{stem}.md"
    title = (yaml.safe_load(Path(args.file).read_text(encoding="utf-8")) or {}).get("title", f"Nhật ký thí nghiệm ({stem})")
    experiments = load_experiments(args.file)
    names = [e["name"] for e in experiments]
    if not args.table:
        todo = experiments
        if args.only:
            unknown = set(args.only) - set(names)
            if unknown:
                raise SystemExit(f"Not in {args.file}: {sorted(unknown)}. Names: {names}")
            todo = [e for e in todo if e["name"] in args.only]
        if args.skip_done:
            done = {r["name"] for r in read_log(log_csv)}
            todo = [e for e in todo if e["name"] not in done]
        print(f"{len(todo)} experiment(s): {', '.join(e['name'] + ' (' + e['kind'] + ')' for e in todo) or '-'}")
        for exp in todo:
            if exp["kind"] == "answer":
                row = run_answer(exp)
                append_row(log_csv, row, ANSWER_COLUMNS)
                print(f"-> {exp['name']}: answers {row['answers_ok']}  judge correct {row['judge_correct']}  "
                      f"faithful {row['judge_faithful']}  language {row['language_ok']}  {row['seconds_per_question']} s/q")
            else:
                row = run_retrieval(exp)
                append_row(log_csv, row, RETRIEVAL_COLUMNS)
                print(f"-> {exp['name']}: hit@1 {row['hit@1']}  hit@{row['top_k']} {row['hit@k']}  MRR {row['mrr']}  "
                      f"recall@{row['top_k']} {row['recall@k']}  multi recall {row['multi_recall@k']}  "
                      f"({row['chunks']} chunks, {row['ms_per_question']} ms/q)")

    rows = write_table(log_csv, table_md, set(names), title)
    if not rows:
        raise SystemExit(f"No rows in {log_csv} yet.")
    print(f"\n================ {title} (best first) ================")
    for r in rows:
        if r.get("kind") == "answer":
            print(f"{r['name']:<16} {r['changed'][:40]:<40} answers {num(r['answers_ok']):.3f}  judge {num(r['judge_correct']):.3f}"
                  f"  multi {num(r['multi_answers_ok']):.3f}  {num(r['seconds_per_question']):.1f} s/q  wrong {r['wrong_ids'] or '-'}")
        else:
            print(f"{r['name']:<16} {r['changed'][:40]:<40} hit@1 {num(r['hit@1']):.3f}  hit@k {num(r['hit@k']):.3f}  "
                  f"MRR {num(r['mrr']):.3f}  recall {num(r['recall@k']):.3f}  missed {r['missed_ids'] or '-'}")
    print(f"\nSaved: {log_csv}  and  {table_md}")


if __name__ == "__main__":
    main()
