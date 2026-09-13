import logging
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status
from sqlmodel import func, select

from app.api.dependencies import CurrentUserIdDep
from app.core.database import SessionDep
from app.deepagent.e2b import kill_sandbox
from app.schemas.thread import Thread, ThreadCreate, ThreadList, ThreadPublic

router = APIRouter(prefix="/threads", tags=["threads"])

logger = logging.getLogger(__name__)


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
    thread = Thread.model_validate(body, update={"user_id": user_id})
    session.add(thread)
    session.commit()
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
