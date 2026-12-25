"""Open one record in Chroma with collection.get() and print every field that is stored.

Usage:
  python inspect_chunk.py                                   # first record in the main index
  python inspect_chunk.py northwind_employee_handbook_p1_c0 # one record by chunk_id
  python inspect_chunk.py --source aquapure_x200_user_manual.pdf --page 2   # filter by metadata
  python inspect_chunk.py --db eval_db --collection cs500-ov50-bge-m3       # an evaluate.py index
  (inside Docker the main index is read through the Chroma server, see config.chroma_client)

What each field is for: notes/ban-ghi-chroma.md
"""
import argparse
import math

import chromadb

import config


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("chunk_id", nargs="?", help="e.g. northwind_employee_handbook_p1_c0")
    ap.add_argument("--source", help="file name, e.g. northwind_employee_handbook.pdf")
    ap.add_argument("--page", type=int)
    ap.add_argument("--section-no", type=int, help=".docx only: section number, the N of <file>_sN_c0")
    ap.add_argument("--db", default=None, help="folder of another index, e.g. eval_db")
    ap.add_argument("--collection", default=config.COLLECTION)
    args = ap.parse_args()

    client = chromadb.PersistentClient(path=args.db) if args.db else config.chroma_client()
    col = client.get_collection(args.collection)

    where = {}
    if args.source:
        where["source"] = args.source
    if args.page is not None:
        where["page"] = args.page
    if args.section_no is not None:
        where["section_no"] = args.section_no
    if len(where) > 1:
        where = {"$and": [{k: v} for k, v in where.items()]}

    res = col.get(
        ids=[args.chunk_id] if args.chunk_id else None,
        where=where or None,
        limit=1,
        include=["documents", "metadatas", "embeddings"],
    )
    if len(res["ids"]) == 0:
        raise SystemExit("No record found. List some ids with:  python inspect_chunk.py  (no arguments)")

    vec = [float(x) for x in res["embeddings"][0]]  # numpy array -> plain floats
    print(f"collection : {col.name}  ({col.count()} records)")
    print(f"collection metadata: {col.metadata}")
    print("-" * 70)
    print(f"id         : {res['ids'][0]}")
    print(f"metadata   : {res['metadatas'][0]}")
    print(f"document   : ({len(res['documents'][0])} chars)\n{res['documents'][0]}")
    print(f"embedding  : {len(vec)} numbers, first 8 = {[round(x, 4) for x in vec[:8]]}")
    print(f"             length (L2 norm) = {math.sqrt(sum(x * x for x in vec)):.4f}")
    print("-" * 70)
    print("Some other ids:", col.get(limit=5, include=[])["ids"])


if __name__ == "__main__":
    main()
