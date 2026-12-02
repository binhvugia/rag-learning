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
        with urllib.request.urlopen(req, timeout= 600) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        raise SystemExit(f"Ollama error {e.code}: {body}\n"
                         f"(Did you 'ollama pull' the model?)")
    except urllib.error.URLError as e:
        raise SystemExit(f"Can't reach Ollama server at {config.OLLAMA_URL}."
                         f"is it running? ({e.reason})")

def embed(texts):
    data = _post ("/api/embed", {"model": config.EMBED_MODEL, "input": texts})
    return data["embeddings"]

def chat(messages):
    data = _post("/api/chat", {
        "model": config.CHAT_MODEL,
        "messages": messages,
        "stream": False,
        "options" :{"temperature": 0}
    })
    return data ["message"]["content"]