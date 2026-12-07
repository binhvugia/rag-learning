"""OCR: read text from images (photos, scans) and from scanned PDF pages.

Two engines (set ocr.engine in config.yaml, or --engine on the command line):
  ollama     a vision model running in Ollama (default qwen2.5vl:7b).
             Reads handwriting and Vietnamese diacritics well. Slower, and like any LLM it can
             occasionally "fix" or invent words, so check important numbers.
  tesseract  classic OCR engine (Tesseract 4+: LSTM network trained with CTC).
             Fast, gives a confidence score, good with clean printed text, weak with handwriting.
             Needs the Tesseract program installed (with the "vie" language) + pip install pytesseract.

Pipeline (matches the classic OCR steps):
  1. Acquisition    load the image, fix rotation from the phone's EXIF data
  2. Preprocessing  grayscale -> upscale small images -> median filter (denoise) -> contrast
                    -> Otsu binarization (tesseract only; the vision model gets the colour image)
  3. Detection + recognition   done inside the engine
  4. Post-processing           join words into lines, drop low-confidence noise

Usage (test OCR on one file, without running the RAG pipeline):
  python ocr.py my_notes.jpg
  python ocr.py scanned.pdf --engine tesseract
"""
import argparse
import base64
import hashlib
import io
import json
import sys
from pathlib import Path

from PIL import Image, ImageFilter, ImageOps

import config

VISION_PROMPT = (
    "Transcribe ALL text in this image exactly as written, line by line, top to bottom. "
    "Keep the original language and every diacritic (e.g. Vietnamese). "
    "Do not translate, summarize, explain, or add anything. "
    "Write [?] for a word you cannot read. If there is no text, reply with nothing."
)
VISION_MAX_SIDE = 1600   # phone photos are ~4000 px; smaller is much faster and still readable
TESS_MIN_SIDE = 2000     # Tesseract reads best when letters are ~30 px tall, so upscale small images
TESS_MIN_CONF = 30       # drop words Tesseract is less than 30% sure about (usually specks/noise)


# ---------- 1. Acquisition ----------

def load_image(data):
    """bytes -> RGB PIL image, rotated upright using the EXIF orientation tag."""
    img = Image.open(io.BytesIO(data))
    img = ImageOps.exif_transpose(img)
    return img.convert("RGB")


# ---------- 2. Preprocessing ----------

def otsu_threshold(gray):
    """Otsu's method: pick the threshold that best separates dark (ink) and light (paper) pixels,
    i.e. maximises the variance between the two groups."""
    hist = gray.histogram()
    total = sum(hist)
    sum_all = sum(i * h for i, h in enumerate(hist))
    sum_bg = weight_bg = 0
    best_t, best_var = 0, -1.0
    for t in range(256):
        weight_bg += hist[t]
        if weight_bg == 0:
            continue
        weight_fg = total - weight_bg
        if weight_fg == 0:
            break
        sum_bg += t * hist[t]
        mean_bg = sum_bg / weight_bg
        mean_fg = (sum_all - sum_bg) / weight_fg
        var_between = weight_bg * weight_fg * (mean_bg - mean_fg) ** 2
        if var_between > best_var:
            best_t, best_var = t, var_between
    return best_t


def preprocess(img, binarize=True):
    gray = ImageOps.grayscale(img)
    if max(gray.size) < TESS_MIN_SIDE:
        scale = TESS_MIN_SIDE / max(gray.size)
        gray = gray.resize((round(gray.width * scale), round(gray.height * scale)), Image.LANCZOS)
    gray = gray.filter(ImageFilter.MedianFilter(3))       # remove salt-and-pepper noise
    gray = ImageOps.autocontrast(gray, cutoff=1)          # faint ink -> darker, grey paper -> whiter
    if binarize:
        t = otsu_threshold(gray)
        gray = gray.point(lambda p: 255 if p > t else 0)
    return gray


# ---------- 3 + 4. Engines ----------

