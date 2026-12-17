"""Step 2 — read PDFs and images, split into overlapping chunks, give every chunk a stable id.

Text PDFs are read with pypdf. Pages with (almost) no text are scanned pages, so they go
through OCR (ocr.py), and so do image files (.jpg, .png, ...) placed in docs/.

Usage:  python ingest.py
Output: chunks.jsonl  (one JSON record per chunk: chunk_id, text, source, page, chunk, ocr)
"""
import hashlib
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
        raise ValueError("overlap must be smaller than chunk_size")
    step = size - overlap
    chunks = []
    for start in range(0, len(text), step):
        piece = text[start:start + size].strip()
        if piece:
            chunks.append(piece)
        if start + size >= len(text):
            break
    return chunks


# Separators for chunk_recursive (regular expressions), strongest first. In text from pypdf a single line
# break is usually just where the PDF line wrapped, not the end of an idea, so sentence ends come before it.
SEPARATORS = [
    r"\n\s*\n",          # empty line = paragraph (rare in pypdf output, common in OCR text)
    r"(?<=[.!?…])\s+",    # end of sentence: . ! ? followed by a space or a line break
    r"\n",                # line break
    r"(?<=[;:])\s+",      # end of a clause
    r"(?<=,)\s+",         # comma
    r"\s+",               # between words
    "",                   # nothing left: cut in the middle of a word
]


