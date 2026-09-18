from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncIterable
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Path, status
from fastapi.sse import EventSourceResponse, ServerSentEvent
from langgraph.types import Command
from sqlmodel import Session, select

from app.api.dependencies import AgentDep, ExistingThreadDep
from app.core.database import SessionDep
from app.deepagent.agent import AgentContext
from app.deepagent.agenttools.computer_use import ComputerUseTool
from app.deepagent.e2b import pause_sandbox
from app.schemas.chat import (
    ChatRequest,
    DoneData,
    ErrorData,
    InterruptData,
    ResumeRequest,
    TextDeltaData,
    ThreadStateResponse,
    ToolEndData,
    ToolStartData,
)
from app.schemas.thread import ChatMessage, ChatMessagePublic

router = APIRouter(prefix="/threads", tags=["chat"])

logger = logging.getLogger(__name__)


def _sse(event: str, data: Any) -> ServerSentEvent:
    payload = data.model_dump(mode="json") if hasattr(data, "model_dump") else data
    return ServerSentEvent(data=payload, event=event)


def _build_config(thread_id: str) -> dict:
    return {"configurable": {"thread_id": thread_id}}


async def _is_interrupted(
    agent: Any, config: dict
) -> tuple[bool, str | None, dict | None]:
    try:
        # Must be the async API: AsyncPostgresSaver's sync methods raise
        # InvalidStateError when called on the event-loop thread, which used
        # to be swallowed below and made every thread look non-interrupted.
        state = await agent.aget_state(config)
    except Exception:
        return False, None, None
    if not state.next:
        return False, None, None
    for task in state.tasks:
        for interrupt in getattr(task, "interrupts", []):
            value = getattr(interrupt, "value", {}) or {}
            return True, value.get("tool_name"), value.get("tool_input")
    return True, None, None


def _unwrap_tool_output(output: Any) -> Any:
    """Reduce a LangChain `ToolMessage` to the tool's own return value.

    Tools invoked through a tool call emit `ToolMessage` objects on
    `on_tool_end`; the SSE contract promises the raw result instead. JSON
    content (e.g. Tavily's dict serialized into the message) is parsed back
    so the client sees structured data, not an escaped string.
    """
    content = getattr(output, "content", output)
    if isinstance(content, str):
        try:
            return json.loads(content)
        except (ValueError, TypeError):
            return content
    return content


_THINK_OPEN = "<think>"
_THINK_CLOSE = "</think>"


def _partial_tag_suffix_len(buffer: str, tag: str) -> int:
    """Length of a fragment of `tag` sitting at the end of `buffer`."""
    for size in range(len(tag) - 1, 0, -1):
        if buffer.endswith(tag[:size]):
            return size
    return 0


class _ThinkTagFilter:
    """Strip inline `&lt;think&gt;...&lt;/think&gt;` reasoning from a token stream.

    The gateway inlines a reasoning model's chain of thought into `content`
    for *streaming* responses (non-streaming responses return it in a separate
    `reasoning` field, leaving `content` clean). Those tags must never reach
    the chat UI, and a tag can be split across chunks, so a trailing fragment
    that might still be part of a tag is held back until the next token
    resolves it.
    """

    def __init__(self) -> None:
        self._buffer = ""
        self._in_think = False

    def feed(self, token: str) -> str:
        """Add a token and return the text that is safe to emit now."""
        self._buffer += token
        emitted: list[str] = []

        while self._buffer:
            if self._in_think:
                end = self._buffer.find(_THINK_CLOSE)
                if end == -1:
                    # Hold back only a tail that could be a partial closing tag.
                    self._buffer = self._buffer[-(len(_THINK_CLOSE) - 1) :]
                    break
                self._buffer = self._buffer[end + len(_THINK_CLOSE) :]
                self._in_think = False
                continue

            start = self._buffer.find(_THINK_OPEN)
            if start != -1:
                emitted.append(self._buffer[:start])
                self._buffer = self._buffer[start + len(_THINK_OPEN) :]
                self._in_think = True
                continue

            keep = _partial_tag_suffix_len(self._buffer, _THINK_OPEN)
            if keep:
                emitted.append(self._buffer[:-keep])
                self._buffer = self._buffer[-keep:]
            else:
                emitted.append(self._buffer)
                self._buffer = ""
            break

        return "".join(emitted)

    def flush(self) -> str:
        """Release held-back text once the stream ends.

        An unterminated block is truncated reasoning, never real output, so it
        is dropped rather than shown.
        """
        buffered, self._buffer = self._buffer, ""
        return "" if self._in_think else buffered


