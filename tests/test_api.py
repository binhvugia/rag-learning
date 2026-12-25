"""api.py with a fake retriever and a fake LLM: fast, same result every time, no Ollama and no index."""
import json

import pytest
from fastapi.testclient import TestClient

import api
import llm
import query

HITS = [
    {"chunk_id": "so_tay_s3_c0", "text": "15 ngày", "source": "so_tay.docx", "section": "2. Quyền lợi", "section_no": 3,
     "chunk": 0, "ocr": False, "distance": 0.25},
    {"chunk_id": "a_p2_c1", "text": "62 hosts", "source": "a.pdf", "page": 2, "chunk": 1, "ocr": False, "distance": 0.4},
]


class FakeEngine:
    prompt, guard = "Answer from the context.", True
    documents = {"so_tay.docx": 5, "a.pdf": 7}
    ready = True

    def __init__(self):
        self.calls, self.logged, self.feedback = [], [], []

    def chroma_ready(self):
        return self.ready

    def retrieve(self, question, top_k, sources):
        self.calls.append((question, top_k, sources))
        return [h for h in HITS if not sources or h["source"] in sources][:top_k], {"retrieval_s": 0.01}

    def write_log(self, req, hits, answer, seconds, **extra):
        self.logged.append({"question": req.question, "filter": req.sources, "ids": [h["chunk_id"] for h in hits],
                            "answer": answer, **extra})

    def write_feedback(self, record):
        self.feedback.append(record)


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(query, "chat", lambda messages, **kw: "You get 15 days [1].")
    monkeypatch.setattr(llm, "chat_stream", lambda messages, **kw: iter(["You get ", "15 days", " [1]."]))
    monkeypatch.setattr(llm, "installed_models", lambda timeout=3: ["bge-m3:latest", "qwen2.5:7b"])
    monkeypatch.setattr(llm, "TIMEOUT", llm.TIMEOUT)  # the lifespan changes it: put it back after the test
    with TestClient(api.create_app(FakeEngine), raise_server_exceptions=False) as c:
        yield c


def ollama_down(*args, **kwargs):
    raise llm.OllamaError("Can't reach Ollama server at http://secret-host:11434")


