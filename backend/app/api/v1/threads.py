import logging
import re
from typing import Annotated
import uuid

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy.exc import IntegrityError
from sqlmodel import func, select

from app.api.dependencies import CurrentUserIdDep
from app.core.database import SessionDep
from app.deepagent.e2b import kill_sandbox
from app.deepagent.utils.model import model
from app.schemas.thread import (
    Thread,
    ThreadCreate,
    ThreadList,
    ThreadPublic,
    ThreadTitleMessage,
    ThreadTitleOutput,
    ThreadTitleRequest,
    ThreadTitleResponse,
    ThreadUpdate,
)

router = APIRouter(prefix="/threads", tags=["threads"])

logger = logging.getLogger(__name__)

DEFAULT_THREAD_TITLE = "New conversation"

_TITLE_SYSTEM_PROMPT = (
    "You generate conversation titles the way Claude and ChatGPT do. Rules:\n"
    "- 2-5 words, under 40 characters — short but meaningful and specific\n"
    "- Lead with the concrete topic: the library, file, product, or error named\n"
    "- Task request -> short verb phrase (\"Fix login redirect\", \"Summarize "
    "Q3 report\"); topic question -> noun phrase (\"Supabase RLS policies\")\n"
    "- Plain text only: no markdown, no quotes, no emojis, no trailing period\n"
    "- Never generic: no \"Coding question\", \"General help\", \"New chat\"\n"
    "\n"
    "Examples:\n"
    "\"how do I set up row level security in supabase\" -> \"Supabase RLS setup\"\n"
    "\"my app crashes on startup after the update\" -> \"Debug startup crash\"\n"
    "\"write a blog post about electric cars\" -> \"Electric cars blog post\""
)

_MARKDOWN_CHARS_RE = re.compile(r"[*_#`~\[\]()]+")


async def _generate_title(messages: list[ThreadTitleMessage]) -> str:
    """Summarize a conversation into a short title via structured output.

    Falls back to the default title if the transcript is empty or the model
    call fails — a failed title must never break the chat flow.
    """
    transcript = "\n".join(
        f"{m.role}: {m.content[:300]}" for m in messages[:6] if m.content
    )
    if not transcript.strip():
        return DEFAULT_THREAD_TITLE
    try:
        structured = model.with_structured_output(ThreadTitleOutput)
        result = await structured.ainvoke(
            [
                {"role": "system", "content": _TITLE_SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": (
                        "Write a title for this conversation. Base it mainly "
                        "on the user's first request:\n\n" + transcript
                    ),
                },
            ]
        )
        # Strip markdown syntax defensively — titles render as plain text in
        # the sidebar, so `**Title**` or `## Title` would show literal chars.
        title = _MARKDOWN_CHARS_RE.sub("", result.title).strip().strip('"').strip()
        title = " ".join(title.split())
        return title[:255] or DEFAULT_THREAD_TITLE
    except Exception as e:
        logger.warning("Thread title generation failed: %s", e)
        return DEFAULT_THREAD_TITLE


def _get_or_404(session: SessionDep, thread_id: str, user_id: str) -> Thread:
    thread = session.get(Thread, thread_id)
    if thread is None or thread.user_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Thread '{thread_id}' not found.",
        )
    return thread


@router.post("/", status_code=status.HTTP_201_CREATED)
def create_thread(
    body: ThreadCreate, session: SessionDep, user_id: CurrentUserIdDep
) -> ThreadPublic:
    """Create a conversation, safely accepting retries for a supplied ID.

    assistant-ui may retry initialization after a navigation or reconnect. A
    client-supplied thread ID is therefore treated as an idempotency key, but
    ownership is always enforced: an ID belonging to another user is never
    returned or overwritten.
    """
    thread_id = body.thread_id or str(uuid.uuid4())

    existing = session.get(Thread, thread_id)
    if existing is not None:
        if existing.user_id != user_id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A thread with this ID already exists.",
            )
        return ThreadPublic.model_validate(existing)

    thread = Thread(thread_id=thread_id, title=body.title, user_id=user_id)
    session.add(thread)
    try:
        session.commit()
    except IntegrityError:
        # Close the failed transaction before checking whether another request
        # won the same ID race. This keeps retries idempotent under concurrency.
        session.rollback()
        existing = session.get(Thread, thread_id)
        if existing is None:
            raise
        if existing.user_id != user_id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A thread with this ID already exists.",
            )
        return ThreadPublic.model_validate(existing)

    session.refresh(thread)
    return ThreadPublic.model_validate(thread)


@router.get("/")
def list_threads(
    session: SessionDep,
    user_id: CurrentUserIdDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ThreadList:
    threads = session.exec(
        select(Thread)
        .where(Thread.user_id == user_id)
        .order_by(Thread.created_at.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    total = session.exec(
        select(func.count()).select_from(Thread).where(Thread.user_id == user_id)
    ).one()
    return ThreadList(
        threads=[ThreadPublic.model_validate(t) for t in threads],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{thread_id}")
def get_thread(
    thread_id: str, session: SessionDep, user_id: CurrentUserIdDep
) -> ThreadPublic:
    thread = _get_or_404(session, thread_id, user_id)
    return ThreadPublic.model_validate(thread)


@router.patch("/{thread_id}")
def update_thread(
    thread_id: str,
    body: ThreadUpdate,
    session: SessionDep,
    user_id: CurrentUserIdDep,
) -> ThreadPublic:
    """Rename a thread (assistant-ui calls this after title generation)."""
    thread = _get_or_404(session, thread_id, user_id)
    thread.title = body.title
    session.add(thread)
    session.commit()
    session.refresh(thread)
    return ThreadPublic.model_validate(thread)


@router.post("/{thread_id}/title")
async def generate_thread_title(
    thread_id: str,
    body: ThreadTitleRequest,
    session: SessionDep,
    user_id: CurrentUserIdDep,
) -> ThreadTitleResponse:
    """Generate and persist a conversation title from recent messages.

    Idempotent: once a thread has a real (non-default) title, this returns the
    existing title without calling the model, so repeat triggers after page
    reloads are cheap and never overwrite a title — including manual renames.
    """
    thread = _get_or_404(session, thread_id, user_id)
    if thread.title and thread.title != DEFAULT_THREAD_TITLE:
        return ThreadTitleResponse(thread_id=thread_id, title=thread.title)

    title = await _generate_title(body.messages)
    if title != DEFAULT_THREAD_TITLE:
        thread.title = title
        session.add(thread)
        session.commit()
    return ThreadTitleResponse(thread_id=thread_id, title=title)


@router.delete("/{thread_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_thread(
    thread_id: str, session: SessionDep, user_id: CurrentUserIdDep
) -> None:
    thread = _get_or_404(session, thread_id, user_id)
    if thread.sandbox_id:
        try:
            kill_sandbox(thread.sandbox_id)
            logger.info("Killed sandbox %s", thread.sandbox_id)
        except Exception as e:
            logger.warning("Could not kill sandbox %s: %s", thread.sandbox_id, e)
    session.delete(thread)
    session.commit()
