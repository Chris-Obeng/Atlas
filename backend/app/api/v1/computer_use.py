"""Computer Use endpoint — GET VNC stream URL for a thread's sandbox."""

from __future__ import annotations

import asyncio
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, status

from app.api.dependencies import ExistingThreadDep
from app.deepagent.e2b import get_stream_url
from app.schemas.chat import SandboxStreamResponse

router = APIRouter(prefix="/threads", tags=["computer-use"])


@router.get("/{thread_id}/sandbox/stream_url")
async def get_sandbox_stream_url(
    thread_id: Annotated[str, Path()],
    thread: ExistingThreadDep,
) -> SandboxStreamResponse:
    """Start VNC streaming for the thread's E2B sandbox and return the URL."""
    if not thread.sandbox_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No sandbox yet — send a computer use message first.",
        )

    try:
        stream_url = await asyncio.to_thread(get_stream_url, thread.sandbox_id)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not connect to sandbox.",
        ) from e

    return SandboxStreamResponse(
        thread_id=thread_id, sandbox_id=thread.sandbox_id, stream_url=stream_url
    )
