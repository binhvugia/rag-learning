"""Small pure functions: rrf_fuse, tokenize, language_ok, .env reading, and the question files."""
import json
import os
from pathlib import Path

import pytest

import envfile
from query import language_ok
from retrievers import rrf_fuse, tokenize


# ---------------------------------------------------------------- rrf_fuse
def hits(*ids, **extra):
    return [{"chunk_id": i, **extra} for i in ids]


def test_rrf_matches_the_example_worked_out_by_hand():
    # rrf_k = 60, score = sum of 1 / (60 + rank):
    #   A: rank 1 and 3 -> 1/61 + 1/63 = 0.03227      B: rank 2 and 1 -> 1/62 + 1/61 = 0.03252
    #   D: rank 2 only  -> 1/62        = 0.01613      C: rank 3 only  -> 1/63        = 0.01587
    fused = rrf_fuse([hits("A", "B", "C"), hits("B", "D", "A")], rrf_k=60)
    assert [(h["chunk_id"], h["rrf"]) for h in fused] == [("B", 0.03252), ("A", 0.03227), ("D", 0.01613), ("C", 0.01587)]


def test_rrf_top_k_and_distance():
    fused = rrf_fuse([hits("A", distance=None), hits("A", "B", distance=0.3)], top_k=1)
    assert fused == [{"chunk_id": "A", "distance": 0.3, "rrf": 0.03279}]  # 2/61; the known distance is kept
    assert rrf_fuse([[], []]) == []


# ---------------------------------------------------------------- tokenize
@pytest.mark.parametrize("text, tokens", [
    ("Raspberry Pi 5 (8GB)", ["raspberry", "pi", "5", "8gb"]),
    ("Người lao động bị TRẢ THÙ", ["người", "lao", "động", "bị", "trả", "thù"]),
    ("192.168.10.0/24", ["192", "168", "10", "0", "24"]),
    ("  ...  ", [])])
def test_tokenize(text, tokens):
    assert tokenize(text) == tokens


# ---------------------------------------------------------------- language_ok
EN, VI = "How many days of leave do employees get?", "Nhân viên được nghỉ bao nhiêu ngày?"


@pytest.mark.parametrize("question, answer, ok", [
    (EN, "Employees get 15 days of leave per year [1].", True),
    (EN, "Nhân viên được nghỉ 15 ngày mỗi năm [1].", False),
    (VI, "Nhân viên được nghỉ 15 ngày mỗi năm [1].", True),
    (VI, "Employees get 15 days of leave per year [1].", False),
    ("nhan vien duoc nghi bao nhieu ngay", "Nhân viên được nghỉ 15 ngày mỗi năm [1].", True),   # typed without accents
    ("nhan vien duoc nghi bao nhieu ngay", "Employees get 15 days of leave per year [1].", False),
    ("Who signed the report?", "The report was signed by Nguyễn Trọng Nghĩa and Đặng Thị Hồng [2].", True),  # names
    (VI, "The report was signed by Nguyễn Trọng Nghĩa [2].", False),
    (EN, "The base model uses 8 heads. 模型 [1].", False),
    ("Một subnet /26 có bao nhiêu host?", "62 host [1].", True),
    (EN, "Employees get 15 days. I don't know, tài liệu không đề cập.", False),  # a mix of both languages
    ("Who is the CEO?", "Tôi không biết, tài liệu không đề cập.", False),
])
def test_language_ok(question, answer, ok):
    assert language_ok(question, answer) is ok


# ---------------------------------------------------------------- .env
def test_env_file(tmp_path, monkeypatch):
    path = tmp_path / ".env"
    path.write_text('\ufeff# comment\nRAG_T_A = http://x:1/?a=b\nRAG_T_B="two words"\nRAG_T_C=file\nnot a setting\n', encoding="utf-8")
    monkeypatch.setattr(os, "environ", {"RAG_T_C": "system"})
    envfile.load(path)
    assert os.environ == {"RAG_T_A": "http://x:1/?a=b", "RAG_T_B": "two words", "RAG_T_C": "system"}
    envfile.load(tmp_path / "missing")  # no file is fine


# ---------------------------------------------------------------- question files
def test_dev25_is_the_two_dev_sets_together():
    read = lambda name: [json.loads(line) for line in Path("eval", name).read_text(encoding="utf-8").splitlines() if line]
    questions = read("dev25.jsonl")
    assert questions == read("dev.jsonl") + read("dev_docx.jsonl")
    assert [q["id"] for q in questions] == list(range(1, 26))