def _ocr_tesseract(img):
    try:
        import pytesseract
    except ImportError:
        sys.exit("pytesseract is not installed: pip install pytesseract (and install the Tesseract program)")
    page = preprocess(img)
    try:
        # Deskew step: detect pages scanned/photographed sideways or upside down (90/180/270 degrees).
        osd = pytesseract.image_to_osd(page, output_type=pytesseract.Output.DICT)
        if osd["rotate"] and osd["orientation_conf"] > 2:
            page = page.rotate(-osd["rotate"], expand=True, fillcolor=255)
    except pytesseract.TesseractError:
        pass  # too little text to detect orientation, or the "osd" language pack isn't installed
    except pytesseract.TesseractNotFoundError:
        pass  # reported just below
    try:
        data = pytesseract.image_to_data(
            page, lang=config.OCR_TESSERACT_LANG,
            config="--psm 3",                               # automatic page segmentation
            output_type=pytesseract.Output.DICT,
        )
    except pytesseract.TesseractNotFoundError:
        sys.exit("Tesseract program not found. Install it (Windows: github.com/UB-Mannheim/tesseract, "
                 "tick 'Vietnamese'), or set ocr: engine: ollama in config.yaml.")

    # Post-processing: group words into lines using Tesseract's own layout numbers.
    lines, confs = {}, []
    for i, word in enumerate(data["text"]):
        conf = float(data["conf"][i])
        if not word.strip() or conf < TESS_MIN_CONF:
            continue
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        lines.setdefault(key, []).append(word)
        confs.append(conf)
    text = "\n".join(" ".join(words) for _, words in sorted(lines.items()))
    return text, (sum(confs) / len(confs) if confs else 0.0)


def _ocr_ollama(img):
    from llm import vision
    img = img.copy()
    img.thumbnail((VISION_MAX_SIDE, VISION_MAX_SIDE))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=90)
    text = vision(VISION_PROMPT, base64.b64encode(buf.getvalue()).decode("ascii")).strip()
    if text.startswith("```"):                              # some models wrap the answer in a code block
        text = text.strip("`").split("\n", 1)[-1].strip()
    return text, None                                       # vision models give no confidence score


ENGINES = {"ollama": _ocr_ollama, "tesseract": _ocr_tesseract}


def ocr_bytes(data, engine=None):
    """OCR one image given as raw bytes. Returns (text, confidence 0-100 or None). Cached on disk."""
    engine = engine or config.OCR_ENGINE
    if engine not in ENGINES:
        sys.exit(f"Unknown OCR engine '{engine}'. Use one of: {', '.join(ENGINES)}")
    model = config.OCR_VISION_MODEL if engine == "ollama" else config.OCR_TESSERACT_LANG
    key = hashlib.sha256(data + f"|{engine}|{model}".encode()).hexdigest()[:32]
    cache = Path(config.OCR_CACHE_DIR) / f"{key}.json"
    if cache.exists():
        hit = json.loads(cache.read_text(encoding="utf-8"))
        return hit["text"], hit["conf"]

    text, conf = ENGINES[engine](load_image(data))
    cache.parent.mkdir(exist_ok=True)
    cache.write_text(json.dumps({"text": text, "conf": conf, "engine": engine, "model": model},
                                ensure_ascii=False), encoding="utf-8")
    return text, conf


def ocr_image_file(path, engine=None):
    return ocr_bytes(Path(path).read_bytes(), engine)


def ocr_pdf_page(page, engine=None):
    """OCR a scanned PDF page (a pypdf page). A scan is stored as one or more images inside the page;
    each is OCR'd and the texts are joined. Returns (text, average confidence or None)."""
    texts, confs = [], []
    try:
        images = list(page.images)
    except Exception as e:  # unusual image encodings pypdf can't decode
        print(f"    (could not extract images from this page: {e})")
        return "", None
    for image in images:
        text, conf = ocr_bytes(image.data, engine)
        if text:
            texts.append(text)
            if conf is not None:
                confs.append(conf)
    return "\n".join(texts), (sum(confs) / len(confs) if confs else None)


def main():
    ap = argparse.ArgumentParser(description="Run OCR on one image or PDF and print the text.")
    ap.add_argument("file")
    ap.add_argument("--engine", choices=list(ENGINES), default=config.OCR_ENGINE)
    args = ap.parse_args()

    path = Path(args.file)
    if not path.exists():
        sys.exit(f"File not found: {path}")
    if path.suffix.lower() == ".pdf":
        from pypdf import PdfReader
        results = [ocr_pdf_page(p, args.engine) for p in PdfReader(path).pages]
    else:
        results = [ocr_image_file(path, args.engine)]

    for n, (text, conf) in enumerate(results, start=1):
        score = f", confidence {conf:.0f}%" if conf is not None else ""
        print(f"===== page {n} ({args.engine}{score}) =====\n{text or '(no text found)'}\n")


if __name__ == "__main__":
    main()
