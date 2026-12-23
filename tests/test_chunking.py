"""chunk_text ("fixed") and chunk_recursive: length, overlap, no lost text."""
import re

import pytest

import ingest
from ingest import chunk_recursive, chunk_text

SENTENCES = " ".join(f"Câu số {i} nói về quyền lợi của nhân viên, gồm {i} ngày nghỉ phép." for i in range(60))
SIZES = [(500, 50), (300, 30), (120, 0)]


def words(text):
    return re.findall(r"\w+", text)


@pytest.mark.parametrize("chunker", [chunk_text, chunk_recursive])
@pytest.mark.parametrize("size, overlap", SIZES)
def test_no_chunk_is_longer_than_size(chunker, size, overlap):
    chunks = chunker(SENTENCES, size, overlap)
    assert len(chunks) > 1
    assert max(len(c) for c in chunks) <= size


@pytest.mark.parametrize("size, overlap", SIZES)
def test_fixed_repeats_overlap_and_loses_nothing(size, overlap):
    text = "".join(chr(ord("a") + i % 26) for i in range(1234))  # no spaces, so strip() changes nothing
    chunks = chunk_text(text, size, overlap)
    for a, b in zip(chunks, chunks[1:]):
        assert overlap == 0 or a[-overlap:] == b[:overlap]
    assert chunks[0] + "".join(c[overlap:] for c in chunks[1:]) == text


@pytest.mark.parametrize("size, overlap", SIZES)
def test_recursive_keeps_every_word_whole_and_in_order(size, overlap):
    remaining = iter(w for c in chunk_recursive(SENTENCES, size, overlap) for w in words(c))
    assert all(w in remaining for w in words(SENTENCES))  # a subsequence: overlap only adds words


def test_recursive_ends_chunks_at_sentence_ends():
    assert all(c.endswith(".") for c in chunk_recursive(SENTENCES, 500, 50))


@pytest.mark.parametrize("chunker", [chunk_text, chunk_recursive])
def test_short_and_empty_text(chunker):
    assert chunker("Một câu ngắn.", 500, 50) == ["Một câu ngắn."]
    assert chunker("", 500, 50) == []


@pytest.mark.parametrize("chunker", [chunk_text, chunk_recursive])
def test_overlap_must_be_smaller_than_size(chunker):
    with pytest.raises(ValueError):
        chunker("abc", 50, 50)


def test_chunk_ids():
    assert ingest.chunk_id("so tay.pdf", 2, 3) == "so-tay_p2_c3"
    assert ingest.chunk_id("so tay.docx", None, 3, section_no=4) == "so-tay_s4_c3"
