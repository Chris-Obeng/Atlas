from datetime import datetime, timezone

from pydantic import BaseModel
from sqlmodel import Field, SQLModel


class User(SQLModel, table=True):
    """Persisted application user, mirrored from Clerk via webhook sync."""

    id: str = Field(primary_key=True)  # Clerk user id (token `sub`).
    email: str | None = Field(default=None, index=True)
    first_name: str | None = Field(default=None)
    last_name: str | None = Field(default=None)
    image_url: str | None = Field(default=None)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ClerkEmailAddress(BaseModel):
    id: str | None = None
    email_address: str


class ClerkUserData(BaseModel):
    """Subset of the Clerk webhook `data` payload needed for sync."""

    id: str
    email_addresses: list[ClerkEmailAddress] = []
    primary_email_address_id: str | None = None
    first_name: str | None = None
    last_name: str | None = None
    image_url: str | None = None


class UserSyncEvent(BaseModel):
    type: str
    data: ClerkUserData


class UserSyncResponse(BaseModel):
    id: str
    action: str