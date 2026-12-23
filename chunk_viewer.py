"""Web page to ask questions and to review the chunks stored in Chroma.

  /docs       the documents in docs/, and a form to add a new PDF (saved to docs/ and indexed at once)
  /ask        ask a question: answer + sources, same pipeline as query.py, logged to runs/
  /api/ask    the same as JSON: GET /api/ask?q=... or POST {"question": "..."}
  /           browse one index: filter by file / page / keyword, search by meaning
  /chunk/ID   one chunk: metadata, vector, neighbours and the overlap with them
  /compare    how every index (main + the evaluate.py indexes in eval_db/) cuts the same page
  /usage      which chunks were retrieved, read from the run logs in runs/ (query.py and evaluate.py)
  /run/NAME   one run: every question, the chunks retrieved for it and the answer

Run with Docker:  docker compose up -d   -> http://localhost:8501
Run without:      python chunk_viewer.py -> http://localhost:8501

The main index is opened like the other scripts (config.chroma_client: the Chroma server in Docker,
the chroma_db/ folder on Windows). The test indexes are read from the eval_db/ folder.
"""
import html
import json
import os
import re
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import yaml

import config
import llm
import query
from run_log import RunLog

EVAL_DB = "eval_db"
PAGE_SIZE = 50
_cache = {}
_request = threading.local()  # path of the page being built, to highlight it in the menu

MENU = [("/ask", "Hỏi đáp", ("/ask",)),
        ("/docs", "Tài liệu", ("/docs",)),
        ("/compare", "So sánh cách cắt giữa các index", ("/compare",)),
        ("/", "Tìm chunk", ("/", "/chunk/")),
        ("/usage", "Chunk đã được dùng (log)", ("/usage", "/run/"))]


# ---------------------------------------------------------------- data
def index_names():
    """Main index first, then the evaluate.py indexes (cs300-..., cs500-..., cs1000-...)."""
    names = [config.COLLECTION]
    if Path(EVAL_DB, "chroma.sqlite3").exists():
        import chromadb
        cols = chromadb.PersistentClient(path=EVAL_DB).list_collections()
        names += sorted((c if isinstance(c, str) else c.name for c in cols),
                        key=lambda n: int(n[2:n.index("-")]) if n.startswith("cs") else 0)
    return names


def collection(name):
    if ("col", name) not in _cache:
        try:
            if name == config.COLLECTION:
                col = config.chroma_client().get_collection(name)
            else:
                import chromadb
                col = chromadb.PersistentClient(path=EVAL_DB).get_collection(name)
        except Exception as e:
            raise SystemExit(f"Cannot open index '{name}': {e}")
        _cache[("col", name)] = col
    return _cache[("col", name)]


def all_chunks(name):
    """Every chunk of one index, sorted by file, page and position."""
    if ("rows", name) not in _cache:
        res = collection(name).get(include=["documents", "metadatas"])
        rows = [{"id": i, "text": d, **m} for i, d, m in zip(res["ids"], res["documents"], res["metadatas"])]
        rows.sort(key=lambda r: (r["source"], unit(r), r["chunk"]))
        _cache[("rows", name)] = rows
        _cache[("by_id", name)] = {r["id"]: n for n, r in enumerate(rows)}
    return _cache[("rows", name)]


def unit(r):
    """The part of the file a chunk was cut from: page number (PDF) or section number (.docx)."""
    return r["page"] if r.get("page") is not None else r.get("section_no", 0)


def place(r):
    """'trang 3', or 'mục "2. Quyền lợi > 2.1 Nghỉ phép"' for a .docx."""
    if r.get("page") is not None:
        return f"trang {r['page']}"
    return f"mục \"{r['section']}\"" if r.get("section") else "đầu tài liệu"


def overlap_len(prev, cur):
    """Length of the longest end of `prev` that is repeated at the start of `cur`."""
    for k in range(min(len(prev), len(cur)), 0, -1):
        if prev.endswith(cur[:k]):
            return k
    return 0


def marked(rows, i):
    """Text of rows[i] with the overlap with its neighbours (same page) highlighted."""
    r, t = rows[i], rows[i]["text"]
    same = lambda j: 0 <= j < len(rows) and rows[j]["source"] == r["source"] and unit(rows[j]) == unit(r)
    a = overlap_len(rows[i - 1]["text"], t) if same(i - 1) else 0
    b = overlap_len(t, rows[i + 1]["text"]) if same(i + 1) else 0
    b = min(b, len(t) - a)
    return (f"<span class='ov'>{esc(t[:a])}</span>" if a else "") + esc(t[a:len(t) - b]) + \
           (f"<span class='ov'>{esc(t[len(t) - b:])}</span>" if b else ""), a, b


