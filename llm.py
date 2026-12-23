"""Call the Ollama API (embedding, chat, vision) with only the Python standard library."""
import http.client
import json
import urllib.error
import urllib.request
from contextlib import contextmanager

import config

TIMEOUT = 600  # seconds to wait for Ollama to send something; api.py lowers it (a person is waiting)


class OllamaError(SystemExit):
    """Ollama is off, too slow, or refused the request. A SystemExit, so the command-line scripts still stop
    with the message and no traceback; api.py catches it and answers 503."""


@contextmanager
def _open(path, payload=None, timeout=None):
    """Send one request to Ollama; every way it can fail becomes an OllamaError with a readable message."""
    timeout = timeout or TIMEOUT
    req = urllib.request.Request(
        config.OLLAMA_URL + path,
        data=None if payload is None else json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            yield resp
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        raise OllamaError(f"Ollama error {e.code}: {body}\n"
                          f"(Did you 'ollama pull' the model?)")
    except TimeoutError:  # while waiting for the answer; must come before OSError
        raise OllamaError(f"Ollama did not answer within {timeout} seconds.")
    except (urllib.error.URLError, http.client.HTTPException, OSError) as e:
        raise OllamaError(f"Can't reach Ollama server at {config.OLLAMA_URL}. "
                          f"Is it running? ({getattr(e, 'reason', e)})")


def _post(path, payload):
    with _open(path, payload) as resp:
        return json.load(resp)


def installed_models(timeout=3):
    """Names of the models Ollama has pulled. Short timeout: used by the health check of api.py."""
    with _open("/api/tags", timeout=timeout) as resp:
        return [m["name"] for m in json.load(resp).get("models", [])]


def embed(texts, model=None):
    data = _post("/api/embed", {"model": model or config.EMBED_MODEL, "input": texts})
    return data["embeddings"]


def chat(messages, model=None, temperature=None, fmt=None):
    """fmt: optional JSON schema (dict) or "json" -> Ollama constrains the output to that format."""
    payload = {
        "model": model or config.CHAT_MODEL,
        "messages": messages,
        "stream": False,
        "options": {"temperature": config.TEMPERATURE if temperature is None else temperature},
    }
    if fmt is not None:
        payload["format"] = fmt
    data = _post("/api/chat", payload)
    return data["message"]["content"]


def chat_stream(messages, model=None, temperature=None):
    """Like chat(), but yields the answer piece by piece while the model writes it.
    With "stream": true Ollama sends one JSON object per line; the last one has "done": true."""
    payload = {
        "model": model or config.CHAT_MODEL,
        "messages": messages,
        "stream": True,
        "options": {"temperature": config.TEMPERATURE if temperature is None else temperature},
    }
    with _open("/api/chat", payload) as resp:
        for line in resp:
            if not line.strip():
                continue
            data = json.loads(line)
            if data.get("error"):  # the model can fail after the 200 status was sent
                raise OllamaError(f"Ollama error: {data['error']}")
            piece = data.get("message", {}).get("content", "")
            if piece:
                yield piece
            if data.get("done"):
                return
    raise OllamaError("Ollama closed the connection before the answer was complete.")


def vision(prompt, image_b64, model=None):
    """Send one image (base64) + a prompt to a vision model in Ollama. Used by ocr.py.
    Temperature stays 0 here: OCR should copy the text, never be creative."""
    data = _post("/api/chat", {
        "model": model or config.OCR_VISION_MODEL,
        "messages": [{"role": "user", "content": prompt, "images": [image_b64]}],
        "stream": False,
        "options": {"temperature": 0},
    })
    return data["message"]["content"]
