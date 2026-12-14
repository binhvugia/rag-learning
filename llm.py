"""Call the Ollama API (embedding, chat, vision) with only the Python standard library."""
import json
import urllib.error
import urllib.request

import config


def _post(path, payload):
    req = urllib.request.Request(
        config.OLLAMA_URL + path,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=600) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        raise SystemExit(f"Ollama error {e.code}: {body}\n"
                         f"(Did you 'ollama pull' the model?)")
    except urllib.error.URLError as e:
        raise SystemExit(f"Can't reach Ollama server at {config.OLLAMA_URL}. "
                         f"Is it running? ({e.reason})")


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
