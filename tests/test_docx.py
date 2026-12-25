"""load_docx and the chunks made from it. Each test builds its own small .docx in tmp_path."""
import re

import pytest
from docx import Document
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls

import evaluate
import ingest
import query


@pytest.fixture
def handbook(tmp_path):
    doc = Document()
    doc.add_paragraph("Ban hành ngày 01/01/2026.")
    doc.add_heading("1. Giới thiệu", 1)
    doc.add_paragraph("Sổ tay này áp dụng cho mọi nhân viên. " * 20)
    doc.add_heading("2. Quyền lợi", 1)  # no text of its own
    doc.add_heading("2.1 Nghỉ phép", 2)
    doc.add_paragraph("Số ngày nghỉ phép theo thâm niên:")
    table = doc.add_table(rows=3, cols=2)
    for row, cells in zip(table.rows, [("Thâm niên", "Số ngày"), ("Dưới 3 năm", "12"), ("Từ 3 năm", "15")]):
        for cell, text in zip(row.cells, cells):
            cell.text = text
    doc.add_paragraph("Phép không dùng hết được chuyển sang năm sau.")
    doc.add_heading("2.2 Bảo hiểm", 2)
    doc.add_paragraph("Công ty đóng bảo hiểm y tế.")
    doc.add_heading("3. Kỷ luật", 1)
    doc.add_paragraph("Nhắc nhở, khiển trách, sa thải.")
    path = tmp_path / "so_tay.docx"
    doc.save(str(path))
    return path


def test_sections_and_heading_paths(handbook):
    sections = list(ingest.load_docx(handbook))
    assert [s["section"] for s in sections] == [
        "", "1. Giới thiệu", "2. Quyền lợi > 2.1 Nghỉ phép", "2. Quyền lợi > 2.2 Bảo hiểm", "3. Kỷ luật"]
    assert [s["section_no"] for s in sections] == [1, 2, 3, 4, 5]
    assert all(s["page"] is None and s["source"] == "so_tay.docx" for s in sections)


def test_table_stays_in_place_and_rows_repeat_the_header(handbook):
    text = list(ingest.load_docx(handbook))[2]["text"]
    before, row, after = (text.index(t) for t in ("theo thâm niên:", "Thâm niên: Từ 3 năm | Số ngày: 15.", "Phép không dùng"))
    assert before < row < after


@pytest.mark.parametrize("chunker", ["fixed", "recursive"])
def test_chunks_do_not_cross_headings_and_keep_all_text(handbook, chunker):
    records = ingest.build_records(120, 20, handbook.parent, docx_chunker=chunker)
    own_words = {"2. Quyền lợi > 2.1 Nghỉ phép": "thâm niên", "2. Quyền lợi > 2.2 Bảo hiểm": "y tế", "3. Kỷ luật": "sa thải"}
    for r in records:
        for section, word in own_words.items():
            assert word not in r["text"] or r["section"] == section
    if chunker == "recursive":  # "fixed" cuts words in the middle
        found = set(re.findall(r"\w+", " ".join(r["text"] for r in records)))
        doc = Document(str(handbook))
        cells = [c.text for t in doc.tables for row in t.rows for c in row.cells]
        assert set(re.findall(r"\w+", " ".join([p.text for p in doc.paragraphs] + cells))) <= found


def test_table_rows_are_not_cut_in_two(tmp_path):
    """Cut in the middle of a row, "Loại: B" and "Cỡ chữ: 14" end up in different chunks, and the LLM picks another row's value."""
    doc = Document()
    table = doc.add_table(rows=1, cols=3)
    for cell, text in zip(table.rows[0].cells, ("Loại", "Mô tả", "Cỡ chữ")):
        cell.text = text
    for name, size in (("A", 11), ("B", 14), ("C", 13)):
        for cell, text in zip(table.add_row().cells, (name, "mô tả khá dài " * 8, str(size))):
            cell.text = text
    doc.save(str(tmp_path / "bang.docx"))
    chunks = [r["text"] for r in ingest.build_records(200, 20, tmp_path)]
    for name, size in (("A", 11), ("B", 14), ("C", 13)):
        assert any(f"Loại: {name} |" in c and f"Cỡ chữ: {size}." in c for c in chunks)


