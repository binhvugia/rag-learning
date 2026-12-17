"""Step 3 — embed every chunk with Ollama and store it in Chroma.

Usage:  python embed_store.py      (run after ingest.py)
Rebuilds the collection from scratch each time, so deleted/changed PDFs never leave stale chunks.
The settings used to build the index are saved in the collection's metadata, so query.py can
warn when config.yaml no longer matches the index.
"""
import json
import sys
from datetime import datetime
from pathlib import Path

import config
from ingest import docs_fingerprint
from llm import embed

BATCH_SIZE = 32


def main():
    if not Path(config.CHUNKS_FILE).exists():
        sys.exit(f"{config.CHUNKS_FILE} not found. Run ingest.py first.")
    with open(config.CHUNKS_FILE, encoding="utf-8") as f:
        records = [json.loads(line) for line in f if line.strip()]
    if not records:
        sys.exit("No chunks to embed.")
    if "chunk_id" not in records[0]:
        sys.exit(f"{config.CHUNKS_FILE} was made by an old ingest.py (no chunk_id). Run ingest.py again.")

    client = config.chroma_client()
    try:
        client.delete_collection(config.COLLECTION)
    except Exception:
        pass  # first run: nothing to delete
    collection = client.create_collection(
        config.COLLECTION,
        metadata={
            "hnsw:space": "cosine",            # cosine distance: 0 = same direction, larger = less similar
            "embedding_model": config.EMBED_MODEL,
            "chunk_size": config.CHUNK_SIZE,
            "overlap": config.CHUNK_OVERLAP,
            "chunker": config.CHUNKER,
            "docs": docs_fingerprint(),
            "built_at": datetime.now().isoformat(timespec="seconds"),
        },
    )

    for start in range(0, len(records), BATCH_SIZE):
        batch = records[start:start + BATCH_SIZE]
        vectors = embed([r["text"] for r in batch])
        collection.add(
            ids=[r["chunk_id"] for r in batch],
            documents=[r["text"] for r in batch],
            embeddings=vectors,
            metadatas=[{"source": r["source"], "page": r["page"], "chunk": r["chunk"],
                        "ocr": r.get("ocr", False)}
                       for r in batch],
        )
        print(f"Embedded {min(start + BATCH_SIZE, len(records))}/{len(records)}")

    where = f"Chroma server {config.CHROMA_HOST}:{config.CHROMA_PORT}" if config.CHROMA_HOST else f"{config.CHROMA_DIR}/"
    print(f"\nStored {collection.count()} chunks in {where} "
          f"(model: {config.EMBED_MODEL}, dim: {len(vectors[0])})")


if __name__ == "__main__":
    main()
