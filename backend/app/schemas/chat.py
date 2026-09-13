from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    """Body for POST /v1/threads/{thread_id}/chat."""

    message: Annotated[str, Field(min_length=1, description="User message")]


class ResumeRequest(BaseModel):
    """Body for POST /v1/threads/{thread_id}/resume.

    decision:
        - "approve"  — let the tool call proceed as-is
        - "edit"     — run the tool with `edited_input` instead of the original
        - "reject"   — cancel the tool call entirely
    """

    decision: Literal["approve", "edit", "reject"]
    edited_input: dict[str, Any] | None = None


class TextDeltaData(BaseModel):
    """Incremental text token from the model."""

    token: str


class ToolStartData(BaseModel):
    """The agent is about to call a tool."""

    tool_name: str
    tool_input: dict[str, Any]
    run_id: str


class ToolEndData(BaseModel):
    """A tool call completed."""

    tool_name: str
    tool_output: Any
    run_id: str


class DoneData(BaseModel):
    """The agent finished responding."""

    content: str


class InterruptData(BaseModel):
    """The agent is paused and awaiting human approval for a tool call."""

    tool_name: str
    tool_input: dict[str, Any]


class ErrorData(BaseModel):
    """An error occurred during streaming."""

    message: str


class ThreadStateResponse(BaseModel):
    """Response for GET /v1/threads/{thread_id}/state."""

    thread_id: str
    is_interrupted: bool
    pending_tool: str | None = None
    pending_input: dict[str, Any] | None = None


class SandboxStreamResponse(BaseModel):
    """Response for GET /v1/threads/{thread_id}/sandbox/stream_url."""

    thread_id: str
    sandbox_id: str
    stream_url: str
