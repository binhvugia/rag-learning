"""Load config.yaml and expose the settings as module constants (config.CHUNK_SIZE, config.TOP_K, ...).

All tunable parameters live in config.yaml, not in code. This file only reads and checks them.
Use another file with the environment variable RAG_CONFIG, e.g.  RAG_CONFIG=exp.yaml python query.py
"""
import copy
import os
import time
from pathlib import Path

import envfile

try:
    import yaml
except ImportError:
    raise SystemExit("PyYAML is missing. Run: pip install -r requirements.txt")

envfile.load()  # .env: addresses and ports of this machine
CONFIG_FILE = Path(os.environ.get("RAG_CONFIG", "config.yaml"))

# Parameters that must be in config.yaml (the ones that change results and must be logged)
REQUIRED = ["chunk_size", "overlap", "top_k", "embedding_model", "llm_model", "temperature", "prompt_version"]


def load(path=CONFIG_FILE):
    if not Path(path).exists():
        raise SystemExit(f"{path} not found. Run the scripts from the project folder.")
    with open(path, encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}
    missing = [k for k in REQUIRED if k not in cfg]
    if missing:
        raise SystemExit(f"{path}: missing setting(s): {', '.join(missing)}")
    if cfg["overlap"] >= cfg["chunk_size"]:
        raise SystemExit(f"{path}: overlap ({cfg['overlap']}) must be smaller than chunk_size ({cfg['chunk_size']})")
    return cfg


RAW = load()

# Environment variables win over config.yaml. docker-compose.yml uses them so the same
# config.yaml works both on Windows and inside Docker.
for _env, _key in [("OLLAMA_URL", "ollama_url"), ("CHROMA_HOST", "chroma_host"), ("CHROMA_PORT", "chroma_port")]:
    if os.environ.get(_env):
        RAW[_key] = os.environ[_env]


def snapshot(**overrides):
    """Copy of the full config with command-line overrides applied (None = not overridden).
    This is what gets saved to runs/<time>/config.yaml, so a run can be reproduced exactly."""
    cfg = copy.deepcopy(RAW)
    cfg.update({k: v for k, v in overrides.items() if v is not None})
    return cfg


# --- the 7 parameters that decide the results ---
CHUNK_SIZE = RAW["chunk_size"]
CHUNK_OVERLAP = RAW["overlap"]
CHUNKER = RAW.get("chunker", "fixed")  # "fixed" or "recursive" (see ingest.py)
DOCX_CHUNKER = RAW.get("docx_chunker", "recursive")  # the same for .docx files
TOP_K = RAW["top_k"]
EMBED_MODEL = RAW["embedding_model"]
CHAT_MODEL = RAW["llm_model"]
TEMPERATURE = RAW["temperature"]
PROMPT_VERSION = str(RAW["prompt_version"])

# --- paths ---
DOCS_DIR = RAW.get("docs_dir", "docs")
CHUNKS_FILE = RAW.get("chunks_file", "chunks.jsonl")
CHROMA_DIR = RAW.get("chroma_dir", "chroma_db")
COLLECTION = RAW.get("collection", "pdf_chunks")
PROMPTS_DIR = RAW.get("prompts_dir", "prompts")
RUNS_DIR = RAW.get("runs_dir", "runs")
RESULTS_DIR = RAW.get("results_dir", "results")  # every results_*.csv, report.md, results.csv
OLLAMA_URL = RAW.get("ollama_url", "http://127.0.0.1:11434")
FEEDBACK_FILE = RAW.get("feedback_file", "feedback.jsonl")  # ratings from the chat app (POST /feedback)
API_TIMEOUT = int(RAW.get("api_timeout") or 120)  # api.py: seconds to wait for Ollama
CHROMA_HOST = RAW.get("chroma_host") or ""
CHROMA_PORT = int(RAW.get("chroma_port") or 8000)

# --- OCR (see ocr.py) ---
_ocr = RAW.get("ocr") or {}
OCR_ENABLED = _ocr.get("enabled", True)
OCR_ENGINE = _ocr.get("engine", "ollama")
OCR_VISION_MODEL = _ocr.get("vision_model", "qwen2.5vl:7b")
OCR_TESSERACT_LANG = _ocr.get("tesseract_lang", "vie+eng")
OCR_MIN_CHARS = _ocr.get("min_chars", 20)
OCR_CACHE_DIR = _ocr.get("cache_dir", "ocr_cache")
IMAGE_EXTS = {e.lower() for e in _ocr.get("image_exts", [".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"])}


def chroma_client():
    """Chroma server if chroma_host is set (Docker), otherwise the chroma_dir folder (Windows).
    Only one program may open the chroma_db/ folder at a time, so inside Docker every script
    goes through the server instead of opening the folder itself."""
    import chromadb
    if not CHROMA_HOST:
        return chromadb.PersistentClient(path=CHROMA_DIR)
    for attempt in range(30):  # the server may still be starting
        try:
            return chromadb.HttpClient(host=CHROMA_HOST, port=CHROMA_PORT)
        except Exception as e:
            if attempt == 29:
                raise SystemExit(f"Cannot reach the Chroma server at {CHROMA_HOST}:{CHROMA_PORT} ({e})")
            time.sleep(2)
