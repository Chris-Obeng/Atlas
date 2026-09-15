"""Internal user-sync endpoint driven by verified Clerk webhook events.

Authentication uses a server-only shared secret, not Clerk session tokens,
because the caller is the Next.js webhook route, not a browser.
"""

import secrets
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlmodel import Session

from app.core.config import settings
from app.core.database import SessionDep
from app.schemas.user import User, UserSyncEvent, UserSyncResponse

router = APIRouter(prefix="/users", tags=["users"])

SUPPORTED_EVENTS = {"user.created", "user.updated", "user.deleted"}


def _internal_secret(
    x_atlas_internal_secret: Annotated[str | None, Header()] = None,
) -> None:
    if (
        not settings.internal_api_secret
        or not x_atlas_internal_secret
        or not secrets.compare_digest(
            x_atlas_internal_secret, settings.internal_api_secret
        )
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid internal secret.",
        )


def _primary_email(event: UserSyncEvent) -> str | None:
    data = event.data
    if not data.email_addresses:
        return None
    for address in data.email_addresses:
        if data.primary_email_address_id and address.id == data.primary_email_address_id:
            return address.email_address
    return data.email_addresses[0].email_address


def _upsert_user(
    session: Session, event: UserSyncEvent, user: User | None
) -> User:
    data = event.data
    if user is None:
        user = User(
            id=data.id,
            email=_primary_email(event),
            first_name=data.first_name,
            last_name=data.last_name,
            image_url=data.image_url,
        )
    else:
        user.email = _primary_email(event)
        user.first_name = data.first_name
        user.last_name = data.last_name
        user.image_url = data.image_url
        user.updated_at = datetime.now(timezone.utc)
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


@router.post("/sync", response_model=UserSyncResponse)
def sync_user(
    event: UserSyncEvent,
    session: SessionDep,
    _secret: Annotated[None, Depends(_internal_secret)],
) -> UserSyncResponse:
    """Apply a Clerk user lifecycle event.

    The upsert is idempotent, so retried Svix deliveries (same `svix-id`
    payload) converge to the same row without duplicates.
    """
    if event.type not in SUPPORTED_EVENTS:
        return UserSyncResponse(id=event.data.id, action="ignored")

    if event.type == "user.deleted":
        user = session.get(User, event.data.id)
        if user is not None:
            session.delete(user)
            session.commit()
        return UserSyncResponse(id=event.data.id, action="deleted")

    user = session.get(User, event.data.id)
    existed = user is not None
    _upsert_user(session, event, user)
    return UserSyncResponse(
        id=event.data.id, action="updated" if existed else "created"
    )
