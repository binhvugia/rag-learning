"""Check how far run_experiments.py / evaluate.py have got, while they are running.

Usage (in a SECOND PowerShell window, inside the project folder):
  python check_progress.py

Only reads files (eval_db/chroma.sqlite3 in read-only mode and runs/), so it is safe to run
at any time and does not slow down or disturb the running job.
"""
import json
import re
import sqlite3
from pathlib import Path

import config
from ingest import CHUNKERS, chunk_text, clean, doc_files, load_docx

from pypdf import PdfReader

INDEX_FORMAT = "chunk_id-v2"  # same value as evaluate.py


def expected_chunks(size, overlap):
    """How many chunks evaluate.py will create for this size (counted the same way as ingest.py)."""
    n = 0
    for f in doc_files():
        if f.suffix.lower() == ".pdf":
            texts = [clean(page.extract_text() or "") for page in PdfReader(f).pages]
        elif f.suffix.lower() == ".docx":
            how = config.DOCX_CHUNKER
            n += sum(len(CHUNKERS[how](s["lines"] if how == "recursive" else s["text"], size, overlap)) for s in load_docx(f))
            continue
        else:
            continue
        n += sum(len(chunk_text(text, size, overlap)) for text in texts)
    return n


def main():
    db = Path("eval_db/chroma.sqlite3")
    print("== Index trong eval_db/")
    if not db.exists():
        print("   chưa có index nào")
    else:
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=5)
        for cid, name in con.execute("select id, name from collections order by name"):
            meta = dict(con.execute("select key, coalesce(str_value, int_value) from collection_metadata "
                                    "where collection_id = ?", (cid,)).fetchall())
            done = con.execute("select count(*) from embeddings where segment_id in "
                               "(select id from segments where collection = ? and scope = 'METADATA')", (cid,)).fetchone()[0]
            m = re.match(r"cs(\d+)-ov(\d+)-", name)
            if meta.get("format") != INDEX_FORMAT:
                print(f"   {name:22} index cũ ({done} chunk) -> sẽ được build lại khi tới lượt")
            elif m:
                total = expected_chunks(int(m.group(1)), int(m.group(2)))
                print(f"   {name:22} {done:5} / {total} chunk ({done * 100 // max(total, 1)}%)")

    print("\n== Lần chạy evaluate mới nhất trong runs/")
    runs = sorted(d for d in Path(config.RUNS_DIR).glob("*") if (d / "config.yaml").exists()) if Path(config.RUNS_DIR).exists() else []
    if not runs:
        print("   chưa có")
        return
    last = runs[-1]
    cfg = (last / "config.yaml").read_text(encoding="utf-8")
    kind = re.search(r"kind: (\w+)", cfg)
    answered = sum(1 for _ in open(last / "log.jsonl", encoding="utf-8")) if (last / "log.jsonl").exists() else 0
    total_q = len(json.loads(Path("questions.json").read_text(encoding="utf-8")))
    size = re.search(r"^chunk_size: (\d+)", cfg, re.M).group(1)
    k = re.search(r"^top_k: (\d+)", cfg, re.M).group(1)
    print(f"   {last.name}  ({kind.group(1) if kind else '?'}, chunk_size={size}, top_k={k}): "
          f"{answered} / {total_q} câu hỏi đã trả lời" + ("  -> xong" if (last / "summary.json").exists() else ""))


if __name__ == "__main__":
    main()
