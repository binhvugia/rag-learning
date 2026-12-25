"""Chat page for the RAG API (Streamlit).

Run:  python serve.py           starts the API and this page  -> http://localhost:8502
or    python api.py             (window 1)
      streamlit run app.py      (window 2)

This file knows nothing about RAG: it only calls the API over HTTP (address in the environment variable API_URL).
Streamlit runs the whole file again after every click or question. What must survive that is in st.session_state:
`turns`, the conversation, one dict per question.
"""
import itertools
import json
import os

import httpx
import streamlit as st

import envfile

envfile.load()
API_URL = os.environ.get("API_URL", "http://localhost:8001").rstrip("/")
# Waiting for the first words can take long (the model may still be loading); a connection is made at once or never.
TIMEOUT = httpx.Timeout(300, connect=5)


class ApiError(Exception):
    """A problem to show to the user, already in plain words."""


# ------------------------------------------------------------------ API calls
def explain(response):
    """What to tell the user when the API answers with an error code."""
    try:
        detail = response.json().get("detail", "")
    except ValueError:
        detail = ""
    if response.status_code == 503:
        return "Hệ thống chưa sẵn sàng trả lời. Kiểm tra Ollama đã chạy và index đã được tạo, rồi hỏi lại."
    if response.status_code == 404:
        return "Tài liệu đã chọn không còn trong index. Bấm **Tải lại trạng thái** ở thanh bên rồi chọn lại."
    if response.status_code == 422:
        return "Câu hỏi không hợp lệ: cần từ 1 đến 1000 ký tự."
    return f"API báo lỗi {response.status_code}. {detail if isinstance(detail, str) else ''}"


def call(method, path, **kwargs):
    try:
        response = httpx.request(method, API_URL + path, timeout=TIMEOUT, **kwargs)
    except httpx.HTTPError:
        raise ApiError(f"Không kết nối được API ở {API_URL}. Bật API: `python api.py`")
    if response.is_error:
        raise ApiError(explain(response))
    return response.json()


# Cached so that a click does not ask the API again. An exception is not cached: when the API is back, the next run sees it.
@st.cache_data(ttl=15, show_spinner=False)
def get_health():
    return call("GET", "/health")


@st.cache_data(ttl=300, show_spinner=False)
def get_documents():
    return call("GET", "/documents")["documents"]


def stream_answer(payload, turn, on_rewrite):
    """Yield the answer piece by piece and put everything else the API sends into `turn`."""
    try:
        with httpx.stream("POST", f"{API_URL}/ask/stream", json=payload, timeout=TIMEOUT) as response:
            if response.is_error:
                response.read()
                raise ApiError(explain(response))
            event = None
            for line in response.iter_lines():
                if line.startswith("event: "):
                    event = line.removeprefix("event: ")
                elif line.startswith("data: "):
                    data = json.loads(line.removeprefix("data: "))
                    if event == "token":
                        yield escape(data["text"])
                    elif event == "question":
                        on_rewrite(data["rewritten_question"])
                    elif event == "error":
                        raise ApiError("Mô hình dừng giữa chừng nên câu trả lời chưa đủ. Hãy hỏi lại.")
                    else:  # replace: the corrected answer; done: sources, seconds...
                        turn.update(data)
    except httpx.TimeoutException:
        raise ApiError("Chờ quá lâu mà chưa có câu trả lời. Hãy hỏi lại.")
    except httpx.HTTPError:
        raise ApiError(f"Mất kết nối với API ở {API_URL}. Kiểm tra cửa sổ đang chạy API.")
    if "sources" not in turn:
        raise ApiError("Câu trả lời bị ngắt giữa chừng. Hãy hỏi lại.")


# ------------------------------------------------------------------ parts of the page
def escape(text):
    """Streamlit shows text between two $ as a formula: "$175 or $120" would become unreadable."""
    return text.replace("$", "\\$")


def show_rewritten(question):
    st.caption(f"Câu đã tìm: {escape(question)}")


def place(source):
    if source["page"] is not None:
        return f"trang {source['page']}"
    return f"mục “{source['section']}”" if source["section"] else "đầu tài liệu"


def show_sources(turn):
    if not turn["answered"]:
        st.caption("Tài liệu không có câu trả lời nên không có nguồn để trích.")
        return
    st.caption("Nguồn: bấm vào từng đoạn để kiểm tra câu trả lời")
    for n, source in enumerate(turn["sources"], start=1):
        with st.expander(f"[{n}] {source['file']}, {place(source)}"):
            st.code(source["text"], language=None, wrap_lines=True)
            st.caption(f"{source['chunk_id']} · độ giống câu hỏi {source['score']:.2f}")