async def _pause_sandbox_if_exists(thread_id: str) -> None:
    """Pause the sandbox to save costs when agent execution ends."""
    try:
        sandbox_id = await ComputerUseTool(thread_id=thread_id)._load_sandbox_id()
        if sandbox_id:
            await asyncio.to_thread(pause_sandbox, sandbox_id)
            logger.info("Paused sandbox for thread %s", thread_id)
    except Exception as e:
        logger.warning("Could not pause sandbox: %s", e)


# Strong refs to detached cleanup tasks — asyncio only guarantees a task
# runs to completion while something references it.
_background_tasks: set[asyncio.Task] = set()


def _schedule_background(coro: Any) -> None:
    """Run cleanup detached so it never delays the SSE stream closing.

    Pausing an E2B sandbox can take seconds; when it was awaited before the
    `done` event, the client stayed in "running" for that whole time.
    """
    task = asyncio.create_task(coro)
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)


async def _iter_agent_events(
    agent: Any,
    input_data: Any,
    config: dict,
    thread_id: str,
    user_id: str,
) -> AsyncIterable[tuple[str, Any]]:
    """Normalize `astream_events` v2 into simple tuples shared by the SSE chat
    route and the voice think endpoint:

    ("text", token) | ("tool_start", {name, input, run_id}) |
    ("tool_end", {name, output, run_id})
    """
    think_filter = _ThinkTagFilter()

    async for event in agent.astream_events(
        input_data,
        config=config,
        context=AgentContext(thread_id=thread_id, user_id=user_id),
        version="v2",
    ):
        kind = event.get("event", "")
        data = event.get("data", {})

        if kind == "on_chat_model_stream":
            chunk = data.get("chunk")
            token = ""
            if chunk and hasattr(chunk, "content"):
                content = chunk.content
                if isinstance(content, str):
                    token = content
                elif isinstance(content, list):
                    for block in content:
                        if isinstance(block, dict) and block.get("type") == "text":
                            token += block.get("text", "")
                        elif isinstance(block, str):
                            token += block
            token = think_filter.feed(token)
            if token:
                yield "text", token

        elif kind == "on_tool_start":
            tool_input = data.get("input") or {}
            yield (
                "tool_start",
                {
                    "name": event.get("name", "unknown"),
                    "input": tool_input
                    if isinstance(tool_input, dict)
                    else {"input": str(tool_input)},
                    "run_id": event.get("run_id", ""),
                },
            )

        elif kind == "on_tool_end":
            yield (
                "tool_end",
                {
                    "name": event.get("name", "unknown"),
                    "output": _unwrap_tool_output(data.get("output")),
                    "run_id": event.get("run_id", ""),
                },
            )

    # Nothing may stay buffered once the model stream has ended.
    tail = think_filter.flush()
    if tail:
        yield "text", tail


