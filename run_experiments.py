"""Run evaluate.py for all 5 settings in the README and fill the results table automatically.

Usage:  python run_experiments.py
Needs Ollama running (same as evaluate.py). Takes a while: each new chunk size builds its own index.
Writes results/results_cs<size>_ov<overlap>_k<k>.csv for each setting and updates the table in README.md.
"""
import csv
import re
import subprocess
import sys
from pathlib import Path

import config

# (chunk_size, overlap, top_k, note) - same order as the table in README.md
SETTINGS = [
    (500, 50, 4, "Cấu hình mặc định"),
    (300, 30, 4, ""),
    (1000, 100, 4, ""),
    (500, 50, 2, ""),
    (500, 50, 8, ""),
]


def summarize(path):
    rows = list(csv.DictReader(open(path, encoding="utf-8-sig")))
    retr = [r for r in rows if r["Retrieval OK"] != "-"]
    return {
        "retr": f"{sum(r['Retrieval OK'] == 'Yes' for r in retr)}/{len(retr)}",
        "ans": f"{sum(r['Answer OK (auto)'] == 'Yes' for r in rows)}/{len(rows)}",
        "r_err": sum(r["Error type (auto)"] == "Retrieval" for r in rows),
        "g_err": sum(r["Error type (auto)"] == "Generation" for r in rows),
        "wrong": [r["ID"] for r in rows if r["Answer OK (auto)"] != "Yes"],
    }


def main():
    lines = []
    for size, overlap, k, note in SETTINGS:
        print(f"\n######## chunk_size={size} overlap={overlap} top_k={k} ########")
        subprocess.run([sys.executable, "evaluate.py", "--chunk-size", str(size),
                        "--overlap", str(overlap), "--top-k", str(k)], check=True)
        s = summarize(Path(config.RESULTS_DIR) / f"results_cs{size}_ov{overlap}_k{k}.csv")
        detail = f"Lỗi truy xuất: {s['r_err']}, lỗi sinh: {s['g_err']}"
        if s["wrong"]:
            detail += f" (câu sai: {', '.join(s['wrong'])})"
        note = f"{note}. {detail}" if note else detail
        lines.append(f"| {size} / {overlap} | {k} | {s['retr']} | {s['ans']} | {note} |")

    readme = Path("README.md")
    text = readme.read_text(encoding="utf-8")
    header = "|---|---|---|---|---|\n"
    start = text.index(header) + len(header) if header in text else None
    if start is None:
        sys.exit("Could not find the results table in README.md")
    end = text.index("\n\n", start)
    readme.write_text(text[:start] + "\n".join(lines) + text[end:], encoding="utf-8")

    print("\n================ README table ================")
    print("\n".join(lines))
    print("\nREADME.md updated. Read the CSV files to check the auto-grading, then write the 'Nhận xét'.")


if __name__ == "__main__":
    main()
