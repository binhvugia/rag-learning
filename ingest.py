"""Step 2 — read PDFs and images, split into overlapping chunks, keep metadata.

Text PDFs are read with pypdf. Pages with (almost) no text are scanned pages, so they go
through OCR (ocr.py), and so do image files (.jpg, .png, ...) placed in docs/.

Usage:  python ingest.py
Output: chunks.jsonl  (one JSON record per chunk: id, text, source, page, chunk, ocr)
"""
import json
import re
import sys
from pathlib import Path

from pypdf import PdfReader

import config
import ocr


def clean(text):
    """Collapse the messy whitespace/newlines that PDF extraction produces."""
    return re.sub(r"\s+", " ", text).strip()


def chunk_text(text, size=config.CHUNK_SIZE, overlap=config.CHUNK_OVERLAP):
    """Fixed-size character chunks; each one repeats the last `overlap` chars of the previous."""
    if overlap >= size:
        raise ValueError("CHUNK_OVERLAP must be smaller than CHUNK_SIZE")
    step = size - overlap
    chunks = []
    for start in range(0, len(text), step):
        piece = text[start:start + size].strip()
        if piece:
            chunks.append(piece)
        if start + size >= len(text):
            break
    return chunks


def load_pages(docs_dir=config.DOCS_DIR):
    """Yield {source, page, text, ocr, conf} for every page of every PDF / image in docs_dir."""
    files = sorted(p for p in Path(docs_dir).iterdir()
                   if p.suffix.lower() == ".pdf" or p.suffix.lower() in config.IMAGE_EXTS)
    for f in files:
        if f.suffix.lower() == ".pdf":
            for page_no, page in enumerate(PdfReader(f).pages, start=1):
                text, used_ocr, conf = clean(page.extract_text() or ""), False, None
                if config.OCR_ENABLED and len(text) < config.OCR_MIN_CHARS:
                    print(f"  OCR {f.name} page {page_no} ...")
                    ocr_text, conf = ocr.ocr_pdf_page(page)
                    if clean(ocr_text):
                        text, used_ocr = clean(ocr_text), True
                yield {"source": f.name, "page": page_no, "text": text, "ocr": used_ocr, "conf": conf}
        elif config.OCR_ENABLED:
            print(f"  OCR {f.name} ...")
            text, conf = ocr.ocr_image_file(f)
            yield {"source": f.name, "page": 1, "text": clean(text), "ocr": True, "conf": conf}


def main():
    if not any(p.suffix.lower() == ".pdf" or p.suffix.lower() in config.IMAGE_EXTS
               for p in Path(config.DOCS_DIR).glob("*")):
        sys.exit(f"No PDFs or images found in ./{config.DOCS_DIR}/. Add 3-5 public PDFs first.")

    stats = {}  # source -> [pages, chunks, ocr_pages]
    with open(config.CHUNKS_FILE, "w", encoding="utf-8") as out:
        for pg in load_pages():
            s = stats.setdefault(pg["source"], [0, 0, 0])
            s[0] += 1
            s[2] += pg["ocr"]
            # Chunk page by page so every chunk keeps an exact page number.
            for i, chunk in enumerate(chunk_text(pg["text"])):
                record = {
                    "id": f"{Path(pg['source']).stem}-p{pg['page']}-c{i}",
                    "text": chunk,
                    "source": pg["source"],
                    "page": pg["page"],
                    "chunk": i,
                    "ocr": pg["ocr"],
                }
                out.write(json.dumps(record, ensure_ascii=False) + "\n")
                s[1] += 1

    total = 0
    for source, (pages, chunks, ocr_pages) in stats.items():
        note = f"  ({ocr_pages} page(s) read with OCR)" if ocr_pages else ""
        if chunks == 0:
            note = "  <-- no text found" + ("" if config.OCR_ENABLED else " (scanned? set OCR_ENABLED = True)")
        print(f"{source}: {pages} pages -> {chunks} chunks{note}")
        total += chunks

    print(f"\nWrote {total} chunks to {config.CHUNKS_FILE}")


if __name__ == "__main__":
    main()
