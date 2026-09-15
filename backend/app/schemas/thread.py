import uuid
from datetime import datetime
from typing import Annotated

from sqlmodel import Field, Relationship, SQLModel


class Thread(SQLModel, table=True):
    thread_id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    title: str = Field(default="New conversation", max_length=255)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    sandbox_id: str | None = Field(default=None)
    user_id: str = Field(index=True)
    messages: list["ChatMessage"] = Relationship(
        back_populates="thread", cascade_delete=True
    )


class ChatMessage(SQLModel, table=True):
    """An append-only, application-visible message in a conversation."""

    message_id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    thread_id: str = Field(
        foreign_key="thread.thread_id", index=True, ondelete="CASCADE"
    )
    role: str = Field(max_length=32, index=True)
    content: str
    created_at: datetime = Field(default_factory=datetime.utcnow, index=True)
    thread: Thread = Relationship(back_populates="messages")


class ThreadCreate(SQLModel):
    thread_id: str | None = Field(default=None, index=True)
    title: Annotated[str, Field(max_length=255)] = "New conversation"


class ChatMessagePublic(SQLModel):
    message_id: str
    thread_id: str
    role: str
    content: str
    created_at: datetime


class ThreadUpdate(SQLModel):
    """Fields a client may update on a thread. Currently only the title."""

    title: Annotated[str, Field(min_length=1, max_length=255)]


class ThreadTitleMessage(SQLModel):
    """A single transcript line sent for title generation."""

    role: str
    content: str


class ThreadTitleRequest(SQLModel):
    """Body for POST /threads/{id}/title — recent messages for context."""

    messages: list[ThreadTitleMessage] = []


class ThreadTitleOutput(SQLModel):
    """Structured output returned by the model for title generation."""

    title: Annotated[
        str,
        Field(
            description=(
                "Short, meaningful conversation title: 2-5 words naming "
                "the concrete topic or task, under 40 characters"
            ),
            max_length=60,
        ),
    ]


class ThreadTitleResponse(SQLModel):
    thread_id: str
    title: str


class ThreadPublic(SQLModel):
    thread_id: str
    title: str
    created_at: datetime
    sandbox_id: str | None = None


class ThreadList(SQLModel):
    threads: list[ThreadPublic]
    total: int
    limit: int
    offset: int
