"""Step 3 — embed every chunk with Ollama and store it in Chroma.

Usage:  python embed_store.py      (run after ingest.py)
Rebuilds the collection from scratch each time, so deleted/changed PDFs never leave stale chunks.
"""
import json
import sys
from pathlib import Path

import chromadb

import config
from llm import embed

BATCH_SIZE = 32


def main():
    if not Path(config.CHUNKS_FILE).exists():
        sys.exit(f"{config.CHUNKS_FILE} not found. Run ingest.py first.")
    with open(config.CHUNKS_FILE, encoding="utf-8") as f:
        records = [json.loads(line) for line in f if line.strip()]
    if not records:
        sys.exit("No chunks to embed.")

    client = chromadb.PersistentClient(path=config.CHROMA_DIR)
    try:
        client.delete_collection(config.COLLECTION)
    except Exception:
        pass  # first run: nothing to delete
    collection = client.create_collection(
        config.COLLECTION,
        metadata={"hnsw:space": "cosine"},  # cosine distance: 0 = identical, larger = less similar
    )

    for start in range(0, len(records), BATCH_SIZE):
        batch = records[start:start + BATCH_SIZE]
        vectors = embed([r["text"] for r in batch])
        collection.add(
            ids=[r["id"] for r in batch],
            documents=[r["text"] for r in batch],
            embeddings=vectors,
            metadatas=[{"source": r["source"], "page": r["page"], "chunk": r["chunk"],
                        "ocr": r.get("ocr", False)}
                       for r in batch],
        )
        print(f"Embedded {min(start + BATCH_SIZE, len(records))}/{len(records)}")

    print(f"\nStored {collection.count()} chunks in {config.CHROMA_DIR}/ "
          f"(model: {config.EMBED_MODEL}, dim: {len(vectors[0])})")


if __name__ == "__main__":
    main()
