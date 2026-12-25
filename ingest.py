"""Step 2 — read PDFs, Word files and images, split into overlapping chunks, give every chunk a stable id.

Text PDFs are read with pypdf. Pages with (almost) no text are scanned pages, so they go
through OCR (ocr.py), and so do image files (.jpg, .png, ...) placed in docs/.
Word files (.docx) have no fixed pages (the page breaks depend on fonts and printer), so they are
read section by section and cited by heading: "2. Benefits > 2.1 Leave" (load_docx).

Usage:  python ingest.py
Output: chunks.jsonl  (one JSON record per chunk: chunk_id, text, source, page, chunk, ocr;
        chunks of a .docx have page = null and also section, section_no)
"""
import hashlib
import json
import re
import sys
from pathlib import Path

from docx import Document
from docx.oxml.ns import qn
from docx.table import Table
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


def chunk_id(source, page, n, section_no=None):
    """Stable id: <file name without extension>_p<page>_c<n>, e.g. northwind_employee_handbook_p2_c3.
    A .docx has no pages, so the section number takes that place: <name>_s<section_no>_c<n>.

    n is the chunk's position inside its page (or section), starting at 0. The id depends only on the file name,
    the page and the position, so indexing the same files again gives the same ids (as long as
    chunk_size / overlap stay the same). Spaces in file names become '-' so the id has no spaces."""
    stem = re.sub(r"\s+", "-", Path(source).stem.strip())
    return f"{stem}_s{section_no}_c{n}" if page is None else f"{stem}_p{page}_c{n}"


def chunk_metadata(record):
    """The fields of a chunk record that are stored in Chroma. Chroma has no "null", so an empty field is
    left out: PDF chunks have no `section`, .docx chunks have no `page`."""
    keys = ("source", "page", "section", "section_no", "chunk", "ocr")
    return {k: record[k] for k in keys if record.get(k) is not None}


def doc_files(docs_dir=config.DOCS_DIR):
    return sorted(p for p in Path(docs_dir).iterdir()
                  if (p.suffix.lower() in (".pdf", ".docx") or p.suffix.lower() in config.IMAGE_EXTS)
                  and not p.name.startswith("~$"))  # ~$x.docx = lock file while x.docx is open in Word


def docs_fingerprint(docs_dir=config.DOCS_DIR):
    """Hash of every PDF / .docx / image in docs/ (name + content), the OCR settings and docx_chunker.
    If any file is added, removed or changed, the fingerprint changes and the index must be rebuilt."""
    h = hashlib.sha256()
    for f in doc_files(docs_dir):
        h.update(f.name.encode("utf-8"))
        h.update(hashlib.sha256(f.read_bytes()).digest())
    h.update(f"{config.OCR_ENABLED}|{config.OCR_ENGINE}|{config.OCR_MIN_CHARS}|{config.DOCX_CHUNKER}".encode("utf-8"))
    return h.hexdigest()


# ------------------------------------------------------------------ .docx
def paragraph_text(p):
    """Text of one paragraph element (w:p), in reading order. python-docx's paragraph.text skips fields
    (e.g. a document title inserted with { TITLE }), content controls and tracked insertions, so read
    every w:t instead. Deleted text (w:delText) is another tag; text boxes are skipped."""
    out = []
    for node in p.iter(qn("w:t"), qn("w:tab"), qn("w:br")):
        parents = [a.tag for a in node.iterancestors()]
        if qn("w:txbxContent") in parents or qn("w:tabs") in parents:  # w:tabs = tab stop settings, not text
            continue
        out.append(node.text or "" if node.tag == qn("w:t") else "\t" if node.tag == qn("w:tab") else "\n")
    return "".join(out)