def rate(turn, rating):
    """Button callback: runs before the page is drawn again."""
    try:
        call("POST", "/feedback", json={
            "question": turn["question"], "rewritten_question": turn["rewritten_question"], "answer": turn["answer"],
            "chunk_ids": [s["chunk_id"] for s in turn["sources"]], "rating": rating})
        turn["rating"] = rating
    except ApiError as e:
        st.toast(f"Chưa lưu được đánh giá. {e}")


def show_feedback(turn, n):
    chosen = turn.get("rating")
    with st.container(horizontal=True, vertical_alignment="center"):
        for rating, label in (("correct", "Đúng"), ("wrong", "Sai")):
            st.button(label, key=f"{rating}-{n}", icon=":material/thumb_up:" if rating == "correct" else ":material/thumb_down:",
                      type="primary" if chosen == rating else "secondary", on_click=rate, args=(turn, rating))
        st.caption(f"{turn['seconds']:.0f} giây" + (" · đã lưu đánh giá" if chosen else ""))


def show_turn(turn, n):
    with st.chat_message("user"):
        st.markdown(escape(turn["question"]))
    with st.chat_message("assistant"):
        if turn["rewritten_question"]:
            show_rewritten(turn["rewritten_question"])
        st.markdown(escape(turn["answer"]))
        show_sources(turn)
        show_feedback(turn, n)


def sidebar():
    """Returns (files to search in, top_k)."""
    with st.sidebar:
        st.header("Trạng thái")
        files = []
        try:
            health = get_health()
            files = [d["file"] for d in get_documents()]
            if health["status"] == "ok":
                st.success("Sẵn sàng trả lời")
            else:
                problems = [text for bad, text in (
                    (not health["chroma"], "Chưa có index: chạy `ingest.py` và `embed_store.py`, rồi bật lại API."),
                    (not health["ollama"], "Ollama chưa chạy."),
                    (health["missing_models"], f"Ollama thiếu model: {', '.join(health['missing_models'])}.")) if bad]
                st.warning("\n\n".join(problems))
        except ApiError as e:
            st.error(str(e))
        if st.button("Tải lại trạng thái", width="stretch"):
            st.cache_data.clear()
            st.rerun()

        st.header("Tìm kiếm")
        sources = st.multiselect("Chỉ tìm trong tài liệu", files, placeholder="Tất cả tài liệu")
        top_k = st.slider("Số đoạn đưa cho mô hình", 1, 10, 4, help="Nhiều đoạn hơn thì ít bỏ sót hơn nhưng trả lời chậm hơn.")
        if st.button("Xoá hội thoại", width="stretch", disabled=not st.session_state.turns):
            st.session_state.turns = []
            st.rerun()
    return sources, top_k


def answer_new_question(question, sources, top_k):
    turns = st.session_state.turns
    payload = {"question": question, "top_k": top_k, "sources": sources or None,
               "history": [{"question": t["question"], "answer": t["answer"]} for t in turns[-5:]]}
    turn = {"question": question, "rewritten_question": None}
    with st.chat_message("user"):
        st.markdown(escape(question))
    with st.chat_message("assistant"):
        rewritten, box = st.empty(), st.empty()
        pieces = stream_answer(payload, turn, lambda q: rewritten.caption(f"Câu đã tìm: {escape(q)}"))
        try:
            with box, st.spinner("Đang tìm trong tài liệu..."):
                first = next(pieces, "")
            text = box.write_stream(itertools.chain([first], pieces))
        except ApiError as e:
            box.error(str(e))
            return
    turn.setdefault("answer", str(text).replace("\\$", "$"))  # the language guard may have sent a corrected answer
    turns.append(turn)
    st.rerun()  # draw the finished turn like all the others, with its sources and buttons


# ------------------------------------------------------------------ page
st.set_page_config(page_title="Hỏi đáp tài liệu", page_icon=":material/menu_book:")
st.session_state.setdefault("turns", [])
sources, top_k = sidebar()
st.title("Hỏi đáp tài liệu")
if not st.session_state.turns:
    st.write("Hỏi bằng tiếng Việt hoặc tiếng Anh. Câu trả lời chỉ dựa trên các tài liệu đã nạp. "
             "Bạn có thể hỏi nối tiếp, ví dụ “còn nhân viên mới thì sao?”.")
for n, turn in enumerate(st.session_state.turns):
    show_turn(turn, n)
if question := st.chat_input("Nhập câu hỏi", max_chars=1000):
    if question.strip():
        answer_new_question(question.strip(), sources, top_k)