# ---------------------------------------------------------------- run logs (runs/)
def load_runs():
    """Every run folder in runs/, newest first: settings, index used and the logged questions."""
    runs = []
    base = Path(config.RUNS_DIR)
    for d in sorted(base.glob("*"), reverse=True) if base.exists() else []:
        if not (d / "log.jsonl").exists():
            continue
        cfg = yaml.safe_load((d / "config.yaml").read_text(encoding="utf-8")) if (d / "config.yaml").exists() else {}
        run = (cfg or {}).get("run", {})
        records = [json.loads(line) for line in (d / "log.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
        summary = json.loads((d / "summary.json").read_text(encoding="utf-8")) if (d / "summary.json").exists() else None
        runs.append({"name": d.name, "kind": run.get("kind", "?"), "command": run.get("command", ""),
                     "index": (run.get("index") or {}).get("collection", config.COLLECTION),
                     "cfg": cfg or {}, "records": records, "summary": summary,
                     "started": str(run.get("started_at") or ""), "mtime": (d / "log.jsonl").stat().st_mtime})
    # Newest first by the start time written inside the log (config.yaml -> run.started_at), which does not
    # change when runs/ is copied or cloned from GitHub; the folder name is the fallback.
    runs.sort(key=lambda r: (r["started"] or r["name"].replace("_", "T")[:19]), reverse=True)
    return runs


def usage(index, runs=None):
    """chunk_id -> list of times it was retrieved from `index`: (run, question no., question, rank, score)."""
    used = {}
    for r in runs if runs is not None else load_runs():
        # eval_retrieval / judge logs re-use the chunks of an evaluate run: counting them again would double the usage
        if r["index"] != index or r["kind"] in ("eval_retrieval", "judge"):
            continue
        for rec in r["records"]:
            for h in rec.get("retrieved", []):
                used.setdefault(h["chunk_id"], []).append(
                    (r["name"], rec.get("n"), rec.get("question", ""), h.get("rank"), h.get("score")))
    return used


def run_time(name):
    """Folder name 2026-12-07_14-36-46 -> '14:36:46 07/12/2026' for display.
    Folders keep the year-first name so they sort by time in File Explorer and on GitHub."""
    from datetime import datetime
    try:
        shown = datetime.strptime(name[:19], "%Y-%m-%d_%H-%M-%S").strftime("%H:%M:%S %d/%m/%Y")
    except ValueError:
        return name
    return shown + (f" ({name[20:]})" if len(name) > 19 else "")


def run_link(name, anchor=""):
    return f"<a class='mono' href='/run/{esc(name)}{anchor}' title='runs/{esc(name)}'>{esc(run_time(name))}</a>"


def chunk_link(cid, index):
    return f"<a class='mono' href='{url('/chunk/' + urllib.parse.quote(cid), index=index)}'>{esc(cid)}</a>"


# ---------------------------------------------------------------- html
def esc(s):
    return html.escape(str(s))


def url(path, **params):
    return path + ("?" + urllib.parse.urlencode({k: v for k, v in params.items() if v not in ("", None)}) if params else "")


CSS = """
body{font-family:system-ui,Segoe UI,sans-serif;margin:24px;color:#1f2328;background:#fff}
h1{font-size:20px;margin:0 0 4px} h2{font-size:16px;margin:16px 0 6px} .sub{color:#59636e;margin:0 0 16px}
nav{margin-bottom:12px} nav a{margin-right:14px;padding-bottom:3px}
nav a.active{font-weight:700;color:#1f2328;border-bottom:2px solid #1f6feb}
form{display:flex;flex-wrap:wrap;gap:8px;align-items:end;margin-bottom:12px;padding:12px;background:#f6f8fa;border-radius:8px}
label{display:flex;flex-direction:column;font-size:12px;color:#59636e;gap:2px}
input,select,button{font:inherit;padding:6px 8px;border:1px solid #d1d9e0;border-radius:6px}
button{background:#1f6feb;color:#fff;border:0;cursor:pointer}
table{border-collapse:collapse;width:100%} th,td{border-bottom:1px solid #d1d9e0;padding:8px;vertical-align:top;text-align:left}
th{font-size:12px;color:#59636e} td.t{white-space:pre-wrap;font-size:13px;line-height:1.45}
td.id,.mono{font-family:ui-monospace,Consolas,monospace;font-size:12px}
a.btn{display:inline-block;background:#1f6feb;color:#fff;padding:8px 14px;border-radius:6px;margin-top:8px}
details summary{cursor:pointer;color:#0969da;font-size:13px} details .t{white-space:pre-wrap;font-size:13px;line-height:1.45;margin-top:6px}
mark{background:#fff3b0} .ov{background:#d9f2ff} a{color:#0969da;text-decoration:none}
.box{border:1px solid #d1d9e0;border-radius:8px;padding:10px;margin:8px 0;white-space:pre-wrap;line-height:1.45;font-size:13px}
.meta{font-family:ui-monospace,Consolas,monospace;font-size:12px;color:#59636e}
.cols{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:16px}
.err{background:#ffebe9;padding:10px;border-radius:6px}
"""


def page(title, body):
    path = getattr(_request, "path", "")
    def active(prefixes):
        return any(path == pf if pf == "/" else path.startswith(pf) for pf in prefixes)
    nav = "<nav>" + "".join(f"<a href='{href}' class='{'active' if active(pf) else ''}'>{label}</a>"
                            for href, label, pf in MENU) + "</nav>"
    return (f"<!doctype html><html lang='vi'><meta charset='utf-8'><title>{esc(title)}</title>"
            f"<style>{CSS}</style><body>{nav}{body}</body></html>")


def highlight(text, word):
    t = esc(text)
    if word:
        w = esc(word)
        i = t.lower().find(w.lower())
        while i >= 0:
            t = t[:i] + "<mark>" + t[i:i + len(w)] + "</mark>" + t[i + len(w):]
            i = t.lower().find(w.lower(), i + len(w) + 13)
    return t


def index_label(name):
    """Short display name: the main index is 'Mặc định', a test index is 'chunk/overlap', e.g. '300/30'.
    The real collection name stays in the URL and in the tooltip."""
    if name == config.COLLECTION:
        return "Mặc định"
    m = re.match(r"cs(\d+)-ov(\d+)", name)
    return f"{m.group(1)}/{m.group(2)}" if m else name


def index_tag(name):
    return f"<span title='{esc(name)}'>{esc(index_label(name))}</span>"


def index_select(current):
    opts = "".join(f"<option value='{esc(n)}' title='{esc(n)}' {'selected' if n == current else ''}>"
                   f"{esc(index_label(n))}{'' if n == config.COLLECTION else ' (thử nghiệm)'}</option>"
                   for n in index_names())
    return f"<label>Index<select name='index'>{opts}</select></label>"


# ---------------------------------------------------------------- pages
def list_view(q):
    idx = q.get("index") or config.COLLECTION
    rows = all_chunks(idx)
    by_id = _cache[("by_id", idx)]
    files = sorted({r["source"] for r in rows})
    src, pg, word, sem = q.get("source", ""), q.get("page", ""), q.get("q", "").strip(), q.get("s", "").strip()
    k = int(q.get("k") or config.TOP_K)
    start = int(q.get("start") or 0)
    error, scores = "", {}

    if sem:  # search by meaning, exactly like query.py
        try:
            res = collection(idx).query(query_embeddings=llm.embed([sem]), n_results=k, include=["distances"])
            scores = {i: 1 - d for i, d in zip(res["ids"][0], res["distances"][0])}
            hits = sorted((rows[by_id[i]] for i in scores), key=lambda r: -scores[r["id"]])
        except BaseException as e:  # llm.embed exits on connection errors
            error, hits = f"Không gọi được Ollama ({config.OLLAMA_URL}): {e}", []
    else:
        hits = [r for r in rows
                if (not src or r["source"] == src)
                and (not pg or str(unit(r)) == pg)
                and (not word or word.lower() in r["text"].lower())]

    opts = "".join(f"<option {'selected' if f == src else ''}>{esc(f)}</option>" for f in files)
    lengths = [len(r["text"]) for r in rows]
    meta = collection(idx).metadata or {}
    head = (f"<h1>Tìm chunk: index {index_tag(idx)}</h1>"
            f"<p class='sub'>{len(rows)} chunk · {len(files)} file · độ dài TB {sum(lengths) // len(lengths)} ký tự "
            f"(min {min(lengths)}, max {max(lengths)}) · model {esc(meta.get('embedding_model', '?'))}, "
            f"chunk_size {esc(meta.get('chunk_size', '?'))}, overlap {esc(meta.get('overlap', '?'))}</p>"
            f"<form>{index_select(idx)}<label>File<select name='source'><option value=''>Tất cả</option>{opts}</select></label>"
            f"<label title='File .docx: số thứ tự mục'>Trang / mục số<input name='page' size='4' value='{esc(pg)}'></label>"
            f"<label>Có chứa từ<input name='q' value='{esc(word)}'></label><button>Lọc</button></form>"
            f"<form><input type='hidden' name='index' value='{esc(idx)}'>"
            f"<label style='flex:1'>Tìm theo nghĩa trong index này (giống query.py)<input name='s' value='{esc(sem)}' "
            f"placeholder='Nhập câu hỏi...'></label><label>top_k<input name='k' size='3' value='{k}'></label>"
            f"<button>Tìm</button></form>")
    if error:
        head += f"<p class='err'>{esc(error)}</p>"

    shown = hits[start:start + PAGE_SIZE]
    used = usage(idx)
    trs = "".join(
        f"<tr><td class='id'><a href='{url('/chunk/' + urllib.parse.quote(r['id']), index=idx)}'>{esc(r['id'])}</a>"
        + (f"<br>score {scores[r['id']]:.3f}" if r["id"] in scores else "")
        + f"</td><td>{esc(r['source'])}<br>{esc(place(r))} · c{r['chunk']}{' · OCR' if r.get('ocr') else ''}"
          f"<br>{len(r['text'])} ký tự<br><a href='{url('/compare', source=r['source'], page=unit(r), index='all')}'>so sánh trang này</a>"
          f"</td><td>{len(used.get(r['id'], [])) or ''}</td><td class='t'>{highlight(r['text'], word)}</td></tr>"
        for r in shown)
    nav = ""
    if len(hits) > PAGE_SIZE:
        base = {key: v for key, v in q.items() if key != "start"}
        if start > 0:
            nav += f"<a href='{url('/', **base, start=max(0, start - PAGE_SIZE))}'>← Trước</a> "
        if start + PAGE_SIZE < len(hits):
            nav += f"<a href='{url('/', **base, start=start + PAGE_SIZE)}'>Sau →</a>"
    body = (head + f"<p>{len(hits)} kết quả, hiện {start + 1 if shown else 0}–{start + len(shown)}. {nav}</p>"
            f"<table><tr><th>chunk_id</th><th>Nguồn</th><th title='Số lần được lấy ra trong các log ở runs/'>Đã dùng</th>"
            f"<th>Nội dung</th></tr>{trs}</table><p>{nav}</p>")
    return page("Tìm chunk", body)


def detail_view(cid, q):
    idx = q.get("index") or config.COLLECTION
    rows = all_chunks(idx)
    n = _cache[("by_id", idx)].get(cid)
    if n is None:
        return page("Not found", f"<p class='err'>Không có chunk {esc(cid)} trong index {esc(index_label(idx))}</p>")
    r = rows[n]
    prev = rows[n - 1] if n > 0 and rows[n - 1]["source"] == r["source"] else None
    nxt = rows[n + 1] if n + 1 < len(rows) and rows[n + 1]["source"] == r["source"] else None
    vec = [float(x) for x in collection(idx).get(ids=[cid], include=["embeddings"])["embeddings"][0]]
    text, a, b = marked(rows, n)

    def link(x, label):
        return f"<a href='{url('/chunk/' + urllib.parse.quote(x['id']), index=idx)}'>{label} {esc(x['id'])}</a>" if x else ""

    body = (f"<p><a href='{url('/', index=idx, source=r['source'], page=unit(r))}'>← Các chunk cùng trang</a> · "
            f"<a href='{url('/compare', source=r['source'], page=unit(r), index='all')}'>So sánh trang này giữa các index</a></p>"
            f"<h1>{esc(cid)}</h1><p class='sub'>Index: {index_tag(idx)}</p>"
            f"<p class='meta'>id: {esc(cid)}<br>metadata: source={esc(r['source'])}, {esc(place(r))}, "
            f"chunk={r['chunk']}, ocr={r.get('ocr', False)}<br>document: {len(r['text'])} ký tự<br>"
            f"embedding: {len(vec)} số, 8 số đầu = {[round(x, 4) for x in vec[:8]]}, "
            f"độ dài = {sum(x * x for x in vec) ** 0.5:.4f}</p>"
            f"<p>{link(prev, '← Chunk trước:')}<br>{link(nxt, 'Chunk sau →:')}</p>"
            f"<p class='sub'>Nền xanh: phần lặp lại với chunk liền trước / liền sau cùng trang (overlap): "
            f"đầu {a} ký tự, cuối {b} ký tự.</p><div class='box'>{text}</div>")
    uses = usage(idx).get(cid, [])
    rows_html = "".join(f"<tr><td>{run_link(run, f'#q{n}')}</td><td>{n}</td>"
                        f"<td>{esc(question)}</td><td>{rank}</td><td>{score}</td></tr>"
                        for run, n, question, rank, score in uses)
    body += (f"<h2>Đã được lấy ra {len(uses)} lần (theo log trong runs/)</h2>"
             + (f"<table><tr><th>Thời gian</th><th>Câu</th><th>Câu hỏi</th><th>Hạng</th><th>Score</th></tr>{rows_html}</table>"
                if uses else "<p class='sub'>Chưa có câu hỏi nào lấy chunk này.</p>"))
    return page(cid, body)


def compare_view(q):
    """Same page, cut by every index side by side."""
    names = index_names()
    main_rows = all_chunks(config.COLLECTION)
    files = sorted({r["source"] for r in main_rows})
    src = q.get("source") or "northwind_employee_handbook.pdf"
    if src not in files:
        src = files[0]
    pages = sorted({unit(r) for r in main_rows if r["source"] == src})
    pg = int(q.get("page") or pages[0])
    chosen = q.get("index", "")  # "" = nothing chosen yet, "all" = every index side by side
    shown_names = [n for n in names if chosen == "all" or n == chosen]

    summary, cols = "", ""
    for name in names:
        rows = all_chunks(name)
        meta = collection(name).metadata or {}
        lengths = [len(r["text"]) for r in rows]
        summary += (f"<tr><td><a href='{url('/', index=name)}' title='{esc(name)}'>{esc(index_label(name))}</a></td>"
                    f"<td>{'chính' if name == config.COLLECTION else 'thử nghiệm'}</td>"
                    f"<td>{esc(meta.get('chunk_size', '?'))} / {esc(meta.get('overlap', '?'))}</td><td>{len(rows)}</td>"
                    f"<td>{sum(lengths) // len(lengths)}</td><td>{min(lengths)}–{max(lengths)}</td></tr>")
        if name not in shown_names:
            continue
        idxs = [i for i, r in enumerate(rows) if r["source"] == src and unit(r) == pg]
        boxes = ""
        for i in idxs:
            text, a, b = marked(rows, i)
            boxes += (f"<div class='box'><a class='mono' href='{url('/chunk/' + urllib.parse.quote(rows[i]['id']), index=name)}'>"
                      f"{esc(rows[i]['id'])}</a> · {len(rows[i]['text'])} ký tự\n{text}</div>")
        cols += (f"<div><h2>{index_tag(name)}</h2><p class='sub'>chunk {esc(meta.get('chunk_size', '?'))} / overlap "
                 f"{esc(meta.get('overlap', '?'))}: trang này thành {len(idxs)} chunk</p>{boxes or '<p>Không có chunk</p>'}</div>")

    fopts = "".join(f"<option {'selected' if f == src else ''}>{esc(f)}</option>" for f in files)
    popts = "".join(f"<option {'selected' if p == pg else ''}>{p}</option>" for p in pages)
    iopts = (f"<option value='all' {'selected' if chosen == 'all' else ''}>Tất cả (so sánh cạnh nhau)</option>"
             + "".join(f"<option value='{esc(n)}' title='{esc(n)}' {'selected' if n == chosen else ''}>"
                       f"{esc(index_label(n))}</option>" for n in names))
    keep_index = f"<input type='hidden' name='index' value='{esc(chosen)}'>" if chosen else ""
    keep_page = (f"<input type='hidden' name='source' value='{esc(src)}'>"
                 f"<input type='hidden' name='page' value='{pg}'>")
    if not chosen:
        cols = ("<p class='sub'>Chọn cách chia chunk ở dòng trên rồi bấm <b>Xem cách chia</b> "
                "để hiện các chunk của trang này.</p>")
    body = (f"<h1>So sánh cách cắt chunk giữa các index</h1>"
            f"<p class='sub'>Cùng một trang tài liệu, mỗi index cắt thành bao nhiêu chunk, mỗi chunk dài bao nhiêu, "
            f"cắt ở đâu. Nền xanh là phần overlap.</p>"
            f"<table><tr><th>Index</th><th>Loại</th><th>chunk / overlap</th><th>Số chunk</th><th>Độ dài TB</th>"
            f"<th>Min–max</th></tr>{summary}</table>"
            f"<form style='margin-top:16px'>{keep_index}<label>File<select name='source'>{fopts}</select></label>"
            f"<label title='File .docx: số thứ tự mục'>Trang / mục số<select name='page'>{popts}</select></label><button>Chọn trang</button></form>"
            f"<form>{keep_page}<label>Cách chia chunk<select name='index'>{iopts}</select></label>"
            f"<button>Xem cách chia</button></form>"
            f"<p class='sub'>Đang xem: {esc(src)}, trang {pg}</p>"
            f"<div class='cols'>{cols}</div>")
    return page("So sánh index", body)


def usage_view(q):
    runs = load_runs()
    idx = q.get("index") or config.COLLECTION
    rows = all_chunks(idx)
    used = usage(idx, runs)

    run_rows = ""
    for r in runs:
        s, c = r["summary"], r["cfg"]
        result = run_summary_line(s).replace("<br>kết quả: ", "")
        run_rows += (f"<tr><td>{run_link(r['name'])}</td><td>{esc(r['kind'])}</td>"
                     f"<td>{index_tag(r['index'])}</td><td>{c.get('chunk_size', '?')}/{c.get('overlap', '?')}, "
                     f"top_k {c.get('top_k', '?')}, prompt {esc(c.get('prompt_version', '?'))}</td>"
                     f"<td>{len(r['records'])}</td><td>{esc(result)}</td></tr>")
    run_rows = run_rows or "<tr><td colspan=6>Chưa có lần chạy nào</td></tr>"

    per_file = {}
    for r in rows:
        f = per_file.setdefault(r["source"], [0, 0, 0])
        f[0] += 1
        if r["id"] in used:
            f[1] += 1
            f[2] += len(used[r["id"]])
    file_rows = "".join(f"<tr><td><a href='{url('/', index=idx, source=src)}'>{esc(src)}</a></td><td>{n}</td>"
                        f"<td>{u}</td><td>{times}</td></tr>"
                        for src, (n, u, times) in sorted(per_file.items(), key=lambda x: -x[1][2]))
    top = sorted(used.items(), key=lambda x: -len(x[1]))[:30]
    top_rows = "".join(f"<tr><td>{chunk_link(cid, idx)}</td><td>{len(u)}</td>"
                       f"<td>{'<br>'.join(sorted({esc(x[2][:90]) for x in u}))}</td></tr>" for cid, u in top)

    body = (f"<h1>Chunk đã được dùng</h1><p class='sub'>Đọc từ {len(runs)} lần chạy trong runs/. Mỗi lần hỏi, "
            f"top_k chunk được lấy ra để đưa cho LLM; trang này đếm các chunk đó.</p>"
            f"<h2>Các lần chạy</h2><table><tr><th>Thời gian</th><th>Loại</th><th>Index</th><th>Cấu hình</th>"
            f"<th>Số câu</th><th>Kết quả</th></tr>{run_rows}</table>"
            f"<form style='margin-top:16px'>{index_select(idx)}<button>Xem</button></form>"
            f"<h2>Theo tài liệu, index {index_tag(idx)}</h2><p class='sub'>{sum(1 for r in rows if r['id'] in used)} / {len(rows)} chunk đã từng được lấy ra.</p>"
            f"<table><tr><th>File</th><th>Số chunk</th><th>Số chunk đã dùng</th><th>Số lần được lấy</th></tr>{file_rows}</table>"
            f"<h2>Chunk được lấy nhiều nhất</h2><table><tr><th>chunk_id</th><th>Số lần</th><th>Câu hỏi</th></tr>"
            f"{top_rows or '<tr><td colspan=3>Chưa có</td></tr>'}</table>")
    return page("Chunk đã được dùng", body)


def run_summary_line(s):
    """One line of results for the header of a run page; each kind of run has its own summary keys."""
    if not s:
        return ""
    parts = []
    if "answer_ok" in s:
        parts.append(f"truy xuất {s.get('retrieval_ok')}, trả lời {s.get('answer_ok')}, câu sai {s.get('wrong_ids')}")
    if "mrr" in s:
        k = s.get("top_k")
        parts.append(f"hit@1 {s.get('hit@1')}, hit@{k} {s.get(f'hit@{k}')}, MRR {s.get('mrr')}, "
                     f"precision@{k} {s.get(f'precision@{k}')}, câu trượt {s.get('missed_ids')}")
    for mode, m in (s.get("modes") or {}).items():
        parts.append(f"giám khảo {mode}-shot: correct {m.get('correct_rate')}, faithful {m.get('faithful_rate')}, "
                     f"khớp chấm tay {m.get('agreement_correct')}")
    return "<br>kết quả: " + "; ".join(parts) if parts else ""


def run_view(name):
    run = next((r for r in load_runs() if r["name"] == name), None)
    if not run:
        return page("Not found", f"<p class='err'>Không có lần chạy {esc(name)}</p>")
    c, s = run["cfg"], run["summary"]
    body = (f"<p><a href='/usage'>← Các lần chạy</a></p><h1>{esc(run_time(name))}</h1>"
            f"<p class='meta'>Thư mục log: runs/{esc(name)}</p>"
            f"<p class='meta'>{esc(run['kind'])} · lệnh: {esc(run['command'])}<br>index: {index_tag(run['index'])} · "
            f"chunk {c.get('chunk_size')}/{c.get('overlap')} · top_k {c.get('top_k')} · model {esc(c.get('llm_model'))} · "
            f"temperature {c.get('temperature')} · prompt {esc(c.get('prompt_version'))}"
            + run_summary_line(s)
            + "</p>")
    for rec in run["records"]:
        grade = ""
        if "error" in rec:
            grade = (f"<p class='meta'>Đáp án mong đợi: {esc(rec.get('expected_answer'))} · truy xuất: "
                     f"{ {True: 'đúng', False: 'SAI', None: '-'}[rec.get('retrieval_ok')] } · trả lời: "
                     f"{'đúng' if rec.get('answer_ok') else 'SAI'} · {esc(rec.get('error'))}</p>")
        if "hit@k" in rec:
            grade += (f"<p class='meta'>hit@1 {rec.get('hit@1'):.0f} · hit@k {rec.get('hit@k'):.0f} · "
                      f"recall {rec.get('recall@k'):.2f} · RR {rec.get('rr'):.2f} · "
                      f"precision {rec.get('precision@k'):.2f} · distance top-1 {rec.get('top1_distance')}</p>")
        for mode, j in (rec.get("judge") or {}).items():
            grade += (f"<p class='meta'>Giám khảo {esc(mode)}-shot: correct {j.get('correct')}, faithful {j.get('faithful')}"
                      f" (chấm tay: {j.get('human_correct')}, {j.get('human_faithful')}) · {esc(j.get('reason') or j.get('judge_error'))}</p>")
        hits = "".join(f"<tr><td>{h.get('rank')}</td><td>{chunk_link(h['chunk_id'], run['index'])}</td>"
                       f"<td>{esc(h.get('source'))}, {esc(place(h))}</td><td>{h.get('score')}</td>"
                       f"<td class='t'>{esc(h.get('text', '')[:300])}…</td></tr>" for h in rec.get("retrieved", []))
        body += (f"<h2 id='q{rec.get('n')}'>Câu {rec.get('n')}: {esc(rec.get('question'))}</h2>{grade}"
                 f"<table><tr><th>Hạng</th><th>chunk_id</th><th>Nguồn</th><th>Score</th><th>Nội dung (300 ký tự đầu)</th></tr>"
                 f"{hits}</table><div class='box'><b>Trả lời</b> ({rec.get('seconds', '?')} giây):\n{esc(rec.get('answer'))}</div>")
    return page(name, body)


# ---------------------------------------------------------------- documents
MAX_UPLOAD_MB = 50


def doc_sources():
    path = Path("docs_sources.yaml")
    if not path.exists():
        return {}
    return {d["file"]: d for d in (yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("documents", [])}


def add_document(filename, data):
    """Save one uploaded PDF to docs/ and add its chunks to the main index (no full rebuild).
    Returns (file name, number of chunks, seconds)."""
    import ingest
    raw = Path(filename or "").name
    if not raw.lower().endswith(".pdf"):
        raise ValueError("Chỉ nhận file .pdf")
    stem = re.sub(r"[^A-Za-z0-9_-]+", "_", raw[:-4]).strip("_-")  # safe name: letters, digits, _ and -
    if not stem:
        raise ValueError("Tên file không hợp lệ")
    name = stem + ".pdf"
    if not data.startswith(b"%PDF"):
        raise ValueError("File không phải PDF hợp lệ")
    if len(data) > MAX_UPLOAD_MB * 1024 * 1024:
        raise ValueError(f"File lớn hơn {MAX_UPLOAD_MB} MB")
    dest = Path(config.DOCS_DIR) / name
    if dest.exists():
        raise ValueError(f"Đã có file {name} trong docs/. Đổi tên file rồi tải lên lại.")

    t0 = time.perf_counter()
    dest.write_bytes(data)
    try:
        records = [r for r in ingest.build_records() if r["source"] == name]
        if not records:
            raise ValueError("Không đọc được chữ nào trong file (PDF scan?). Bật OCR trong config.yaml rồi thử lại.")
        col = config.chroma_client().get_collection(config.COLLECTION)
        clash = col.get(ids=[r["chunk_id"] for r in records], include=[])["ids"]
        if len(clash):
            raise ValueError(f"chunk_id đã có trong index (ví dụ {clash[0]}): trùng tên với một file cũ")
        for start in range(0, len(records), 32):
            batch = records[start:start + 32]
            col.add(ids=[r["chunk_id"] for r in batch], documents=[r["text"] for r in batch],
                    embeddings=llm.embed([r["text"] for r in batch]),
                    metadatas=[ingest.chunk_metadata(r) for r in batch])
    except BaseException:
        dest.unlink(missing_ok=True)  # nothing half-added: no file without chunks
        raise
    _cache.clear()  # pages read the new chunks
    print(f"Added {name}: {len(records)} chunks in {time.perf_counter() - t0:.1f}s")
    return name, len(records), time.perf_counter() - t0


def docs_view(q, message="", error=""):
    import ingest
    from pypdf import PdfReader
    sources = doc_sources()
    counts = {}
    for r in all_chunks(config.COLLECTION):
        counts[r["source"]] = counts.get(r["source"], 0) + 1
    rows = ""
    for n, f in enumerate(ingest.doc_files(), start=1):
        try:
            suffix = f.suffix.lower()
            pages = len(PdfReader(f).pages) if suffix == ".pdf" else "-" if suffix == ".docx" else 1
        except Exception:
            pages = "?"
        s = sources.get(f.name, {})
        c = counts.get(f.name, 0)
        status = (f"<a href='{url('/', source=f.name)}'>{c}</a>" if c else "<span class='err'>chưa index</span>")
        rows += (f"<tr><td>{n}</td><td>{esc(f.name)}<br><span class='sub'>{esc(s.get('title', 'tải lên qua trang web'))}</span></td>"
                 f"<td>{pages}</td><td>{f.stat().st_size // 1024:,} KB</td><td>{status}</td>"
                 f"<td>{esc(s.get('lang', ''))}</td><td>{esc(s.get('topic', ''))}</td></tr>")
    note = (f"<p class='box'>{esc(message)}</p>" if message else "") + (f"<p class='err'>{esc(error)}</p>" if error else "")
    body = (f"<h1>Tài liệu</h1><p class='sub'>{len(counts)} file đang có trong index Mặc định, "
            f"{len(all_chunks(config.COLLECTION))} chunk. Bấm số chunk để xem các chunk của file.</p>{note}"
            f"<h2>Thêm tài liệu mới</h2>"
            f"<form method='post' action='/docs/upload' enctype='multipart/form-data' onsubmit=\"this.querySelector('button')"
            f".disabled=true;this.querySelector('button').textContent='Đang đọc và index...'\">"
            f"<label style='flex:1'>File PDF (tối đa {MAX_UPLOAD_MB} MB, chỉ tài liệu công khai, không dùng dữ liệu khách hàng)"
            f"<input type='file' name='file' accept='.pdf,application/pdf' required></label>"
            f"<button>Thêm và index</button></form>"
            f"<p class='sub'>File được lưu vào docs/, cắt chunk theo config.yaml (chunk {config.CHUNK_SIZE} / overlap "
            f"{config.CHUNK_OVERLAP}) và thêm thẳng vào index Mặc định, không phải build lại toàn bộ. "
            f"Mỗi trang mất vài giây để tạo vector.</p>"
            f"<h2>Danh sách file trong docs/</h2><table><tr><th>#</th><th>File</th><th>Số trang</th><th>Dung lượng</th>"
            f"<th>Số chunk</th><th>Ngôn ngữ</th><th>Chủ đề</th></tr>{rows}</table>")
    return page("Tài liệu", body)


def parse_upload(headers, body):
    """(filename, bytes) of the 'file' field of a multipart/form-data request."""
    from email.parser import BytesParser
    from email.policy import default
    msg = BytesParser(policy=default).parsebytes(
        b"Content-Type: " + headers.get("Content-Type", "").encode() + b"\r\n\r\n" + body)
    for part in msg.iter_parts():
        if part.get_param("name", header="content-disposition") == "file":
            return part.get_filename(), part.get_payload(decode=True) or b""
    return None, b""


# ---------------------------------------------------------------- question answering
def ask(question):
    """Same steps as query.py: retrieve top-k chunks from the main index, ask the LLM, log to runs/."""
    if "ask_col" not in _cache:
        _cache["ask_col"] = query.open_index()  # also checks the index matches config.yaml
    col = _cache["ask_col"]
    if "ask_retriever" not in _cache:  # same pipeline as config.yaml: vector / bm25 / hybrid, rerank, decompose
        _cache["ask_retriever"] = query.Retriever(col)
    retriever = _cache["ask_retriever"]
    prompt = query.load_prompt()
    t0 = time.perf_counter()
    hits = retriever(question)
    answer = query.generate(question, hits, prompt)
    seconds = time.perf_counter() - t0
    log = RunLog("web", config.snapshot(), prompt, query.index_info(col))
    log.add(question, hits, answer, seconds=seconds, retrieval=retriever.last)
    return {
        "question": question,
        "answer": answer,
        "sources": [{"rank": n, "chunk_id": h["chunk_id"], "source": h["source"], "page": h.get("page"), "section": h.get("section"), "chunk": h.get("chunk"),
                     "score": round(1 - h["distance"], 4), "text": h["text"]} for n, h in enumerate(hits, start=1)],
        "seconds": round(seconds, 2),
        "log_dir": str(log.dir),
        "settings": {"top_k": config.TOP_K, "llm_model": config.CHAT_MODEL, "prompt_version": config.PROMPT_VERSION},
    }


def ask_view(q):
    question = q.get("q", "").strip()
    secs = [rec["seconds"] for r in load_runs() if r["kind"] in ("web", "query")
            for rec in r["records"] if rec.get("seconds")][:20]  # newest 20 answers
    estimate = (f"khoảng {round(sum(secs) / len(secs))} giây (trung bình {len(secs)} câu gần nhất)"
                if secs else "khoảng 15–40 giây")
    form = (f"<h1>Hỏi đáp tài liệu</h1><p class='sub'>Hỏi bằng tiếng Việt hoặc tiếng Anh. Hệ thống lấy "
            f"{config.TOP_K} đoạn liên quan nhất trong các file tài liệu, rồi trả lời theo các đoạn đó.<br>"
            f"Thời gian ước chừng: {estimate}.</p>"
            f"<form onsubmit=\"this.querySelector('button').disabled=true;"
            f"this.querySelector('button').textContent='Đang trả lời...'\">"
            f"<label style='flex:1'>Câu hỏi<input name='q' value='{esc(question)}' autofocus "
            f"placeholder='Ví dụ: How many weeks of FMLA leave can an employee take?'></label><button>Hỏi</button></form>")
    if not question:
        examples = ["How many weeks of FMLA leave can an employee take?",
                    "Người lao động có quyền gì khi OSHA kiểm tra nơi làm việc?",
                    "What are the five functions of the NIST Cybersecurity Framework?",
                    "What does it mean when the red light on the AquaPure X200 is flashing?"]
        wait = ("document.querySelector('button').disabled=true;"
                "document.querySelector('button').textContent='Đang trả lời...'")
        links = "".join(f"<li><a href='{url('/ask', q=e)}' onclick=\"{wait}\">{esc(e)}</a></li>" for e in examples)
        return page("Hỏi đáp", form + f"<p>Câu hỏi ví dụ:</p><ul>{links}</ul>"
                     f"<p><a class='btn' href='/usage'>Xem các chunk đã được dùng →</a></p>")
    try:
        res = ask(question)
    except BaseException as e:  # Ollama or Chroma not reachable (llm.py / query.py exit with a message)
        return page("Hỏi đáp", form + f"<p class='err'>{esc(type(e).__name__)}: {esc(e)}</p>")
    rows = "".join(f"<tr><td>[{s['rank']}]</td><td>{esc(s['source'])}</td><td>{esc(place(s))}</td>"
                   f"<td><a href='{url('/chunk/' + urllib.parse.quote(s['chunk_id']), index=config.COLLECTION)}' "
                   f"title='{esc(s['chunk_id'])}'>{s['chunk']}</a></td><td>{s['score']:.3f}</td>"
                   f"<td><details><summary>Xem nội dung</summary><div class='t'>{esc(s['text'])}</div></details></td></tr>"
                   for s in res["sources"])
    run = Path(res["log_dir"]).name
    body = (form + f"<div class='box' style='font-size:15px'>{esc(res['answer'])}</div>"
            f"<p class='meta'>{res['seconds']} giây · log: {run_link(run)}</p>"
            f"<p><a class='btn' href='/usage'>Xem các chunk đã được dùng →</a></p>"
            f"<h2>Nguồn: {len(res['sources'])} đoạn đã đưa cho LLM</h2>"
            f"<table><tr><th></th><th>File</th><th>Trang / mục</th><th title='Số thứ tự chunk trong trang (mục), đếm từ 0. Bấm để xem chi tiết'>Chunk số</th><th>Score</th><th></th></tr>{rows}</table>")
    return page("Hỏi đáp", body)


class Handler(BaseHTTPRequestHandler):
    def send(self, code, data, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def api_ask(self, question):
        if not question.strip():
            code, res = 400, {"error": "missing question: use ?q=... or POST {\"question\": \"...\"}"}
        else:
            try:
                code, res = 200, ask(question.strip())
            except BaseException as e:
                code, res = 503, {"error": f"{type(e).__name__}: {e}"}
        self.send(code, json.dumps(res, ensure_ascii=False, indent=2).encode("utf-8"), "application/json; charset=utf-8")

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        _request.path = u.path
        if u.path == "/docs/upload":
            length = int(self.headers.get("Content-Length") or 0)
            if length > (MAX_UPLOAD_MB + 1) * 1024 * 1024:
                out = docs_view({}, error=f"File lớn hơn {MAX_UPLOAD_MB} MB")
            else:
                try:
                    name, data = parse_upload(self.headers, self.rfile.read(length))
                    name, n, secs = add_document(name, data)
                    out = docs_view({}, message=f"Đã thêm {name}: {n} chunk, {secs:.0f} giây. File đã có trong index, hỏi được ngay.")
                except BaseException as e:
                    out = docs_view({}, error=f"Không thêm được: {e}")
            return self.send(200, out.encode("utf-8"), "text/html; charset=utf-8")
        if u.path != "/api/ask":
            return self.send(404, b'{"error": "not found"}', "application/json")
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        except ValueError:
            return self.send(400, b'{"error": "body must be JSON"}', "application/json")
        self.api_ask(str(body.get("question", "")))

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = dict(urllib.parse.parse_qsl(u.query))
        _request.path = u.path
        if u.path == "/api/ask":
            return self.api_ask(q.get("q", ""))
        try:
            if u.path == "/ask":
                out, code = ask_view(q), 200
            elif u.path == "/docs":
                out, code = docs_view(q), 200
            elif u.path == "/":
                out, code = list_view(q), 200
            elif u.path.startswith("/chunk/"):
                out, code = detail_view(urllib.parse.unquote(u.path[len("/chunk/"):]), q), 200
            elif u.path == "/compare":
                out, code = compare_view(q), 200
            elif u.path == "/usage":
                out, code = usage_view(q), 200
            elif u.path.startswith("/run/"):
                out, code = run_view(urllib.parse.unquote(u.path[len("/run/"):])), 200
            elif u.path == "/reload":  # after embed_store.py / evaluate.py rebuilt an index
                _cache.clear()
                out, code = page("Reloaded", "<p>Đã đọc lại các index. <a href='/'>← Về trang chính</a></p>"), 200
            else:
                out, code = page("404", "<p>Not found</p>"), 404
        except BaseException as e:
            out, code = page("Error", f"<p class='err'>{esc(type(e).__name__)}: {esc(e)}</p>"), 500
        self.send(code, out.encode("utf-8"), "text/html; charset=utf-8")

    def log_message(self, fmt, *args):  # one line per request in the container log
        print(f"{self.address_string()} {fmt % args}")


def main():
    host, port = os.environ.get("HOST", "127.0.0.1"), int(os.environ.get("PORT", "8501"))
    where = f"Chroma server {config.CHROMA_HOST}:{config.CHROMA_PORT}" if config.CHROMA_HOST else f"{config.CHROMA_DIR}/"
    print(f"Main index from {where}: {len(all_chunks(config.COLLECTION))} chunks")
    print(f"Indexes: {', '.join(index_names())}")
    print(f"Open http://localhost:{port}/ask to ask questions, http://localhost:{port} to browse chunks (Ctrl+C to stop)")
    ThreadingHTTPServer((host, port), Handler).serve_forever()


if __name__ == "__main__":
    main()