def heading_level(paragraph):
    """1-9 for a heading, None for normal text. Uses the style name ("Heading 2"; "Title" and "Appendix" count as 1),
    then the outline level of the paragraph or of its style (custom heading styles)."""
    style = paragraph.style  # None when the file names a style it does not define
    name = (style.name or "") if style is not None else ""
    if re.match(r"toc \d", name, re.I):
        return None
    m = re.match(r"heading (\d)$", name, re.I)
    if m:
        return int(m.group(1))
    if name.lower() == "title" or name.lower().startswith("appendix"):
        return 1
    elements = [paragraph._p]
    while style is not None:
        elements.append(style.element)
        style = style.base_style
    for el in elements:
        found = el.findall(f"{qn('w:pPr')}/{qn('w:outlineLvl')}")
        if found:
            level = int(found[0].get(qn("w:val")))
            return level + 1 if level < 9 else None  # 9 = "body text"
    return None


def cell_text(cell):
    """Text of a table cell, including tables nested in it."""
    parts = [" ".join(table_lines(b)) if isinstance(b, Table) else paragraph_text(b._p)
             for b in cell.iter_inner_content()]
    return clean(" ".join(parts))


def table_lines(table):
    """One line of text per table row. If the first row looks like a header (every cell filled, all different),
    its names are repeated in every row: "Role: Risk Owner. Responsibilities: ...", so a chunk that holds
    only the middle of the table still says what each value means."""
    rows = []
    for row in table.rows:
        cells, last = [], None
        for cell in row.cells:
            if cell._tc is not last:  # a merged cell is returned once per column it covers
                cells.append(cell_text(cell))
            last = cell._tc
        if any(cells):
            rows.append(cells)
    if not rows:
        return []
    head = rows[0]
    has_header = len(rows) > 1 and len(head) > 1 and all(head) and len(set(head)) == len(head)
    lines = []
    for cells in rows[1:] if has_header else rows:
        if has_header and len(cells) == len(head):
            line = " | ".join(f"{h}: {c}" for h, c in zip(head, cells) if c)
        else:
            line = " | ".join(c for c in cells if c)
        lines.append(line if line[-1] in ".!?:;" else line + ".")  # rows stay apart after clean()
    return lines


def load_docx(path):
    """Yield one record per section of a Word file: {source, page: None, section, section_no, text, lines, ...}.

    Paragraphs and tables are read in document order. A section = the text between two headings, so a chunk
    never crosses a heading. `section` is the path of headings above the text ("" before the first heading),
    `section_no` counts the sections from 1. The text starts with its own heading, so the words of the
    heading can be found by search too. The table of contents is skipped."""
    path = Path(path)
    trail = []       # headings above the current text: [(level, title), ...]
    heads, body = [], []  # headings not written yet, and the text under them
    count = 0

    def section():
        nonlocal count
        count += 1
        lines = keep_lines("\n\n".join(heads + body))
        return {"source": path.name, "page": None, "section": " > ".join(t for _, t in trail),
                "section_no": count, "text": clean(lines), "lines": lines, "ocr": False, "conf": None}

    for block in Document(str(path)).iter_inner_content():
        if isinstance(block, Table):
            rows = table_lines(block)
            if rows:
                body.append("\n".join(rows))
            continue
        text = paragraph_text(block._p).strip()
        style = block.style.name if block.style is not None else ""
        if not text or re.match(r"toc \d", style or "", re.I):
            continue
        level = heading_level(block)
        if level is None:
            body.append(text)
            continue
        # New heading: close the section above. A heading directly followed by a sub-heading
        # ("2. Benefits" / "2.1 Leave") has no text of its own, so it is kept for the first sub-section.
        if body or (heads and level <= trail[-1][0]):
            yield section()
            heads, body = [], []
        while trail and trail[-1][0] >= level:
            trail.pop()
        trail.append((level, clean(text)))
        heads.append(clean(text))
    if heads or body:
        yield section()


