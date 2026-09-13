import uuid
from datetime import datetime
from typing import Annotated

from sqlmodel import Field, SQLModel


class Thread(SQLModel, table=True):
    thread_id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    title: str = Field(default="New conversation", max_length=255)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    sandbox_id: str | None = Field(default=None)
    user_id: str = Field(index=True)


class ThreadCreate(SQLModel):
    title: Annotated[str, Field(max_length=255)] = "New conversation"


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
