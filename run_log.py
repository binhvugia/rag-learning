"""Save every run to runs/<time>/ so runs can be compared and reproduced later.

One folder per run (one query.py session or one evaluate.py run):
  runs/2026-12-07_10-15-30/
    config.yaml   the settings actually used (config.yaml + command-line overrides) and index info
    prompt.txt    the exact system prompt sent to the LLM
    log.jsonl     one JSON line per question: question, retrieved chunks (chunk_id, source,
                  page (or section), distance, score, text), answer, time taken (+ grading for evaluate.py)
    summary.json  evaluate.py only: the totals
"""
import json
import sys
from datetime import datetime
from pathlib import Path

import yaml

import config


class RunLog:
    def __init__(self, kind, settings, prompt, index_info=None):
        self.started = datetime.now()
        self.snapshot = dict(settings)
        self.snapshot["run"] = {
            "kind": kind,
            "started_at": self.started.isoformat(timespec="seconds"),
            "command": " ".join([Path(sys.argv[0]).name] + sys.argv[1:]),
            "index": index_info or {},
        }
        self.prompt = prompt
        self.dir = None  # created on the first question, so quitting at once leaves no empty folder
        self.count = 0

    def _open(self):
        if self.dir:
            return
        base = Path(config.RUNS_DIR)
        base.mkdir(parents=True, exist_ok=True)
        stamp = self.started.strftime("%Y-%m-%d_%H-%M-%S")  # no ':' so it works on Windows
        self.dir, n = base / stamp, 2
        while self.dir.exists():  # two runs in the same second
            self.dir, n = base / f"{stamp}_{n}", n + 1
        self.dir.mkdir()
        with open(self.dir / "config.yaml", "w", encoding="utf-8") as f:
            yaml.safe_dump(self.snapshot, f, allow_unicode=True, sort_keys=False)
        (self.dir / "prompt.txt").write_text(self.prompt + "\n", encoding="utf-8")
        self.log_file = self.dir / "log.jsonl"

    def add(self, question, hits, answer, seconds=None, **extra):
        """Append one question. `hits` is the list returned by query.retrieve()."""
        self._open()
        self.count += 1
        record = {
            "n": self.count,
            "time": datetime.now().isoformat(timespec="seconds"),
            "question": question,
            "retrieved": [{
                "rank": rank,
                "chunk_id": h["chunk_id"],
                "source": h["source"],
                "page": h.get("page"),  # None for .docx, which has "section" instead
                **({"section": h["section"]} if "section" in h else {}),
                "distance": round(h["distance"], 4),  # cosine distance from Chroma: smaller = closer
                "score": round(1 - h["distance"], 4),  # cosine similarity = 1 - distance: larger = closer
                "ocr": h.get("ocr", False),
                "text": h["text"],
            } for rank, h in enumerate(hits, start=1)],
            "answer": answer,
            **({"seconds": round(seconds, 2)} if seconds is not None else {}),
            **extra,
        }
        with open(self.log_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

    def write_json(self, name, data):
        self._open()
        with open(self.dir / name, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