def events(response):
    """[(event, data), ...] of a text/event-stream response."""
    out = []
    for block in response.text.strip().split("\n\n"):
        name, data = block.split("\n")
        out.append((name.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    return out


# ---------------------------------------------------------------- /health and /documents
def test_health_ok(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "chroma": True, "ollama": True, "missing_models": []}


def test_health_says_what_is_missing(client, monkeypatch):
    monkeypatch.setattr(llm, "installed_models", lambda timeout=3: ["bge-m3:latest"])
    assert client.get("/health").json()["missing_models"] == ["qwen2.5:7b"]
    monkeypatch.setattr(llm, "installed_models", ollama_down)
    r = client.get("/health")
    assert (r.status_code, r.json()["status"], r.json()["ollama"], r.json()["chroma"]) == (200, "unavailable", False, True)


def test_documents(client):
    assert client.get("/documents").json() == {
        "documents": [{"file": "a.pdf", "chunks": 7}, {"file": "so_tay.docx", "chunks": 5}], "total_chunks": 12}


# ---------------------------------------------------------------- /ask
def test_ask_schema(client):
    r = client.post("/ask", json={"question": "  How many days of leave?  "})
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {"answer", "sources", "answered", "rewritten_question", "language", "seconds", "steps"}
    assert (body["answered"], body["rewritten_question"]) == (True, None)
    assert (body["answer"], body["language"]) == ("You get 15 days [1].", "en")
    assert body["sources"] == [
        {"file": "so_tay.docx", "page": None, "section": "2. Quyền lợi", "chunk_id": "so_tay_s3_c0", "score": 0.75,
         "text": "15 ngày"},
        {"file": "a.pdf", "page": 2, "section": None, "chunk_id": "a_p2_c1", "score": 0.6, "text": "62 hosts"}]
    engine = client.app.state.engine
    assert engine.calls == [("How many days of leave?", api.config.TOP_K, None)]
    (log,) = engine.logged
    assert log["ids"] == ["so_tay_s3_c0", "a_p2_c1"] and set(log["steps"]) == {"retrieval_s", "generation_s"}


@pytest.mark.parametrize("path", ["/ask", "/ask/stream"])
@pytest.mark.parametrize("body", [
    {}, {"question": ""}, {"question": "   "}, {"question": "x" * 1001}, {"question": "ok", "top_k": 0},
    {"question": "ok", "sources": []}, {"question": "ok", "source": ["a.pdf"]},
    {"question": "ok", "history": [{"question": "only the question"}]}])
def test_bad_request_is_422(client, path, body):
    assert client.post(path, json=body).status_code == 422
    assert client.app.state.engine.calls == []


def test_filter_by_file(client):
    r = client.post("/ask", json={"question": "Hosts?", "sources": ["a.pdf"], "top_k": 3})
    assert {s["file"] for s in r.json()["sources"]} == {"a.pdf"}
    assert client.app.state.engine.calls == [("Hosts?", 3, ["a.pdf"])]


@pytest.mark.parametrize("path", ["/ask", "/ask/stream"])
def test_unknown_file_is_404(client, path):
    r = client.post(path, json={"question": "Hosts?", "sources": ["a.pdf", "khong_co.pdf"]})
    assert r.status_code == 404 and "khong_co.pdf" in r.json()["detail"]


@pytest.mark.parametrize("path", ["/ask", "/ask/stream"])
def test_ollama_off_is_503_with_a_short_message(client, monkeypatch, path):
    monkeypatch.setattr(query, "chat", ollama_down)
    monkeypatch.setattr(llm, "chat_stream", lambda messages: (ollama_down() for _ in [0]))
    r = client.post(path, json={"question": "Hosts?"})
    assert r.status_code == 503
    assert "Ollama" in r.json()["detail"] and "secret-host" not in r.text and "Traceback" not in r.text


def test_no_index_is_503(client):
    client.app.state.engine.ready = False
    assert client.post("/ask", json={"question": "Hosts?"}).status_code == 503


def test_unexpected_error_hides_the_details(client, monkeypatch):
    def broken(*a, **k):
        raise RuntimeError("secret detail")
    monkeypatch.setattr(query, "generate", broken)
    r = client.post("/ask", json={"question": "Hosts?"})
    assert r.status_code == 500 and "secret" not in r.text


# ---------------------------------------------------------------- /ask/stream
def test_stream(client):
    r = client.post("/ask/stream", json={"question": "How many days?"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    got = events(r)
    assert [name for name, _ in got] == ["token", "token", "token", "done"]
    assert "".join(d["text"] for name, d in got if name == "token") == "You get 15 days [1]."
    assert [s["chunk_id"] for s in got[-1][1]["sources"]] == ["so_tay_s3_c0", "a_p2_c1"]
    assert got[-1][1]["language"] == "en" and got[-1][1]["seconds"] >= 0


def test_stream_language_guard_replaces_a_wrong_answer(client, monkeypatch):
    monkeypatch.setattr(llm, "chat_stream", lambda messages: iter(["You get ", "十五天", " of leave"]))
    got = events(client.post("/ask/stream", json={"question": "How many days?"}))
    assert [name for name, _ in got] == ["token", "replace", "done"]  # nothing is shown from the Chinese text on
    assert got[1][1] == {"answer": "You get 15 days [1]."}
    assert client.app.state.engine.logged[0]["answer"] == "You get 15 days [1]."


def test_stream_error_half_way(client, monkeypatch):
    def pieces(messages):
        yield "You get "
        ollama_down()
    monkeypatch.setattr(llm, "chat_stream", pieces)
    got = events(client.post("/ask/stream", json={"question": "How many days?"}))
    assert [name for name, _ in got] == ["token", "error"]
    assert client.app.state.engine.logged == []


# ---------------------------------------------------------------- conversation
HISTORY = [{"question": "Nhân viên chính thức được nghỉ phép bao nhiêu ngày?", "answer": "15 ngày [1]."}]


def fake_rewrite(monkeypatch, reply, answer="Nhân viên thử việc không có phép [1]."):
    """chat() answers `reply` to the rewriting call (the one with a JSON schema) and `answer` to the others."""
    calls = []

    def chat(messages, fmt=None, **kw):
        calls.append((messages[-1]["content"], fmt))
        return reply if fmt else answer
    monkeypatch.setattr(query, "chat", chat)
    return calls


def test_follow_up_is_rewritten_before_the_search(client, monkeypatch):
    new = "Nhân viên thử việc được nghỉ phép bao nhiêu ngày?"
    calls = fake_rewrite(monkeypatch, json.dumps({"question": new}))
    body = client.post("/ask", json={"question": "còn nhân viên thử việc thì sao?", "history": HISTORY}).json()
    assert body["rewritten_question"] == new and "rewrite_s" in body["steps"]
    engine = client.app.state.engine
    assert engine.calls[0][0] == new and engine.logged[0]["rewritten_question"] == new
    assert "15 ngày" in calls[0][0] and new in calls[1][0]  # the rewriting sees the history, the answer the new question


def test_first_question_is_not_rewritten(client, monkeypatch):
    calls = fake_rewrite(monkeypatch, "must not be used", "You get 15 days [1].")
    body = client.post("/ask", json={"question": "How many days?", "history": []}).json()
    assert body["rewritten_question"] is None and len(calls) == 1


@pytest.mark.parametrize("reply", ["not JSON", "{}", '{"question": ""}', '{"question": null}', '["x"]',
                                   '{"question": "How many days of leave for new employees?"}'])
def test_bad_rewrite_keeps_the_original_question(client, monkeypatch, reply):
    """No JSON, no question, or another language than the user's."""
    fake_rewrite(monkeypatch, reply)
    body = client.post("/ask", json={"question": "còn nhân viên thử việc thì sao?", "history": HISTORY}).json()
    assert body["rewritten_question"] is None
    assert client.app.state.engine.calls[0][0] == "còn nhân viên thử việc thì sao?"


def test_stream_sends_the_rewritten_question_first(client, monkeypatch):
    fake_rewrite(monkeypatch, '{"question": "How many days do new employees get?"}')
    got = events(client.post("/ask/stream", json={"question": "And new employees?", "history": HISTORY}))
    assert got[0] == ("question", {"rewritten_question": "How many days do new employees get?"})
    assert got[-1][1]["rewritten_question"] == "How many days do new employees get?"
    assert {"rewrite_s", "retrieval_s", "first_token_s", "generation_s"} <= set(got[-1][1]["steps"])


@pytest.mark.parametrize("answer, answered", [
    ("I don't know based on the provided documents.", False), ("Tôi không biết, tài liệu không đề cập.", False),
    ("I don\u2019t know based on the provided documents. [1][2]", False),
    ("A day pass costs 5 euros [1]. The documents do not give the fine.", True)])
def test_answered(client, monkeypatch, answer, answered):
    monkeypatch.setattr(query, "chat", lambda messages, **kw: answer)
    monkeypatch.setattr(query, "language_ok", lambda q, a: True)
    assert client.post("/ask", json={"question": "Who?"}).json()["answered"] is answered


# ---------------------------------------------------------------- /feedback
def test_feedback(client):
    rating = {"question": "Hosts?", "rewritten_question": None, "chunk_ids": ["a_p2_c1"], "answer": "62", "rating": "wrong"}
    assert client.post("/feedback", json=rating).status_code == 201
    (saved,) = client.app.state.engine.feedback
    assert saved.pop("time") and saved == rating
    assert client.post("/feedback", json={**rating, "rating": "maybe"}).status_code == 422


def test_feedback_file(tmp_path, monkeypatch):
    monkeypatch.setattr(api.config, "FEEDBACK_FILE", str(tmp_path / "feedback.jsonl"))
    engine = api.Engine.__new__(api.Engine)
    engine._lock = api.threading.Lock()
    engine.write_feedback({"question": "Câu 1"})
    engine.write_feedback({"question": "Câu 2"})
    lines = (tmp_path / "feedback.jsonl").read_text(encoding="utf-8").splitlines()
    assert [json.loads(line)["question"] for line in lines] == ["Câu 1", "Câu 2"]
