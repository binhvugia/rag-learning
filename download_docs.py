"""Download the public PDF / Word files listed in docs_sources.yaml into docs/.

Usage:
  python download_docs.py            # download what is missing
  python download_docs.py --force    # download everything again
  python download_docs.py --list     # only show the list and what is already in docs/

Only public documents are listed (no customer data). After downloading, re-index:
  python ingest.py && python embed_store.py
"""
import argparse
import sys
import urllib.error
import urllib.request
from pathlib import Path

import yaml
from docx import Document
from pypdf import PdfReader

import config

SOURCES = Path("docs_sources.yaml")


MAGIC = {".pdf": b"%PDF", ".docx": b"PK"}  # first bytes of a real file; a block page starts with "<html"


def size_label(path):
    """'12 pages' for a PDF; a .docx has no fixed pages, so count its paragraphs and tables."""
    try:
        if path.suffix.lower() == ".docx":
            doc = Document(str(path))
            return f"{len(doc.paragraphs)} paragraphs, {len(doc.tables)} tables"
        return f"{len(PdfReader(path).pages)} pages"
    except Exception:
        return "? pages"


def download(url, dest):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (rag-learning; public PDFs for study)"})
    with urllib.request.urlopen(req, timeout=120) as resp:  # follows redirects
        data = resp.read()
    if not data.startswith(MAGIC[dest.suffix.lower()]):
        raise ValueError(f"the server did not return a {dest.suffix} file (maybe a web page or a block page)")
    tmp = dest.with_suffix(".part")
    tmp.write_bytes(data)
    tmp.replace(dest)
    return len(data)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # Vietnamese topics print fine in any Windows console

    docs =yaml.safe_load(SOURCES.read_text(encoding="utf-8"))["documents"]
    out_dir = Path(config.DOCS_DIR)
    out_dir.mkdir(exist_ok=True)

    failed = []
    for d in docs:
        dest = out_dir / d["file"]
        label = f"{d['file']:<42} [{d['lang']}] {d['topic']}"
        if args.list or "url" not in d or (dest.exists() and not args.force):
            state = f"OK, {size_label(dest)}" if dest.exists() else "MISSING"
            print(f"  {label:<75} {state}")
            continue
        try:
            size = download(d["url"], dest)
            print(f"  {label:<75} downloaded {size / 1024:.0f} KB, {size_label(dest)}")
        except (urllib.error.URLError, ValueError, TimeoutError) as e:
            failed.append(d)
            print(f"  {label:<75} FAILED: {e}")

    have = [d for d in docs if (out_dir / d["file"]).exists()]
    print(f"\n{len(have)}/{len(docs)} documents in {out_dir}/")
    if failed:
        print("Download these by hand (open the link in a browser, save into docs/ with the file name shown).")
        print("HTTP 403 = the site blocks scripts but allows browsers; HTTP 404 = the link moved, tell the maintainer.")
        for d in failed:
            print(f"  {d['file']}  <-  {d['url']}")
        sys.exit(1)
    if not args.list:
        print("Next: python ingest.py && python embed_store.py")


if __name__ == "__main__":
    main()
