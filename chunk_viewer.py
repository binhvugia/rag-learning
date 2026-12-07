"""Web page to review the chunks stored in Chroma: browse by file and page, search by keyword
or by meaning, open one chunk to see its neighbours and the overlap between them.

Run with Docker:  docker compose up --build   -> http://localhost:8501  (Chroma API: http://localhost:8000)
Run without:      python chunk_viewer.py      -> http://localhost:8501  (reads chroma_db/ directly)

Settings (environment variables, all optional):
  CHROMA_HOST / CHROMA_PORT   use a Chroma server instead of the chroma_db/ folder
  OLLAMA_URL                  where Ollama runs, for the "search by meaning" box
  HOST / PORT                 address of this web page (default 127.0.0.1:8501)
"""
import html
import os
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import config
import llm

PAGE_SIZE = 50
_cache = {}


def collection():
    if "col" not in _cache:
        try:
            _cache["col"] = config.chroma_client().get_collection(config.COLLECTION)
        except Exception as e:
            raise SystemExit(f"Cannot open collection '{config.COLLECTION}': {e}. Run ingest.py + embed_store.py first.")
    return _cache["col"]


def all_chunks():
    """Every chunk, sorted by file, page and position (974 chunks fit easily in memory)."""
    if "rows" not in _cache:
        res = collection().get(include=["documents", "metadatas"])
        rows = [{"id": i, "text": d, **m} for i, d, m in zip(res["ids"], res["documents"], res["metadatas"])]
        rows.sort(key=lambda r: (r["source"], r["page"], r["chunk"]))
        _cache["rows"] = rows
        _cache["by_id"] = {r["id"]: n for n, r in enumerate(rows)}
    return _cache["rows"]


def overlap_len(prev, cur):
    """Length of the longest end of `prev` that is repeated at the start of `cur`."""
    for k in range(min(len(prev), len(cur)), 0, -1):
        if prev.endswith(cur[:k]):
            return k
    return 0


def esc(s):
    return html.escape(str(s))


CSS = """
body{font-family:system-ui,Segoe UI,sans-serif;margin:24px;color:#1f2328;background:#fff}
h1{font-size:20px;margin:0 0 4px} .sub{color:#59636e;margin:0 0 16px}
form{display:flex;flex-wrap:wrap;gap:8px;align-items:end;margin-bottom:16px;padding:12px;background:#f6f8fa;border-radius:8px}
label{display:flex;flex-direction:column;font-size:12px;color:#59636e;gap:2px}
input,select,button{font:inherit;padding:6px 8px;border:1px solid #d1d9e0;border-radius:6px}
button{background:#1f6feb;color:#fff;border:0;cursor:pointer}
table{border-collapse:collapse;width:100%} th,td{border-bottom:1px solid #d1d9e0;padding:8px;vertical-align:top;text-align:left}
th{font-size:12px;color:#59636e} td.t{white-space:pre-wrap;font-size:13px;line-height:1.45}
td.id{font-family:ui-monospace,Consolas,monospace;font-size:12px;white-space:nowrap}
mark{background:#fff3b0} .ov{background:#d9f2ff} a{color:#0969da;text-decoration:none}
.box{border:1px solid #d1d9e0;border-radius:8px;padding:12px;margin:12px 0;white-space:pre-wrap;line-height:1.5}
.meta{font-family:ui-monospace,Consolas,monospace;font-size:12px;color:#59636e}
.err{background:#ffebe9;padding:10px;border-radius:6px}
"""


def page(title, body):
    return (f"<!doctype html><html lang='vi'><meta charset='utf-8'><title>{esc(title)}</title>"
            f"<style>{CSS}</style><body>{body}</body></html>")


def highlight(text, word):
    t = esc(text)
    if word:
        w = esc(word)
        i = t.lower().find(w.lower())
        while i >= 0:
            t = t[:i] + "<mark>" + t[i:i + len(w)] + "</mark>" + t[i + len(w):]
            i = t.lower().find(w.lower(), i + len(w) + 13)
    return t


