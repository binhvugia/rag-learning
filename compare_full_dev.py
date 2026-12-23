"""Week 4, day 1 — compare the full 21-question dev runs question by question.

  a = full_baseline            prompt v2
  b = full_guard_v5            prompt v5 + language guard
  c = full_combined            b + rerank
  d = full_guard_v5_decompose2 b + decompose_v2
  (full_v5 = prompt v5 alone, extra)

Usage:  python compare_full_dev.py        (after run_experiments.py; no Ollama needed)

Reads results/experiments_answer.csv (all runs of these experiments, not only the last one), the logs in runs/ and
results/results_judge_*.csv. An answer is graded by:
  1. results/hand_grades_week4.csv, if this answer (same question, same text) was graded by hand
  2. otherwise the keyword check and the LLM judge, when they agree
  3. otherwise "?": they disagree. These answers are listed at the end, ready to be added to the csv.
Hand grades are about the content only. The language is a separate check (query.language_ok), and "usable" = correct
AND in the language of the question. Output: results/full_dev_compare.md
"""
import csv
import json
from pathlib import Path

import config

CONFIGS = [("a", "full_baseline"), ("v5", "full_v5"), ("b", "full_guard_v5"), ("c", "full_combined"),
           ("d", "full_guard_v5_decompose2")]
PAIRS = [("a", "b"), ("a", "c"), ("b", "c"), ("b", "d")]  # (compared with, configuration)
HAND = Path(config.RESULTS_DIR) / "hand_grades_week4.csv"
OUT = Path(config.RESULTS_DIR) / "full_dev_compare.md"
MARK = {(True, True): "✓", (True, False): "✓ (sai ngôn ngữ)", (False, True): "✗", (False, False): "✗ (sai ngôn ngữ)"}


def read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def grade(qid, answer, keyword, judge, hand):
    """True / False, or None when the keyword check and the judge disagree and nobody graded the answer."""
    if (qid, answer.strip()) in hand:
        return hand[(qid, answer.strip())]
    return keyword if keyword == judge else None


def load_repeat(eval_run, hand):
    """question id -> graded answer, for one evaluate.py run."""
    judge = {int(r["ID"]): r["zero: correct"] == "1" for r in read_csv(Path(config.RESULTS_DIR) / f"results_judge_{eval_run}.csv")}
    out = {}
    for line in (Path(config.RUNS_DIR) / eval_run / "log.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        out[r["id"]] = {"type": r["type"], "question": r["question"], "expected": r["expected_answer"], "answer": r["answer"],
                        "keyword": r["answer_ok"], "judge": judge[r["id"]], "language": r["language_ok"],
                        "seconds": r["seconds"], "chunks": [h["chunk_id"] for h in r["retrieved"]],
                        "correct": grade(r["id"], r["answer"], r["answer_ok"], judge[r["id"]], hand)}
    return out


def usable(q):
    return None if q["correct"] is None else q["correct"] and q["language"]


def ids(items):
    return ", ".join(str(i) for i in items) or "-"


