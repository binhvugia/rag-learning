"""Grade the ANSWERS of a run with an LLM judge (LLM-as-a-judge) and compare it with your hand grades.

It does not ask the RAG system again: it reads question, expected answer, retrieved passages and the
system answer from a run log written by evaluate.py (runs/<time>/log.jsonl).

Usage:
  python eval_generation.py --make-labels            # 1. create eval/human_labels.csv from the latest
                                                      #    evaluate run -> fill in 0/1 by hand in Excel
  python eval_generation.py                          # 2. judge zero-shot AND few-shot + agreement with you
  python eval_generation.py --mode few               #    only one prompt
  python eval_generation.py --from-run runs/2026-12-10_11-00-00 --ids 6 14
  python eval_generation.py --model llama3.1:8b      #    another judge model

The judge returns JSON {"reason": "...", "correct": 0/1, "faithful": 0/1}:
  correct   the answer gives the same key facts as the expected answer
  faithful  every statement in the answer is supported by the retrieved passages
The reason comes first so the model explains before it scores. The output is forced to that shape twice:
Ollama's "format" (JSON schema) while generating, then pydantic validation; if it is still invalid the
judge is asked again (at most 2 retries) and finally recorded as judge_error.

Outputs: results/results_judge_<run>.csv and runs/<time>/ (kind "judge", summary.json with agreement rates).
"""
import argparse
import csv
import json
import shutil
import time
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ValidationError

import config
from llm import chat
from query import place
from run_log import RunLog

LABELS = Path("eval/human_labels.csv")
PROMPTS = {"zero": "judge_zero_shot", "few": "judge_few_shot"}
MAX_RETRIES = 2


class Judgment(BaseModel):
    reason: str
    correct: Literal[0, 1]
    faithful: Literal[0, 1]


SCHEMA = Judgment.model_json_schema()  # keys in this order: reason, correct, faithful


class LanguageCheck(BaseModel):
    question_language: str
    answer_language: str
    same: Literal[0, 1]


LANGUAGE_SCHEMA = LanguageCheck.model_json_schema()
LANGUAGE_PROMPT = (
    "You check languages. Name the main language of the QUESTION and of the ANSWER (for example English, "
    "Vietnamese, Chinese). same = 1 only if the whole answer is written in the language of the question; "
    "names, numbers, codes and technical terms kept as they are do not count as another language. "
    "same = 0 if the answer is in another language or mixes in sentences or words of another language "
    "(for example Chinese characters). A Vietnamese question may be typed without accents: it is still "
    "Vietnamese. Reply with JSON only.")


def judge_language(question, answer, model):
    """Week 3: a language check that does not use query.language_ok, the same code the language guard uses
    (measuring the guard with its own function would always give 1.000). Returns 1 / 0, or None on error."""
    for _ in range(MAX_RETRIES + 1):
        raw = chat([{"role": "system", "content": LANGUAGE_PROMPT},
                    {"role": "user", "content": f"QUESTION: {question}\nANSWER: {answer}"}],
                   model=model, temperature=0, fmt=LANGUAGE_SCHEMA)
        try:
            return LanguageCheck.model_validate_json(raw).same
        except ValidationError:
            continue
    return None


# ---------- reading runs ----------

def latest_evaluate_run():
    for d in sorted(Path(config.RUNS_DIR).iterdir(), reverse=True):
        cfg = d / "config.yaml"
        if (d / "log.jsonl").exists() and cfg.exists() and "kind: evaluate" in cfg.read_text(encoding="utf-8"):
            return d
    raise SystemExit("No evaluate run in runs/. Run: python evaluate.py")


def load_run(run_dir):
    records = [json.loads(line) for line in (Path(run_dir) / "log.jsonl").read_text(encoding="utf-8").splitlines()
               if line.strip()]
    missing = [r.get("n") for r in records if "expected_answer" not in r]
    if missing:
        raise SystemExit(f"{run_dir} is not an evaluate.py run (no expected answers).")
    return records


# ---------- human labels ----------

def make_labels(run_dir, records, force):
    if LABELS.exists() and not force:
        raise SystemExit(f"{LABELS} already exists. Use --force to overwrite it (your grades would be lost).")
    LABELS.parent.mkdir(exist_ok=True)
    with open(LABELS, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["run", "id", "type", "question", "expected_answer", "answer", "retrieved_passages",
                    "human_correct", "human_faithful", "note"])
        for r in records:
            passages = "\n\n".join(f"[{h['rank']}] {h['source']}, {place(h)}: {h['text']}" for h in r["retrieved"])
            w.writerow([Path(run_dir).name, r["id"], r["type"], r["question"], r["expected_answer"],
                        r["answer"], passages, "", "", ""])
    print(f"Created {LABELS} with {len(records)} answers from {run_dir}.")
    print("Open it in Excel and fill human_correct and human_faithful with 1 or 0 (see the rules in "
          "prompts/judge_zero_shot.txt). Save as CSV UTF-8, then run: python eval_generation.py")


