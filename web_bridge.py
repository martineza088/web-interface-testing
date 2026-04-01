from __future__ import annotations

import html
import sys
import time
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse

ROOT_DIR = Path(__file__).resolve().parent
APP_DIR = ROOT_DIR / "university-knowledge-assistant"
HTML_FILE = ROOT_DIR / "student-profile-chat.html"

if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from cli.main import KNOWLEDGE_BASE_PATH, MAX_HISTORY, _log_query  # noqa: E402
from pipeline.answerer import answer  # noqa: E402
from pipeline.retriever import retrieve  # noqa: E402
from pipeline.router import route  # noqa: E402

app = FastAPI(title="Knowledge Assistant Web Bridge")
app.state.sessions = {}


def _new_chat() -> dict:
    return {
        "id": uuid4().hex,
        "title": "New Chat",
        "turns": [],
    }


def _get_session(request: Request) -> tuple[str, dict]:
    session_id = request.cookies.get("knowledge_assistant_session")
    sessions = app.state.sessions

    if not session_id or session_id not in sessions:
        session_id = uuid4().hex
        sessions[session_id] = {
            "active_chat_id": None,
            "chats": [],
        }

    session = sessions[session_id]

    if not session["chats"]:
        chat = _new_chat()
        session["chats"].append(chat)
        session["active_chat_id"] = chat["id"]

    if not session["active_chat_id"]:
        session["active_chat_id"] = session["chats"][0]["id"]

    return session_id, session


def _set_session_cookie(response: HTMLResponse, session_id: str) -> HTMLResponse:
    response.set_cookie(
        key="knowledge_assistant_session",
        value=session_id,
        httponly=True,
        samesite="lax",
    )
    return response


def _active_chat(session: dict) -> dict:
    active_id = session["active_chat_id"]
    for chat in session["chats"]:
        if chat["id"] == active_id:
            return chat

    chat = _new_chat()
    session["chats"].append(chat)
    session["active_chat_id"] = chat["id"]
    return chat


def _format_text(text: str) -> str:
    return html.escape(text).replace("\n", "<br>")


def _message_html(text: str, role: str) -> str:
    return f'<div class="message {role}">{_format_text(text)}</div>'


def _chat_html(chat: dict) -> str:
    if not chat["turns"]:
        return (
            '<div class="message bot">'
            'Welcome to the Southwestern University Advising Assistant. '
            'Ask about courses, degrees, faculty, clubs, or resources, '
            'or create a student profile to personalize the experience.'
            '</div>'
        )

    parts: list[str] = []
    for turn in chat["turns"]:
        parts.append(_message_html(turn["question"], "user"))
        parts.append(_message_html(turn["answer"], "bot"))
    return "".join(parts)


def _conversation_buttons(session: dict) -> str:
    buttons: list[str] = []
    active_id = session["active_chat_id"]

    for chat in reversed(session["chats"]):
        title = html.escape(chat["title"])
        active_style = " border-color: rgba(25,195,125,0.45);" if chat["id"] == active_id else ""
        buttons.append(
            f'<button hx-get="/load-chat/{chat["id"]}" '
            f'hx-target="#chat-box" hx-swap="innerHTML" '
            f'style="width: 100%; margin-bottom: 10px;{active_style}">{title}</button>'
        )

    return "".join(buttons)


def _conversations_oob(session: dict) -> str:
    return (
        '<div id="conversations" class="conversations" '
        'hx-get="/conversations" hx-trigger="load" hx-target="this" '
        'hx-swap-oob="outerHTML">'
        f'{_conversation_buttons(session)}'
        '</div>'
    )


def _history_for(chat: dict) -> list[dict]:
    turns = chat["turns"][-MAX_HISTORY:]
    return [{"question": turn["question"], "answer": turn["answer"]} for turn in turns]


def _title_from_question(question: str) -> str:
    trimmed = " ".join(question.split())
    if not trimmed:
        return "New Chat"
    return trimmed[:40] + ("..." if len(trimmed) > 40 else "")


@app.get("/", response_class=HTMLResponse)
async def index(request: Request) -> HTMLResponse:
    if not HTML_FILE.exists():
        raise HTTPException(status_code=404, detail=f"Missing HTML file: {HTML_FILE}")

    session_id, _session = _get_session(request)
    response = HTMLResponse(HTML_FILE.read_text(encoding="utf-8"))
    return _set_session_cookie(response, session_id)


@app.get("/conversations", response_class=HTMLResponse)
async def conversations(request: Request) -> HTMLResponse:
    session_id, session = _get_session(request)
    response = HTMLResponse(_conversation_buttons(session))
    return _set_session_cookie(response, session_id)


@app.get("/new-chat", response_class=HTMLResponse)
async def new_chat(request: Request) -> HTMLResponse:
    session_id, session = _get_session(request)
    chat = _new_chat()
    session["chats"].append(chat)
    session["active_chat_id"] = chat["id"]
    response = HTMLResponse(_chat_html(chat) + _conversations_oob(session))
    return _set_session_cookie(response, session_id)


@app.get("/load-chat/{chat_id}", response_class=HTMLResponse)
async def load_chat(chat_id: str, request: Request) -> HTMLResponse:
    session_id, session = _get_session(request)

    for chat in session["chats"]:
        if chat["id"] == chat_id:
            session["active_chat_id"] = chat_id
            response = HTMLResponse(_chat_html(chat) + _conversations_oob(session))
            return _set_session_cookie(response, session_id)

    raise HTTPException(status_code=404, detail="Chat not found")


@app.post("/chat", response_class=HTMLResponse)
async def chat(request: Request, message: str = Form(...)) -> HTMLResponse:
    if request is None:
        raise HTTPException(status_code=400, detail="Request context missing")

    prompt = message.strip()
    if not prompt:
        raise HTTPException(status_code=400, detail="Message cannot be empty")

    session_id, session = _get_session(request)
    chat_record = _active_chat(session)
    history = _history_for(chat_record)

    start_time = time.time()
    routed_majors: list[str] = []
    doc_list: list[dict] = []

    try:
        routed_majors = route(prompt, KNOWLEDGE_BASE_PATH)
        doc_list = retrieve(prompt, routed_majors, KNOWLEDGE_BASE_PATH)

        if not doc_list:
            answer_text = (
                "I couldn't find any relevant documents for that question. "
                "Try rephrasing it, or contact your academic advisor."
            )
        else:
            answer_text = answer(prompt, doc_list, history)

    except Exception as exc:
        answer_text = f"Sorry, the pipeline hit an error: {exc}"

    duration = time.time() - start_time
    chat_record["turns"].append({"question": prompt, "answer": answer_text})

    if chat_record["title"] == "New Chat":
        chat_record["title"] = _title_from_question(prompt)

    if routed_majors or doc_list:
        _log_query(
            question=prompt,
            routed_majors=routed_majors,
            selected_docs=[doc["filename"] for doc in doc_list],
            answer_text=answer_text,
            duration_seconds=duration,
        )

    response = HTMLResponse(
        _message_html(prompt, "user")
        + _message_html(answer_text, "bot")
        + _conversations_oob(session)
    )
    return _set_session_cookie(response, session_id)



