from typing import Annotated, Any

from clerk_backend_api import AuthenticateRequestOptions, authenticate_request
from fastapi import Depends, HTTPException, Request, status
from sqlmodel import select

from app.core.config import settings
from app.core.database import SessionDep
from app.schemas.thread import Thread


def get_current_user_id(request: Request) -> str:
    auth_state = authenticate_request(
        request,
        AuthenticateRequestOptions(
            secret_key=settings.clerk_secret_key or None,
            jwt_key=settings.clerk_jwt_key or None,
            authorized_parties=settings.clerk_authorized_parties,
            accepts_token=["session_token"],
        ),
    )
    user_id = (auth_state.payload or {}).get("sub")
    if not auth_state.is_authenticated or not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user_id


CurrentUserIdDep = Annotated[str, Depends(get_current_user_id)]


async def get_agent() -> Any:
    from app.deepagent.agent import agent

    if agent is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Agent not ready."
        )
    return agent


def get_existing_thread(
    thread_id: str,
    session: SessionDep,
    user_id: CurrentUserIdDep,
) -> Thread:
    thread = session.exec(
        select(Thread).where(
            Thread.thread_id == thread_id,
            Thread.user_id == user_id,
        )
    ).first()
    if thread is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Thread '{thread_id}' not found.",
        )
    return thread


AgentDep = Annotated[Any, Depends(get_agent)]
ExistingThreadDep = Annotated[Thread, Depends(get_existing_thread)]