def load_labels(run_dir):
    if not LABELS.exists():
        return {}
    labels, runs = {}, set()
    with open(LABELS, encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            runs.add(row.get("run", ""))
            to_int = lambda v: int(v) if v.strip() in ("0", "1") else None
            labels[int(row["id"])] = {"correct": to_int(row.get("human_correct", "")),
                                      "faithful": to_int(row.get("human_faithful", ""))}
    if Path(run_dir).name not in runs:
        print(f"WARNING: {LABELS} was made from run {sorted(runs)}, not {Path(run_dir).name}: "
              f"the answers may differ, so the agreement can be wrong.")
    return labels


# ---------- the judge ----------

def judge_input(r):
    passages = "\n".join(f"[{h['rank']}] {h['text']}" for h in r["retrieved"])
    return (f"QUESTION: {r['question']}\nEXPECTED ANSWER: {r['expected_answer']}\n"
            f"PASSAGES:\n{passages}\nSYSTEM ANSWER: {r['answer']}")


def judge(system_prompt, r, model):
    """Returns (Judgment or None, raw text, attempts, error message)."""
    messages = [{"role": "system", "content": system_prompt}, {"role": "user", "content": judge_input(r)}]
    raw, error = "", ""
    for attempt in range(1, MAX_RETRIES + 2):
        raw = chat(messages, model=model, temperature=0, fmt=SCHEMA)
        try:
            return Judgment.model_validate_json(raw), raw, attempt, ""
        except ValidationError as e:
            error = "; ".join(f"{'.'.join(map(str, x['loc'])) or 'json'}: {x['msg']}" for x in e.errors())
            messages += [{"role": "assistant", "content": raw},
                         {"role": "user", "content": f"Your reply is not valid ({error}). Reply again with JSON "
                                                     f'only: {{"reason": "...", "correct": 0 or 1, "faithful": 0 or 1}}'}]
    return None, raw, MAX_RETRIES + 1, error


def agreement(pairs):
    """pairs: list of (judge, human) with both 0/1 -> (agree, total, rate)."""
    agree = sum(j == h for j, h in pairs)
    return agree, len(pairs), (agree / len(pairs) if pairs else None)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from-run", help="evaluate.py run to grade (default: the latest one)")
    ap.add_argument("--mode", choices=["zero", "few", "both"], default="both")
    ap.add_argument("--ids", type=int, nargs="+")
    ap.add_argument("--model", default=None, help=f"judge model (default {config.CHAT_MODEL})")
    ap.add_argument("--make-labels", action="store_true", help=f"create {LABELS} to grade by hand")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    run_dir = Path(args.from_run) if args.from_run else latest_evaluate_run()
    records = load_run(run_dir)
    if args.ids:
        records = [r for r in records if r["id"] in args.ids]
    if args.make_labels:
        return make_labels(run_dir, records, args.force)

    model = args.model or config.CHAT_MODEL
    modes = ["zero", "few"] if args.mode == "both" else [args.mode]
    prompts = {m: (Path(config.PROMPTS_DIR) / f"{PROMPTS[m]}.txt").read_text(encoding="utf-8").strip() for m in modes}
    labels = load_labels(run_dir)
    run_cfg = (run_dir / "config.yaml").read_text(encoding="utf-8")
    graded_prompt = next((l.split(":", 1)[1].strip() for l in run_cfg.splitlines()
                          if l.startswith("prompt_version:")), "?")

    settings = config.snapshot()
    settings["judge"] = {"model": model, "modes": modes, "graded_run": run_dir.name,
                         "graded_prompt_version": graded_prompt, "max_retries": MAX_RETRIES}
    log = RunLog("judge", settings, "\n\n=====\n\n".join(f"[{m}]\n{p}" for m, p in prompts.items()),
                 {"graded_run": run_dir.name})
    print(f"Judging {len(records)} answers from {run_dir} (prompt {graded_prompt}) with {model}, modes: {modes}")
    if labels:
        print(f"Hand grades: {LABELS} ({sum(v['correct'] is not None for v in labels.values())} filled)")
    else:
        print(f"No hand grades yet ({LABELS} missing) -> run with --make-labels first to get agreement rates.")

    rows, results = [], {m: [] for m in modes}
    for r in records:
        print(f"\n[{r['id']}] {r['question'][:90]}")
        human = labels.get(r["id"], {})
        row = {"ID": r["id"], "Type": r["type"], "Question": r["question"],
               "Expected answer": r["expected_answer"], "Answer": r["answer"],
               "Human correct": human.get("correct", ""), "Human faithful": human.get("faithful", "")}
        extra = {}
        lang_same = judge_language(r["question"], r["answer"], model)
        row["Judge language OK"] = "-" if lang_same is None else lang_same
        for m in modes:
            t0 = time.perf_counter()
            j, raw, attempts, error = judge(prompts[m], r, model)
            secs = time.perf_counter() - t0
            res = {"id": r["id"], "correct": j.correct if j else None, "faithful": j.faithful if j else None,
                   "reason": j.reason if j else "", "attempts": attempts, "judge_error": error if not j else "",
                   "raw": raw if not j else "", "seconds": round(secs, 1),
                   "human_correct": human.get("correct"), "human_faithful": human.get("faithful"),
                   "language_same": lang_same}
            results[m].append(res)
            extra[m] = res
            row.update({f"{m}: correct": res["correct"] if j else "ERROR", f"{m}: faithful": res["faithful"] if j else "ERROR",
                        f"{m}: reason": res["reason"] or f"judge_error: {error}", f"{m}: attempts": attempts})
            flag = ""
            if j and human.get("correct") is not None and human["correct"] != j.correct:
                flag = f"  <- you said correct={human['correct']}"
            print(f"    {m:>4}: " + (f"correct {j.correct} | faithful {j.faithful}{flag} | {j.reason[:120]}"
                                     if j else f"JUDGE ERROR after {attempts} tries: {error}"))
        rows.append(row)
        log.add(r["question"], r["retrieved"], r["answer"], id=r["id"], type=r["type"],
                expected_answer=r["expected_answer"], judge=extra)

    summary = {"graded_run": run_dir.name, "graded_prompt_version": graded_prompt, "judge_model": model,
               "questions": len(records), "modes": {}}
    for m in modes:
        res = results[m]
        ok = [x for x in res if x["correct"] is not None]
        ag_c = agreement([(x["correct"], x["human_correct"]) for x in ok if x["human_correct"] is not None])
        ag_f = agreement([(x["faithful"], x["human_faithful"]) for x in ok if x["human_faithful"] is not None])
        summary["modes"][m] = {
            "prompt": PROMPTS[m],
            "correct_rate": f"{sum(x['correct'] for x in ok)}/{len(ok)}",
            "faithful_rate": f"{sum(x['faithful'] for x in ok)}/{len(ok)}",
            "language_rate": (f"{sum(x['language_same'] == 1 for x in res)}/"
                              f"{sum(x['language_same'] is not None for x in res)}"),
            "language_wrong_ids": [x["id"] for x in res if x["language_same"] == 0],
            "judge_errors": [x["id"] for x in res if x["correct"] is None],
            "retried_ids": [x["id"] for x in res if x["attempts"] > 1],
            "agreement_correct": None if ag_c[2] is None else f"{ag_c[0]}/{ag_c[1]} = {ag_c[2]:.0%}",
            "agreement_faithful": None if ag_f[2] is None else f"{ag_f[0]}/{ag_f[1]} = {ag_f[2]:.0%}",
            "disagree_correct_ids": [x["id"] for x in ok if x["human_correct"] is not None
                                     and x["human_correct"] != x["correct"]],
            "disagree_faithful_ids": [x["id"] for x in ok if x["human_faithful"] is not None
                                      and x["human_faithful"] != x["faithful"]],
            "avg_seconds": round(sum(x["seconds"] for x in res) / len(res), 1) if res else None,
        }
    log.write_json("summary.json", summary)

    out = Path(config.RESULTS_DIR) / f"results_judge_{run_dir.name}.csv"
    out.parent.mkdir(exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    shutil.copy(out, log.dir / out.name)

    print("\n================ JUDGE SUMMARY ================")
    print(f"Graded run    : {run_dir.name} (prompt {graded_prompt}), judge model {model}")
    for m, s in summary["modes"].items():
        print(f"\n[{m}-shot]  prompts/{s['prompt']}.txt")
        print(f"  correct          : {s['correct_rate']}")
        print(f"  faithful         : {s['faithful_rate']}")
        print(f"  judge errors     : {s['judge_errors'] or 'none'}   (retried: {s['retried_ids'] or 'none'})")
        print(f"  agree with you   : correct {s['agreement_correct'] or '- (no hand grades)'}"
              f" | faithful {s['agreement_faithful'] or '-'}")
        print(f"  disagree (correct): {s['disagree_correct_ids'] or 'none'}")
        print(f"  avg time / answer: {s['avg_seconds']} s")
    print(f"\nSaved: {out}  and  {log.dir}/")


if __name__ == "__main__":
    main()
