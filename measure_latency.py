"""Where does the time of one question go? Ask the running API 5 questions and show the seconds per step.

Usage:  uvicorn api:app --port 8001      (window 1)
        python measure_latency.py        (window 2; --readme also puts the table into README.md)

One extra question is asked first and not counted: with it Ollama loads the models into memory, which happens once
and would hide the normal speed. The steps are measured by the API itself (`steps` in the `done` event).
p50 = the middle value: half of the questions are faster. With 5 questions a p95 would only be the slowest one, so
the slowest is shown as what it is.
Outputs: results/latency.csv (every question) and results/latency.md (the table)
"""
import argparse
import csv
import json
import os
import re
import statistics
from datetime import date
from pathlib import Path

import httpx

import config

API_URL = os.environ.get("API_URL", "http://localhost:8001").rstrip("/")
WARM_UP = "What is the refund policy?"
QUESTIONS = [
    "How many weeks of FMLA leave can an eligible employee take in a 12-month period?",
    "Một subnet /26 có bao nhiêu host sử dụng được?",
    "What does it mean when the red light on the AquaPure X200 is flashing?",
    "Trong báo cáo về chỉnh sửa bố cục tài liệu Word, văn bản thuộc profile party dùng cỡ chữ và giãn dòng bao nhiêu?",
    "What is the name of the CEO of Northwind Coffee Co.?",
]
STEPS = [("embed_s", "Embedding câu hỏi (bge-m3)"), ("search_s", "Tìm kiếm trong Chroma"), ("rerank_s", "Rerank"),
         ("generation_s", "LLM viết câu trả lời"), ("first_token_s", "**Tới chữ đầu tiên** (tính từ lúc gửi)"),
         ("seconds", "**Tổng**")]
START, END = "<!-- latency:start -->", "<!-- latency:end -->"


def ask(question):
    with httpx.stream("POST", f"{API_URL}/ask/stream", json={"question": question}, timeout=600) as r:
        text = "".join(r.iter_text())
        if r.is_error:
            raise SystemExit(f"API error {r.status_code}: {text}")
    event, data = text.strip().split("\n\n")[-1].split("\n")
    if event != "event: done":
        raise SystemExit(f"No answer to {question!r}: {data}")
    done = json.loads(data.removeprefix("data: "))
    return {"question": question, "seconds": done["seconds"], **done["steps"]}


def table(rows):
    lines = ["| Bước | p50 (giây) | Chậm nhất (giây) |", "|---|---|---|"]
    for key, label in STEPS:
        values = [r[key] for r in rows if key in r]
        lines.append(f"| {label} | {statistics.median(values):.2f} | {max(values):.2f} |" if values else f"| {label} | tắt | tắt |")
    share = 100 * sum(r["generation_s"] for r in rows) / sum(r["seconds"] for r in rows)
    return "\n".join(lines + ["", f"Đo ngày {date.today():%d/%m/%Y} trên {len(rows)} câu, {config.CHAT_MODEL}, top_k {config.TOP_K}, prompt "
                              f"{config.PROMPT_VERSION}; không tính câu đầu tiên. LLM chiếm {share:.0f}% tổng thời gian."])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--readme", action="store_true", help=f"replace the text between {START} and {END} in README.md")
    args = ap.parse_args()
    try:
        first = ask(WARM_UP)
        print(f"warm-up (not counted): {first['seconds']:.1f} s")
        rows = []
        for q in QUESTIONS:
            rows.append(ask(q))
            print(f"{rows[-1]['seconds']:6.1f} s  {q}")
    except httpx.HTTPError as e:
        raise SystemExit(f"Can't reach the API at {API_URL} ({e}). Run: uvicorn api:app --port 8001")

    out = Path(config.RESULTS_DIR)
    fields = ["question"] + [k for k, _ in STEPS] + ["retrieval_s"]
    with open(out / "latency.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fields)
        w.writeheader()
        w.writerows(rows)
    text = table(rows)
    (out / "latency.md").write_text(text + "\n", encoding="utf-8")
    print("\n" + text)
    if args.readme:
        path = Path("README.md")
        readme = path.read_text(encoding="utf-8")
        new, n = re.subn(f"{re.escape(START)}.*?{re.escape(END)}", lambda m: f"{START}\n{text}\n{END}", readme, flags=re.S)
        if n != 1:
            raise SystemExit(f"README.md must contain {START} and {END} once")
        path.write_text(new, encoding="utf-8")
        print("\nREADME.md updated")


if __name__ == "__main__":
    main()
