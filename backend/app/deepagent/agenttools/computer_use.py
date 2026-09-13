import asyncio
import base64
import logging
from typing import Any

from langchain.tools import BaseTool
from pydantic import BaseModel, Field
from sqlmodel import Session

from app.core.config import settings
from app.core.database import engine
from app.deepagent.e2b import connect_desktop, get_stream_url

logger = logging.getLogger(__name__)

_SANDBOX_TIMEOUT = 600


class ComputerUseInput(BaseModel):
    action: str = Field(
        description=(
            "Desktop action: 'screenshot', 'left_click', 'right_click', "
            "'double_click', 'move_mouse', 'drag', 'type', 'press', "
            "'scroll', 'run_command', 'open_url'."
        )
    )
    x: int | None = Field(default=None, description="X coordinate")
    y: int | None = Field(default=None, description="Y coordinate")
    end_x: int | None = Field(default=None, description="Drag end X")
    end_y: int | None = Field(default=None, description="Drag end Y")
    text: str | None = Field(default=None, description="Text to type or key to press")
    direction: str | None = Field(
        default=None, description="Scroll direction: 'up' or 'down'"
    )
    amount: int | None = Field(default=None, description="Scroll amount in ticks")
    command: str | None = Field(default=None, description="Shell command to run")
    url: str | None = Field(default=None, description="URL or file path to open")


class ComputerUseTool(BaseTool):
    """Control a persistent E2B Desktop sandbox tied to a conversation thread."""

    name: str = "computer_use"
    description: str = (
        "Control a virtual Linux desktop. Take screenshots to observe the screen, "
        "then click, type, scroll, press keys, run commands, or open URLs. "
        "Always take a screenshot first to see the current desktop state."
    )
    args_schema: type[BaseModel] = ComputerUseInput

    thread_id: str

    model_config = {"arbitrary_types_allowed": True}

    async def _get_sandbox(self) -> Any:
        """Get the sandbox for this thread — connect if exists, create if not."""
        from e2b_desktop import Sandbox

        sandbox_id = await self._load_sandbox_id()

        if sandbox_id:
            try:
                return await asyncio.to_thread(
                    connect_desktop,
                    sandbox_id,
                    timeout=_SANDBOX_TIMEOUT,
                )
            except Exception as e:
                logger.warning(
                    "Could not reconnect to desktop for thread %s; creating replacement",
                    self.thread_id,
                )

        sandbox = await asyncio.to_thread(
            Sandbox.create,
            api_key=settings.e2b_api_key,
            resolution=(1280, 800),
            dpi=96,
            timeout=_SANDBOX_TIMEOUT,
        )
        await self._save_sandbox_id(sandbox.sandbox_id)
        logger.info("Created desktop for thread %s", self.thread_id)
        return sandbox

    async def _load_sandbox_id(self) -> str | None:
        from app.schemas.thread import Thread

        with Session(engine) as session:
            thread = session.get(Thread, self.thread_id)
            return thread.sandbox_id if thread else None

    async def _save_sandbox_id(self, sandbox_id: str) -> None:
        from app.schemas.thread import Thread

        with Session(engine) as session:
            thread = session.get(Thread, self.thread_id)
            if thread:
                thread.sandbox_id = sandbox_id
                session.add(thread)
                session.commit()

    def _run(self, **kwargs: Any) -> str:
        # asyncio.run() is correct here — LangChain calls _run() from a thread
        # that may have no running event loop (Python 3.14 deprecated get_event_loop).
        return asyncio.run(self._arun(**kwargs))

    async def _arun(self, action: str, **kwargs: Any) -> str:
        sandbox = await self._get_sandbox()
        try:
            # E2B SDK calls are blocking — run them in a thread.
            return await asyncio.to_thread(_dispatch, sandbox, action, **kwargs)
        except Exception as e:
            logger.exception("computer_use '%s' failed", action)
            return f"Error executing '{action}': {e}"

    async def get_stream_url(self) -> str | None:
        """Start an authenticated VNC stream and return its URL."""
        sandbox_id = await self._load_sandbox_id()
        if not sandbox_id:
            return None
        return await asyncio.to_thread(get_stream_url, sandbox_id)


def _dispatch(sandbox: Any, action: str, **kw: Any) -> str:
    """Execute a single desktop action. Runs in a thread via asyncio.to_thread."""

    x, y = kw.get("x"), kw.get("y")

    if action == "screenshot":
        raw: bytearray = sandbox.screenshot()
        return "data:image/png;base64," + base64.b64encode(raw).decode()

    if action == "left_click":
        sandbox.left_click(x, y)
        return f"Left-clicked at ({x}, {y})."

    if action == "right_click":
        sandbox.right_click(x, y)
        return f"Right-clicked at ({x}, {y})."

    if action == "double_click":
        sandbox.double_click(x, y)
        return f"Double-clicked at ({x}, {y})."

    if action == "move_mouse":
        sandbox.move_mouse(x, y)
        return f"Mouse moved to ({x}, {y})."

    if action == "drag":
        end_x, end_y = kw.get("end_x"), kw.get("end_y")
        sandbox.drag((x, y), (end_x, end_y))
        return f"Dragged from ({x}, {y}) to ({end_x}, {end_y})."

    if action == "type":
        sandbox.write(kw.get("text", ""))
        return f"Typed: {kw.get('text')!r}"

    if action == "press":
        sandbox.press(kw.get("text", ""))
        return f"Pressed: {kw.get('text')!r}"

    if action == "scroll":
        direction = kw.get("direction") or "down"
        amount = kw.get("amount") or 3
        sandbox.scroll(direction, amount)
        return f"Scrolled {direction} by {amount} ticks."

    if action == "run_command":
        result = sandbox.commands.run(kw.get("command", ""))
        parts = [f"Exit code: {result.exit_code}"]
        if result.stdout:
            parts.append(f"stdout:\n{result.stdout}")
        if result.stderr:
            parts.append(f"stderr:\n{result.stderr}")
        return "\n".join(parts)

    if action == "open_url":
        sandbox.open(kw.get("url", ""))
        return f"Opened: {kw.get('url')}"

    return f"Unknown action '{action}'."
