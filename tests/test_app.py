"""app.py (Streamlit) against the real API with a fake engine, over real HTTP on a free port.
AppTest runs the page without a browser."""
import socket
import threading
import time

import pytest
import uvicorn
from streamlit.testing.v1 import AppTest

import api
import llm
import query
from test_api import FakeEngine, ollama_down


@pytest.fixture
def server(monkeypatch):
    monkeypatch.setattr(llm, "TIMEOUT", llm.TIMEOUT)
    monkeypatch.setattr(llm, "installed_models", lambda timeout=3: ["bge-m3:latest", "qwen2.5:7b"])
    monkeypatch.setattr(llm, "chat_stream", lambda messages, **kw: iter(["It costs ", "$175", " or $120 [1]."]))
    monkeypatch.setattr(query, "chat", lambda messages, **kw: '{"question": "How much is the 4GB model?"}')
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(api.create_app(FakeEngine), port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.02)
    monkeypatch.setenv("API_URL", f"http://127.0.0.1:{port}")
    yield server.config.app
    server.should_exit = True
    thread.join(5)


def open_page():
    import streamlit as st
    st.cache_data.clear()  # the cache lives in the process, so it would leak from one test into the next
    page = AppTest.from_file("../app.py", default_timeout=20).run()
    assert not page.exception
    return page


def texts(elements):
    return [e.value for e in elements]


def ask(page, question):
    page.chat_input[0].set_value(question).run()
    assert not page.exception
    return page


def test_first_page(server):
    page = open_page()
    assert texts(page.success) == ["Sẵn sàng trả lời"]
    assert page.multiselect[0].options == ["a.pdf", "so_tay.docx"]


def test_question_answer_and_sources(server):
    page = ask(open_page(), "How much?")
    assert texts(page.markdown)[-2:] == ["How much?", "It costs \\$175 or \\$120 [1]."]
    assert [e.label for e in page.expander] == ["[1] so_tay.docx, mục “2. Quyền lợi”", "[2] a.pdf, trang 2"]
    assert texts(page.code) == ["15 ngày", "62 hosts"]
    assert page.session_state.turns[0]["answer"] == "It costs $175 or $120 [1]."


def test_follow_up_sends_the_history_and_shows_the_rewritten_question(server):
    page = ask(ask(open_page(), "How much?"), "And the 4GB one?")
    assert "Câu đã tìm: How much is the 4GB model?" in texts(page.caption)
    assert [c[0] for c in server.state.engine.calls] == ["How much?", "How much is the 4GB model?"]
    assert len(page.session_state.turns) == 2


def test_filter_and_top_k_reach_the_api(server):
    page = open_page()
    page.multiselect[0].select("a.pdf")
    page.slider[0].set_value(2)
    ask(page, "Hosts?")
    assert server.state.engine.calls == [("Hosts?", 2, ["a.pdf"])]


def test_unanswered_question_shows_no_sources(server, monkeypatch):
    monkeypatch.setattr(llm, "chat_stream", lambda messages: iter(["I don't know based on the provided documents."]))
    page = ask(open_page(), "Who is the CEO?")
    assert not page.expander
    assert "Tài liệu không có câu trả lời nên không có nguồn để trích." in texts(page.caption)


def test_feedback_buttons(server):
    page = ask(open_page(), "How much?")
    page.button(key="wrong-0").click().run()
    assert not page.exception
    (saved,) = server.state.engine.feedback
    assert (saved["rating"], saved["question"], saved["chunk_ids"]) == ("wrong", "How much?", ["so_tay_s3_c0", "a_p2_c1"])
    assert page.session_state.turns[0]["rating"] == "wrong"


def test_clear_conversation(server):
    page = ask(open_page(), "How much?")
    next(b for b in page.button if b.label == "Xoá hội thoại").click().run()
    assert page.session_state.turns == [] and not page.expander


def test_ollama_off_shows_a_message_and_keeps_the_conversation(server, monkeypatch):
    page = ask(open_page(), "How much?")
    monkeypatch.setattr(llm, "chat_stream", lambda messages: (ollama_down() for _ in [0]))
    ask(page, "And now?")
    assert "chưa sẵn sàng" in page.error[0].value
    assert len(page.session_state.turns) == 1


def test_api_off(monkeypatch):
    monkeypatch.setenv("API_URL", "http://127.0.0.1:9")
    page = open_page()
    assert "Không kết nối được API" in page.error[0].value
    ask(page, "How much?")
    assert any("Mất kết nối với API" in e for e in texts(page.error))