def load_pages(docs_dir=config.DOCS_DIR):
    """Yield {source, page, text, lines, ocr, conf} for every page of every PDF / image in docs_dir, and for
    every section of every .docx (page = None, plus section and section_no: see load_docx).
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
        elif f.suffix.lower() == ".docx":
            yield from load_docx(f)
        elif config.OCR_ENABLED:
            print(f"  OCR {f.name} ...")
            text, conf = ocr.ocr_image_file(f)
            yield {"source": f.name, "page": 1, "text": clean(text), "lines": keep_lines(text), "ocr": True, "conf": conf}


def build_records(size=config.CHUNK_SIZE, overlap=config.CHUNK_OVERLAP, docs_dir=config.DOCS_DIR, stats=None,
                  chunker=config.CHUNKER, docx_chunker=config.DOCX_CHUNKER):
    """Read every page (or .docx section), chunk it on its own (so each chunk keeps an exact page number or
    section name) and return the list of chunk records. Used by ingest.py and evaluate.py.
    chunker: "fixed" (chunk_text, cut every size-overlap chars) or "recursive" (chunk_recursive).
    docx_chunker: the same choice for .docx. "recursive" by default: load_docx gives clean paragraphs and table rows,
    and a row cut in two separates a value from what it belongs to.
    If `stats` is a dict, fill it with source -> [pages, chunks, ocr_pages]."""
    for name in (chunker, docx_chunker):
        if name not in CHUNKERS:
            sys.exit(f"Unknown chunker '{name}'. Use one of: {', '.join(CHUNKERS)}")
    records, owner = [], {}
    for pg in load_pages(docs_dir):
        if stats is not None:
            s = stats.setdefault(pg["source"], [0, 0, 0])
            s[0] += 1
            s[2] += pg["ocr"]
        how = docx_chunker if pg["page"] is None else chunker
        page_text = pg["lines"] if how == "recursive" else pg["text"]
        for i, text in enumerate(CHUNKERS[how](page_text, size, overlap)):
            cid = chunk_id(pg["source"], pg["page"], i, pg.get("section_no"))
            if cid in owner:  # e.g. report.pdf and report.png -> both give report_p1_c0
                sys.exit(f"Duplicate chunk_id '{cid}' from '{owner[cid]}' and '{pg['source']}'. "
                         f"Rename one of the files so their names (without extension) differ.")
            owner[cid] = pg["source"]
            record = {"chunk_id": cid, "text": text, "source": pg["source"],
                      "page": pg["page"], "chunk": i, "ocr": pg["ocr"]}
            if pg["page"] is None:
                record.update(section=pg["section"], section_no=pg["section_no"])
            records.append(record)
            if stats is not None:
                stats[pg["source"]][1] += 1
    return records


def main():
    if not Path(config.DOCS_DIR).is_dir() or not doc_files():
        sys.exit(f"No PDFs, .docx files or images found in ./{config.DOCS_DIR}/. Run download_docs.py or add public PDFs first.")

    stats = {}
    records = build_records(stats=stats)
    with open(config.CHUNKS_FILE, "w", encoding="utf-8") as out:
        for r in records:
            out.write(json.dumps(r, ensure_ascii=False) + "\n")

    for source, (pages, chunks, ocr_pages) in stats.items():
        note = f"  ({ocr_pages} page(s) read with OCR)" if ocr_pages else ""
        if chunks == 0:
            note = "  <-- no text found" + ("" if config.OCR_ENABLED else " (scanned? set ocr.enabled: true)")
        unit = "sections" if source.lower().endswith(".docx") else "pages"
        print(f"{source}: {pages} {unit} -> {chunks} chunks{note}")

    print(f"\n{len(stats)} files, {len(records)} chunks "
          f"(chunker={config.CHUNKER}, chunk_size={config.CHUNK_SIZE}, overlap={config.CHUNK_OVERLAP}) -> {config.CHUNKS_FILE}")
    print(f"Example chunk_id: {records[0]['chunk_id']}" if records else "")


if __name__ == "__main__":
    main()
