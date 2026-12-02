"""Step 2 — read PDFs with pypdf, split into overlapping chunks, keep metadata.

Usage:  python ingest.py
Output: chunks.jsonl  (one JSON record per chunk: id, text, source, page, chunk)
"""
import json
import re
import sys
from pathlib import Path

from pypdf import PdfReader

import config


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


def main():
    pdfs = sorted(Path(config.DOCS_DIR).glob("*.pdf"))
    if not pdfs:
        sys.exit(f"No PDFs found in ./{config.DOCS_DIR}/. Add 3-5 public PDFs first.")

    total = 0
    with open(config.CHUNKS_FILE, "w", encoding="utf-8") as out:
        for pdf in pdfs:
            reader = PdfReader(pdf)
            doc_chunks = 0
            # Chunk page by page so every chunk keeps an exact page number.
            for page_no, page in enumerate(reader.pages, start=1):
                text = clean(page.extract_text() or "")
                for i, chunk in enumerate(chunk_text(text)):
                    record = {
                        "id": f"{pdf.stem}-p{page_no}-c{i}",
                        "text": chunk,
                        "source": pdf.name,
                        "page": page_no,
                        "chunk": i,
                    }
                    out.write(json.dumps(record, ensure_ascii=False) + "\n")
                    doc_chunks += 1
            note = "  <-- no text found (scanned PDF? needs OCR)" if doc_chunks == 0 else ""
            print(f"{pdf.name}: {len(reader.pages)} pages -> {doc_chunks} chunks{note}")
            total += doc_chunks

    print(f"\nWrote {total} chunks to {config.CHUNKS_FILE}")


if __name__ == "__main__":
    main()