def test_chunk_ids_are_unique_and_stable(handbook):
    first, second = (ingest.build_records(120, 20, handbook.parent) for _ in range(2))
    ids = [r["chunk_id"] for r in first]
    assert first == second and len(set(ids)) == len(ids)
    assert ids[0] == "so_tay_s1_c0"


def test_metadata_has_section_instead_of_page(handbook):
    record = next(r for r in ingest.build_records(500, 50, handbook.parent) if r["section_no"] == 3)
    assert ingest.chunk_metadata(record) == {"source": "so_tay.docx", "section": "2. Quyền lợi > 2.1 Nghỉ phép", "section_no": 3, "chunk": 0, "ocr": False}
    pdf = {"chunk_id": "a_p1_c0", "text": "x", "source": "a.pdf", "page": 1, "chunk": 0, "ocr": False}
    assert ingest.chunk_metadata(pdf) == {"source": "a.pdf", "page": 1, "chunk": 0, "ocr": False}


def test_fields_undefined_styles_toc_and_merged_cells(tmp_path):
    """Things found in real files: text inside fields, a style the file does not define, a table of contents."""
    doc = Document()
    p = doc.add_paragraph("Mẫu của ")
    p._p.append(parse_xml(f'<w:fldSimple {nsdecls("w")} w:instr="TITLE"><w:r><w:t>Kế hoạch rủi ro</w:t></w:r></w:fldSimple>'))
    p._p.get_or_add_pPr().get_or_add_pStyle().val = "KhongTonTai"
    doc.styles.add_style("toc 1", 1)
    doc.add_paragraph("1. Mục cũ ... 4", style="toc 1")
    table = doc.add_table(rows=1, cols=3)
    table.cell(0, 0).merge(table.cell(0, 1)).text = "Gộp"
    table.cell(0, 2).text = "Riêng"
    path = tmp_path / "x.docx"
    doc.save(str(path))
    (section,) = ingest.load_docx(path)
    assert section["text"] == "Mẫu của Kế hoạch rủi ro Gộp | Riêng."


def test_word_lock_files_are_ignored(handbook):
    (handbook.parent / "~$so_tay.docx").write_bytes(b"lock")
    assert [f.name for f in ingest.doc_files(handbook.parent)] == ["so_tay.docx"]


def test_context_cites_section_for_docx_and_page_for_pdf():
    context = query.build_context([
        {"source": "so_tay.docx", "section": "2. Quyền lợi > 2.1 Nghỉ phép", "text": "15 ngày"},
        {"source": "a.pdf", "page": 3, "text": "abc"}])
    assert '[1] (source: so_tay.docx, section "2. Quyền lợi > 2.1 Nghỉ phép")' in context
    assert "[2] (source: a.pdf, page 3)" in context


@pytest.mark.parametrize("section, expected", [
    ("2. Quyền lợi", True), ("2. Quyền lợi > 2.1 Nghỉ phép", True), ("2. Quyền lợi khác", False), ("", False)])
def test_expected_source_by_section(section, expected):
    hit = {"source": "so_tay.docx", "section": section}
    assert evaluate.source_matches({"file": "so_tay.docx", "section": "2. Quyền lợi"}, hit) is expected


def test_every_docx_question_points_to_a_real_section():
    sections = {(r["source"], r["section"]) for f in ingest.doc_files() if f.suffix == ".docx" for r in ingest.load_docx(f)}
    for q in evaluate.load_questions("eval/dev_docx.jsonl"):
        for e in q["expected_sources"]:
            assert (e["file"], e["section"]) in sections
