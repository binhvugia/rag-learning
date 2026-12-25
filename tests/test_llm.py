"""llm.py against a small local HTTP server that behaves like Ollama (also when it misbehaves)."""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

import config
import llm


@pytest.fixture
def ollama(monkeypatch):
    """Set ollama.lines (list of dicts, sent one per line), ollama.status or ollama.delay in the test."""
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            server.request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            time.sleep(server.delay)
            self.send_response(server.status)
            self.end_headers()
            for line in server.lines:
                self.wfile.write(json.dumps(line).encode() + b"\n")

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.lines, server.status, server.delay = [], 200, 0
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(config, "OLLAMA_URL", f"http://127.0.0.1:{server.server_port}")
    yield server
    server.shutdown()


def piece(text, done=False):
    return {"message": {"role": "assistant", "content": text}, "done": done}


def test_stream_pieces(ollama):
    ollama.lines = [piece("Có "), piece("62"), piece(" host"), piece("", done=True)]
    assert list(llm.chat_stream([{"role": "user", "content": "?"}])) == ["Có ", "62", " host"]
    assert ollama.request["stream"] is True and ollama.request["model"] == config.CHAT_MODEL


def test_stream_cut_off_or_failing_is_an_error(ollama):
    ollama.lines = [piece("Có ")]  # no "done": the answer is not complete
    with pytest.raises(llm.OllamaError):
        list(llm.chat_stream([]))
    ollama.lines = [piece("Có "), {"error": "model runner stopped"}]
    with pytest.raises(llm.OllamaError, match="runner"):
        list(llm.chat_stream([]))


def test_model_not_pulled(ollama):
    ollama.status, ollama.lines = 404, [{"error": "model not found"}]
    with pytest.raises(llm.OllamaError, match="ollama pull"):
        llm.chat([])


def test_timeout(ollama, monkeypatch):
    ollama.delay = 0.5
    monkeypatch.setattr(llm, "TIMEOUT", 0.1)
    with pytest.raises(llm.OllamaError, match="did not answer"):
        llm.chat([])


def test_server_off(monkeypatch):
    monkeypatch.setattr(config, "OLLAMA_URL", "http://127.0.0.1:9")
    with pytest.raises(SystemExit, match="Can't reach Ollama"):  # the command-line scripts rely on SystemExit
        llm.embed(["x"])
