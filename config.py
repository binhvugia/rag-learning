"""Load config.yaml and expose the settings as module constants (config.CHUNK_SIZE, config.TOP_K, ...).

All tunable parameters live in config.yaml, not in code. This file only reads and checks them.
Use another file with the environment variable RAG_CONFIG, e.g.  RAG_CONFIG=exp.yaml python query.py
"""
import copy
import os
from pathlib import Path

try:
    import yaml
except ImportError:
    raise SystemExit("PyYAML is missing. Run: pip install -r requirements.txt")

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


def snapshot(**overrides):
    """Copy of the full config with command-line overrides applied (None = not overridden).
    This is what gets saved to runs/<time>/config.yaml, so a run can be reproduced exactly."""
    cfg = copy.deepcopy(RAW)
    cfg.update({k: v for k, v in overrides.items() if v is not None})
    return cfg


# --- the 7 parameters that decide the results ---
CHUNK_SIZE = RAW["chunk_size"]
CHUNK_OVERLAP = RAW["overlap"]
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
OLLAMA_URL = RAW.get("ollama_url", "http://localhost:11434")

# --- OCR (see ocr.py) ---
_ocr = RAW.get("ocr") or {}
OCR_ENABLED = _ocr.get("enabled", True)
OCR_ENGINE = _ocr.get("engine", "ollama")
OCR_VISION_MODEL = _ocr.get("vision_model", "qwen2.5vl:7b")
OCR_TESSERACT_LANG = _ocr.get("tesseract_lang", "vie+eng")
OCR_MIN_CHARS = _ocr.get("min_chars", 20)
OCR_CACHE_DIR = _ocr.get("cache_dir", "ocr_cache")
IMAGE_EXTS = {e.lower() for e in _ocr.get("image_exts", [".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"])}