def list_view(q):
    rows = all_chunks()
    files = sorted({r["source"] for r in rows})
    src, pg, word, sem = q.get("source", ""), q.get("page", ""), q.get("q", "").strip(), q.get("s", "").strip()
    k = int(q.get("k") or config.TOP_K)
    start = int(q.get("start") or 0)
    error, scores = "", {}

    if sem:  # search by meaning, exactly like query.py
        try:
            res = collection().query(query_embeddings=llm.embed([sem]), n_results=k,
                                     include=["distances"])
            scores = {i: 1 - d for i, d in zip(res["ids"][0], res["distances"][0])}
            hits = sorted((rows[_cache["by_id"][i]] for i in scores), key=lambda r: -scores[r["id"]])
        except BaseException as e:  # llm.embed exits on connection errors
            error, hits = f"Không gọi được Ollama ({config.OLLAMA_URL}): {e}", []
    else:
        hits = [r for r in rows
                if (not src or r["source"] == src)
                and (not pg or str(r["page"]) == pg)
                and (not word or word.lower() in r["text"].lower())]

    opts = "".join(f"<option {'selected' if f == src else ''}>{esc(f)}</option>" for f in files)
    lengths = [len(r["text"]) for r in rows]
    meta = collection().metadata or {}
    head = (f"<h1>Chunk viewer: {esc(config.COLLECTION)}</h1>"
            f"<p class='sub'>{len(rows)} chunk · {len(files)} file · độ dài TB {sum(lengths) // len(lengths)} ký tự "
            f"(min {min(lengths)}, max {max(lengths)}) · model {esc(meta.get('embedding_model', '?'))}, "
            f"chunk_size {esc(meta.get('chunk_size', '?'))}, overlap {esc(meta.get('overlap', '?'))}</p>"
            f"<form><label>File<select name='source'><option value=''>Tất cả</option>{opts}</select></label>"
            f"<label>Trang<input name='page' size='4' value='{esc(pg)}'></label>"
            f"<label>Có chứa từ<input name='q' value='{esc(word)}'></label>"
            f"<button>Lọc</button></form>"
            f"<form><label style='flex:1'>Tìm theo nghĩa (giống query.py)<input name='s' value='{esc(sem)}' "
            f"placeholder='Nhập câu hỏi...'></label><label>top_k<input name='k' size='3' value='{k}'></label>"
            f"<button>Tìm</button></form>")
    if error:
        head += f"<p class='err'>{esc(error)}</p>"

    shown = hits[start:start + PAGE_SIZE]
    trs = "".join(
        f"<tr><td class='id'><a href='/chunk/{urllib.parse.quote(r['id'])}'>{esc(r['id'])}</a>"
        + (f"<br>score {scores[r['id']]:.3f}" if r["id"] in scores else "")
        + f"</td><td>{esc(r['source'])}<br>trang {r['page']} · c{r['chunk']}{' · OCR' if r.get('ocr') else ''}"
          f"<br>{len(r['text'])} ký tự</td><td class='t'>{highlight(r['text'], word)}</td></tr>"
        for r in shown)
    nav = ""
    if len(hits) > PAGE_SIZE:
        base = {key: v for key, v in q.items() if key != "start"}
        if start > 0:
            nav += f"<a href='/?{urllib.parse.urlencode({**base, 'start': max(0, start - PAGE_SIZE)})}'>← Trước</a> "
        if start + PAGE_SIZE < len(hits):
            nav += f"<a href='/?{urllib.parse.urlencode({**base, 'start': start + PAGE_SIZE})}'>Sau →</a>"
    body = (head + f"<p>{len(hits)} kết quả, hiện {start + 1 if shown else 0}–{start + len(shown)}. {nav}</p>"
            f"<table><tr><th>chunk_id</th><th>Nguồn</th><th>Nội dung</th></tr>{trs}</table><p>{nav}</p>")
    return page("Chunk viewer", body)


def detail_view(cid):
    rows = all_chunks()
    n = _cache["by_id"].get(cid)
    if n is None:
        return page("Not found", f"<p class='err'>Không có chunk {esc(cid)}</p><p><a href='/'>← Danh sách</a></p>")
    r = rows[n]
    prev = rows[n - 1] if n > 0 and rows[n - 1]["source"] == r["source"] else None
    nxt = rows[n + 1] if n + 1 < len(rows) and rows[n + 1]["source"] == r["source"] else None
    vec = collection().get(ids=[cid], include=["embeddings"])["embeddings"][0]
    vec = [float(x) for x in vec]

    text = esc(r["text"])
    ov_prev = overlap_len(prev["text"], r["text"]) if prev and prev["page"] == r["page"] else 0
    ov_next = overlap_len(r["text"], nxt["text"]) if nxt and nxt["page"] == r["page"] else 0
    t = r["text"]
    parts = [("ov", t[:ov_prev]), ("", t[ov_prev:len(t) - ov_next]), ("ov", t[len(t) - ov_next:] if ov_next else "")]
    text = "".join(f"<span class='ov'>{esc(s)}</span>" if c and s else esc(s) for c, s in parts)

    def link(x, label):
        return f"<a href='/chunk/{urllib.parse.quote(x['id'])}'>{label} {esc(x['id'])}</a>" if x else ""

    body = (f"<p><a href='/?source={urllib.parse.quote(r['source'])}&page={r['page']}'>← Các chunk cùng trang</a> · "
            f"<a href='/'>Tất cả</a></p><h1>{esc(cid)}</h1>"
            f"<p class='meta'>id: {esc(cid)}<br>metadata: source={esc(r['source'])}, page={r['page']}, "
            f"chunk={r['chunk']}, ocr={r.get('ocr', False)}<br>document: {len(t)} ký tự<br>"
            f"embedding: {len(vec)} số, 8 số đầu = {[round(x, 4) for x in vec[:8]]}, "
            f"độ dài = {sum(x * x for x in vec) ** 0.5:.4f}</p>"
            f"<p>{link(prev, '← Chunk trước:')}<br>{link(nxt, 'Chunk sau →:')}</p>"
            f"<p class='sub'>Phần nền xanh là phần lặp lại với chunk liền trước / liền sau cùng trang (overlap): "
            f"đầu {ov_prev} ký tự, cuối {ov_next} ký tự.</p><div class='box'>{text}</div>")
    return page(cid, body)


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urllib.parse.urlparse(self.path)
        q = dict(urllib.parse.parse_qsl(url.query))
        try:
            if url.path == "/":
                out, code = list_view(q), 200
            elif url.path.startswith("/chunk/"):
                out, code = detail_view(urllib.parse.unquote(url.path[len("/chunk/"):])), 200
            else:
                out, code = page("404", "<p>Not found</p>"), 404
        except BaseException as e:
            out, code = page("Error", f"<p class='err'>{esc(type(e).__name__)}: {esc(e)}</p>"), 500
        data = out.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


def main():
    host, port = os.environ.get("HOST", "127.0.0.1"), int(os.environ.get("PORT", "8501"))
    print(f"Loading chunks from {'Chroma server ' + config.CHROMA_HOST if config.CHROMA_HOST else config.CHROMA_DIR + '/'} ...")
    print(f"{len(all_chunks())} chunks loaded. Open http://localhost:{port}  (Ctrl+C to stop)")
    ThreadingHTTPServer((host, port), Handler).serve_forever()


if __name__ == "__main__":
    main()