def keep_lines(text):
    """Like clean(), but keep line breaks, so chunk_recursive can see paragraphs and lines."""
    text = re.sub(r"[^\S\n]+", " ", text)          # spaces / tabs -> one space, newlines stay
    text = re.sub(r" *\n *", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _split(text, size, separators):
    """Cut text into pieces of at most `size` chars at the strongest separator found in it.
    A piece that is still too long is cut again with the next (weaker) separator.
    The separator stays at the end of the piece before it, so "".join(pieces) == text."""
    if len(text) <= size:
        return [text]
    sep = next(s for s in separators if s == "" or re.search(s, text))
    weaker = separators[separators.index(sep) + 1:]
    if sep == "":
        return [text[i:i + size] for i in range(0, len(text), size)]
    bits = re.split(f"({sep})", text)                 # [part, sep, part, sep, ..., part]
    parts = [bits[i] + (bits[i + 1] if i + 1 < len(bits) else "") for i in range(0, len(bits), 2)]
    pieces = []
    for part in parts:
        if part:
            pieces.extend([part] if len(part) <= size else _split(part, size, weaker))
    return pieces


def chunk_recursive(text, size=config.CHUNK_SIZE, overlap=config.CHUNK_OVERLAP, separators=SEPARATORS):
    """Chunks of at most `size` chars that end at a paragraph / line / sentence / word boundary
    whenever possible (same idea as LangChain's RecursiveCharacterTextSplitter).

    1. _split() cuts the text into small pieces at the strongest boundary available.
    2. Pieces are glued together until the next one would make the chunk longer than `size`.
    3. The next chunk starts with the last ~`overlap` chars of the previous one, cut at a word
       boundary (so the overlap never starts in the middle of a word).
    `text` should keep its line breaks (keep_lines()); each finished chunk is cleaned with clean()."""
    if overlap >= size:
        raise ValueError("overlap must be smaller than chunk_size")
    chunks, cur = [], ""
    for piece in _split(text, size, separators):
        if cur and len(cur) + len(piece) > size:
            chunks.append(cur)
            tail = cur[-overlap:] if overlap else ""
            if " " in tail and not cur[-overlap - 1:-overlap].isspace():
                tail = tail[tail.index(" ") + 1:]  # drop the cut word at the start of the overlap
            cur = tail if len(tail) + len(piece) <= size else ""
        cur += piece
    if cur.strip():
        chunks.append(cur)
    return [c for c in (clean(c) for c in chunks) if c]


CHUNKERS = {"fixed": chunk_text, "recursive": chunk_recursive}


def chunk_id(source, page, n):
    """Stable id: <file name without extension>_p<page>_c<n>, e.g. northwind_employee_handbook_p2_c3.

    n is the chunk's position inside its page, starting at 0. The id depends only on the file name,
    the page and the position, so indexing the same files again gives the same ids (as long as
    chunk_size / overlap stay the same). Spaces in file names become '-' so the id has no spaces."""
    stem = re.sub(r"\s+", "-", Path(source).stem.strip())
    return f"{stem}_p{page}_c{n}"


def doc_files(docs_dir=config.DOCS_DIR):
    return sorted(p for p in Path(docs_dir).iterdir()
                  if p.suffix.lower() == ".pdf" or p.suffix.lower() in config.IMAGE_EXTS)


def docs_fingerprint(docs_dir=config.DOCS_DIR):
    """Hash of every PDF / image in docs/ (name + content) and the OCR settings.
    If any file is added, removed or changed, the fingerprint changes and the index must be rebuilt."""
    h = hashlib.sha256()
    for f in doc_files(docs_dir):
        h.update(f.name.encode("utf-8"))
        h.update(hashlib.sha256(f.read_bytes()).digest())
    h.update(f"{config.OCR_ENABLED}|{config.OCR_ENGINE}|{config.OCR_MIN_CHARS}".encode("utf-8"))
    return h.hexdigest()


def load_pages(docs_dir=config.DOCS_DIR):
    """Yield {source, page, text, lines, ocr, conf} for every page of every PDF / image in docs_dir.
    text = whitespace collapsed (for chunk_text); lines = same text with line breaks kept (for chunk_recursive)."""
    for f in doc_files(docs_dir):
        if f.suffix.lower() == ".pdf":
            for page_no, page in enumerate(PdfReader(f).pages, start=1):
                raw = page.extract_text() or ""
                text, used_ocr, conf = clean(raw), False, None
                if config.OCR_ENABLED and len(text) < config.OCR_MIN_CHARS:
                    print(f"  OCR {f.name} page {page_no} ...")
                    ocr_text, conf = ocr.ocr_pdf_page(page)
                    if clean(ocr_text):
                        raw, text, used_ocr = ocr_text, clean(ocr_text), True
                yield {"source": f.name, "page": page_no, "text": text, "lines": keep_lines(raw),
                       "ocr": used_ocr, "conf": conf}
        elif config.OCR_ENABLED:
            print(f"  OCR {f.name} ...")
            text, conf = ocr.ocr_image_file(f)
            yield {"source": f.name, "page": 1, "text": clean(text), "lines": keep_lines(text), "ocr": True, "conf": conf}


def build_records(size=config.CHUNK_SIZE, overlap=config.CHUNK_OVERLAP, docs_dir=config.DOCS_DIR, stats=None,
                  chunker=config.CHUNKER):
    """Read every page, chunk it page by page (so each chunk keeps an exact page number)
    and return the list of chunk records. Used by ingest.py and evaluate.py.
    chunker: "fixed" (chunk_text, cut every size-overlap chars) or "recursive" (chunk_recursive).
    If `stats` is a dict, fill it with source -> [pages, chunks, ocr_pages]."""
    if chunker not in CHUNKERS:
        sys.exit(f"Unknown chunker '{chunker}'. Use one of: {', '.join(CHUNKERS)}")
    records, owner = [], {}
    for pg in load_pages(docs_dir):
        if stats is not None:
            s = stats.setdefault(pg["source"], [0, 0, 0])
            s[0] += 1
            s[2] += pg["ocr"]
        page_text = pg["lines"] if chunker == "recursive" else pg["text"]
        for i, text in enumerate(CHUNKERS[chunker](page_text, size, overlap)):
            cid = chunk_id(pg["source"], pg["page"], i)
            if cid in owner:  # e.g. report.pdf and report.png -> both give report_p1_c0
                sys.exit(f"Duplicate chunk_id '{cid}' from '{owner[cid]}' and '{pg['source']}'. "
                         f"Rename one of the files so their names (without extension) differ.")
            owner[cid] = pg["source"]
            records.append({"chunk_id": cid, "text": text, "source": pg["source"],
                            "page": pg["page"], "chunk": i, "ocr": pg["ocr"]})
            if stats is not None:
                stats[pg["source"]][1] += 1
    return records


def main():
    if not Path(config.DOCS_DIR).is_dir() or not doc_files():
        sys.exit(f"No PDFs or images found in ./{config.DOCS_DIR}/. Run download_docs.py or add public PDFs first.")

    stats = {}
    records = build_records(stats=stats)
    with open(config.CHUNKS_FILE, "w", encoding="utf-8") as out:
        for r in records:
            out.write(json.dumps(r, ensure_ascii=False) + "\n")

    for source, (pages, chunks, ocr_pages) in stats.items():
        note = f"  ({ocr_pages} page(s) read with OCR)" if ocr_pages else ""
        if chunks == 0:
            note = "  <-- no text found" + ("" if config.OCR_ENABLED else " (scanned? set ocr.enabled: true)")
        print(f"{source}: {pages} pages -> {chunks} chunks{note}")

    print(f"\n{len(stats)} files, {len(records)} chunks "
          f"(chunker={config.CHUNKER}, chunk_size={config.CHUNK_SIZE}, overlap={config.CHUNK_OVERLAP}) -> {config.CHUNKS_FILE}")
    print(f"Example chunk_id: {records[0]['chunk_id']}" if records else "")


if __name__ == "__main__":
    main()