def main():
    hand = {(int(r["id"]), r["answer"].strip()): r["hand_correct"] == "1" for r in read_csv(HAND)}
    rows = [r for r in read_csv(Path(config.RESULTS_DIR) / "experiments_answer.csv") if r["name"].startswith("full_")]
    runs, info = {}, {}
    for key, name in CONFIGS:
        mine = [r for r in rows if r["name"] == name]
        if not mine:
            continue
        info[key] = mine[-1]
        runs[key] = [load_repeat(rep["eval_run"], hand) for r in mine
                     for rep in json.loads((Path(r["run_dir"]) / "summary.json").read_text(encoding="utf-8"))["repeats"]]
    if not runs:
        raise SystemExit("No full_* experiment in results/experiments_answer.csv yet.")

    names = dict(CONFIGS)
    L = ["# So sánh các cấu hình trên đủ 21 câu dev", "",
         "Tạo bởi `compare_full_dev.py`. **Đúng** = chấm tay nếu có (`results/hand_grades_week4.csv`), không thì từ khoá và "
         "giám khảo cùng kết luận. **Dùng được** = đúng và đúng ngôn ngữ câu hỏi. Một câu = 0.048. "
         "Nhiều lần chạy thì ghi từng lần, cách nhau bằng dấu `/`.", "",
         "| | Cấu hình | Từ khoá | Giám khảo | Đúng | Dùng được | Ngôn ngữ (code) | Ngôn ngữ (LLM) | hit@1 | MRR | recall@4 | s/câu | Chưa chấm |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    total = lambda reps, f: " / ".join(str(sum(bool(f(q)) for q in rep.values())) for rep in reps)
    for key, reps in runs.items():
        r = info[key]
        secs = " / ".join(f"{sum(q['seconds'] for q in rep.values()) / len(rep):.1f}" for rep in reps)
        L.append(f"| {key} | {names[key]} | {total(reps, lambda q: q['keyword'])} | {total(reps, lambda q: q['judge'])} | "
                 f"**{total(reps, lambda q: q['correct'])}** | **{total(reps, usable)}** | {total(reps, lambda q: q['language'])} | "
                 f"{r['judge_language_ok'] or '-'} | {r['hit@1']} | {r['mrr']} | {r['recall@k']} | {secs} | "
                 f"{ids(i for i, q in reps[-1].items() if q['correct'] is None)} |")

    L += ["", "## Câu được cứu và câu bị hỏng (lần chạy cuối, theo \"dùng được\")", "",
          "| So sánh | Cứu | Hỏng | Chênh | direct (12) | not_in_docs (3) |", "|---|---|---|---|---|---|"]
    for base, new in PAIRS:
        if base not in runs or new not in runs:
            continue
        x, y = runs[base][-1], runs[new][-1]
        fixed = [i for i in y if usable(y[i]) and usable(x[i]) is False]  # None = not graded yet: in neither list
        broken = [i for i in y if usable(x[i]) and usable(y[i]) is False]
        count = lambda run, t: sum(bool(usable(q)) for q in run.values() if q["type"] == t)
        L.append(f"| {new} so với {base} | {ids(fixed)} | {ids(broken)} | {len(fixed) - len(broken):+d} | "
                 f"{count(x, 'direct')} → {count(y, 'direct')} | {count(x, 'not_in_docs')} → {count(y, 'not_in_docs')} |")

    L += ["", "## Hai lần chạy có giống nhau không", ""]
    for key, reps in runs.items():
        if len(reps) < 2:
            L.append(f"- **{key}**: mới chạy 1 lần.")
            continue
        text = [i for i in reps[0] if len({rep[i]["answer"] for rep in reps}) > 1]
        chunks = [i for i in reps[0] if len({tuple(rep[i]["chunks"]) for rep in reps}) > 1]
        judged = [i for i in reps[0] if len({rep[i]["judge"] for rep in reps}) > 1]
        L.append(f"- **{key}**: {len(reps)} lần; câu trả lời khác chữ: {ids(text)}; chunk khác: {ids(chunks)}; giám khảo đổi ý: {ids(judged)}.")

    keys = list(runs)
    L += ["", "## Từng câu (lần chạy cuối)", "", "| Câu | Loại | " + " | ".join(keys) + " |", "|---|---|" + "---|" * len(keys)]
    for i, q in runs[keys[0]][-1].items():
        cells = ["? (chưa chấm)" if runs[k][-1][i]["correct"] is None else MARK[(runs[k][-1][i]["correct"], runs[k][-1][i]["language"])]
                 for k in keys]
        L.append(f"| {i} | {q['type']} | " + " | ".join(cells) + " |")

    todo = {}
    for key, reps in runs.items():
        for rep in reps:
            for i, q in rep.items():
                if q["correct"] is None:
                    todo.setdefault((i, q["answer"].strip()), (q, []))[1].append(key)
    if todo:
        L += ["", "## Cần chấm tay: từ khoá và giám khảo khác nhau", "",
              "Thêm một dòng cho mỗi câu vào `results/hand_grades_week4.csv` rồi chạy lại.", ""]
        for (i, answer), (q, where) in todo.items():
            L += [f"- **Câu {i}** ({ids(dict.fromkeys(where))}), từ khoá {int(q['keyword'])}, giám khảo {int(q['judge'])}. Đáp án: {q['expected']}",
                  f"  - Trả lời: {' '.join(answer.split())}"]
    OUT.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))
    print(f"\nSaved: {OUT}")


if __name__ == "__main__":
    main()