async def _stream_agent(
    agent: Any,
    input_data: Any,
    config: dict,
    thread_id: str,
    user_id: str,
    session: Session | None = None,
) -> AsyncIterable[ServerSentEvent]:
    final_content = ""

    try:
        async for kind, payload in _iter_agent_events(
            agent, input_data, config, thread_id, user_id
        ):
            if kind == "text":
                final_content += payload
                yield _sse("text_delta", TextDeltaData(token=payload))
            elif kind == "tool_start":
                yield _sse(
                    "tool_start",
                    ToolStartData(
                        tool_name=payload["name"],
                        tool_input=payload["input"],
                        run_id=payload["run_id"],
                    ),
                )
            elif kind == "tool_end":
                yield _sse(
                    "tool_end",
                    ToolEndData(
                        tool_name=payload["name"],
                        tool_output=payload["output"],
                        run_id=payload["run_id"],
                    ),
                )

    except Exception as e:
        yield _sse("error", ErrorData(message=str(e)))
        return
    finally:
        # Detached: the pause must never delay `done`/`error` or hold the
        # response body open after the last event (that was the visible lag
        # before the run marked itself finished).
        _schedule_background(_pause_sandbox_if_exists(thread_id))

    is_interrupted, tool_name, tool_input = await _is_interrupted(agent, config)
    if is_interrupted:
        yield _sse(
            "interrupt",
            InterruptData(
                tool_name=tool_name or "unknown", tool_input=tool_input or {}
            ),
        )
    else:
        if final_content and session is not None:
            session.add(
                ChatMessage(
                    thread_id=thread_id, role="assistant", content=final_content
                )
            )
            session.commit()
        yield _sse("done", DoneData(content=final_content))


@router.post(
    "/{thread_id}/chat", response_class=EventSourceResponse, response_model=None
)
async def chat(
    thread_id: Annotated[str, Path()],
    body: ChatRequest,
    session: SessionDep,
    _thread: ExistingThreadDep,
    agent: AgentDep,
) -> AsyncIterable[ServerSentEvent]:
    """Stream agent response and persist the user turn before execution."""
    session.add(ChatMessage(thread_id=thread_id, role="user", content=body.message))
    session.commit()
    async for event in _stream_agent(
        agent,
        {"messages": [{"role": "user", "content": body.message}]},
        _build_config(thread_id),
        thread_id,
        _thread.user_id,
        session,
    ):
        yield event


@router.post(
    "/{thread_id}/resume", response_class=EventSourceResponse, response_model=None
)
async def resume(
    thread_id: Annotated[str, Path()],
    body: ResumeRequest,
    session: SessionDep,
    _thread: ExistingThreadDep,
    agent: AgentDep,
) -> AsyncIterable[ServerSentEvent]:
    """Resume an interrupted agent run."""
    config = _build_config(thread_id)
    is_interrupted, _, _ = await _is_interrupted(agent, config)
    if not is_interrupted:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Thread is not interrupted."
        )
    payload: dict[str, Any] = {"decision": body.decision}
    if body.decision == "edit" and body.edited_input:
        payload["edited_input"] = body.edited_input
    async for event in _stream_agent(
        agent,
        Command(resume=payload),
        config,
        thread_id,
        _thread.user_id,
        session,
    ):
        yield event


@router.get("/{thread_id}/messages")
def list_messages(
    thread_id: Annotated[str, Path()],
    session: SessionDep,
    _thread: ExistingThreadDep,
) -> list[ChatMessagePublic]:
    """Return the authenticated thread history in chronological order."""
    messages = session.exec(
        select(ChatMessage)
        .where(ChatMessage.thread_id == thread_id)
        .order_by(ChatMessage.created_at, ChatMessage.message_id)
    ).all()
    return [ChatMessagePublic.model_validate(message) for message in messages]


@router.get("/{thread_id}/state")
async def get_thread_state(
    thread_id: Annotated[str, Path()],
    _thread: ExistingThreadDep,
    agent: AgentDep,
) -> ThreadStateResponse:
    """Check if a thread is currently interrupted."""
    config = _build_config(thread_id)
    is_interrupted, tool_name, tool_input = await _is_interrupted(agent, config)
    return ThreadStateResponse(
        thread_id=thread_id,
        is_interrupted=is_interrupted,
        pending_tool=tool_name,
        pending_input=tool_input,
    )
