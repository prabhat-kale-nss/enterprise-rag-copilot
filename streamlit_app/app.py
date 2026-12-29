"""Streamlit business demo (R6). It only calls the FastAPI backend and holds no business logic."""

import os

import httpx
import streamlit as st

API = os.environ.get("API_BASE_URL", "http://localhost:8000/api/v1")
st.set_page_config(page_title="Northwind Copilot demo", layout="centered")


def call(method: str, path: str, **kwargs) -> dict | None:
    headers = {"Authorization": f"Bearer {st.session_state.token}"} if "token" in st.session_state else {}
    try:
        res = httpx.request(method, API + path, headers=headers, timeout=240, **kwargs)
        body = res.json()
    except (httpx.HTTPError, ValueError):
        st.error("The backend cannot be reached.")
        return None
    if res.is_success:
        return body
    st.error(body.get("error", {}).get("message", f"The request failed ({res.status_code})."))
    return None


def login_page() -> None:
    st.title("Northwind Copilot demo")
    with st.form("login"):
        user_id = st.text_input("User ID", placeholder="ret.hr.employee")
        password = st.text_input("Password", type="password")
        if st.form_submit_button("Sign in", type="primary"):
            data = call("POST", "/auth/login", json={"user_id": user_id, "password": password})
            if data:
                st.session_state.update(token=data["access_token"], user=data["user"])
                st.rerun()


def show_answer(item: dict) -> None:
    with st.chat_message("user"):
        st.write(item["question"])
    with st.chat_message("assistant"):
        st.caption(f"Status: {item['status']}")
        st.text(item["answer"])
        for c in item["citations"]:
            with st.expander(f"[{c['number']}] {c['title']}, {c['section']}, version {c['version']}"):
                st.text(c["excerpt"])
        st.caption(f"Request ID {item['request_id']}")
        if item["status"] == "Pending review":
            return
        if item.get("rating"):
            st.caption(f"Your feedback: {item['rating']}")
            return
        with st.expander("Give feedback"), st.form(f"feedback-{item['request_id']}"):
            rating = st.radio("Was this answer helpful?", ["helpful", "not helpful"], horizontal=True)
            comment = st.text_input("Comment (optional)")
            if st.form_submit_button("Send feedback") and call("POST", "/feedback", json={
                    "request_id": item["request_id"], "rating": rating, "comment": comment or None}):
                st.rerun()


def chat_page() -> None:
    data = call("GET", "/chat")
    for item in (data or {}).get("items", []):
        show_answer(item)
    question = st.chat_input("Ask about HR, Finance, IT, Operations or Legal", max_chars=500)
    if question:
        with st.spinner("Searching your documents and checking the answer..."):
            answer = call("POST", "/chat", json={"question": question})
        if answer:
            st.rerun()


def upload_page(user: dict) -> None:
    with st.form("upload", clear_on_submit=True):
        title = st.text_input("Title")
        access = st.selectbox("Access level", ["All staff", "Department", "Managers only"])
        file = st.file_uploader("File", type=["pdf", "docx", "md", "html"])
        if st.form_submit_button("Upload document", type="primary") and file:
            result = call("POST", "/documents", files={"file": (file.name, file.getvalue())},
                          data={"title": title, "department": user["department"], "access_level": access})
            if result:
                st.success(f"{result['title']}: {result['result']}, version {result['version']}, "
                           f"{result['chunks']} chunks, {result['embeddings_created']} new embeddings.")


if "token" not in st.session_state:
    login_page()
else:
    current = st.session_state.user
    with st.sidebar:
        st.subheader(current["name"])
        st.write(f"{current['role']}, {current['department']}")
        st.write(current["company"])
        pages = ["Chat"] + (["Upload document"] if current["role"] == "Department Admin" else [])
        page = st.radio("Page", pages)
        if st.button("Sign out"):
            st.session_state.clear()
            st.rerun()
    st.title(page)
    if page == "Upload document":
        upload_page(current)
    else:
        chat_page()