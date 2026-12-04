"""Shared settings for the simple RAG pipeline (no LangChain / LlamaIndex)."""

DOCS_DIR = "docs"              # put your 3–5 public PDFs here
CHUNKS_FILE = "chunks.jsonl"   # output of ingest.py
CHROMA_DIR = "chroma_db"       # Chroma's on-disk store
COLLECTION = "pdf_chunks"

OLLAMA_URL = "http://localhost:11434"
EMBED_MODEL = "bge-m3"         # multilingual (good for Vietnamese); "nomic-embed-text" is lighter, English-focused
CHAT_MODEL = "qwen2.5:7b"      # "llama3.2:3b" or "qwen2.5:3b" if your machine is small

CHUNK_SIZE = 500               # characters
CHUNK_OVERLAP = 50             # characters
TOP_K = 4                      # chunks retrieved per question

# --- OCR: read text from images and scanned PDFs (see ocr.py) ---
OCR_ENABLED = True
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}  # images in docs/ are OCR'd too
OCR_ENGINE = "ollama"          # "ollama": vision model, good with handwriting and Vietnamese
                               # "tesseract": classic OCR (LSTM + CTC), fast, good with clean printed text
OCR_VISION_MODEL = "qwen2.5vl:7b"   # "qwen2.5vl:3b" if your machine is small
OCR_TESSERACT_LANG = "vie+eng"
OCR_MIN_CHARS = 20             # a PDF page with less text than this is treated as scanned -> OCR
OCR_CACHE_DIR = "ocr_cache"    # OCR is slow, so results are cached per image
