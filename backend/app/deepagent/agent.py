from dataclasses import dataclass
from typing import Any

from deepagents import create_deep_agent
from deepagents.backends import CompositeBackend, StateBackend, StoreBackend
from langchain.tools import ToolRuntime, tool

from app.deepagent.agenttools.computer_use import ComputerUseInput, ComputerUseTool

from app.deepagent.agenttools.fetch_url import fetch_url
from app.deepagent.agenttools.web_search import internet_search
from app.deepagent.utils.model import model
from app.deepagent.utils.prompts import SYSTEM_PROMPT

agent: Any = None


@dataclass(frozen=True)
class AgentContext:
    thread_id: str


@tool(args_schema=ComputerUseInput)
async def computer_use(
    action: str,
    runtime: ToolRuntime[AgentContext],
    **kwargs: Any,
) -> str:
    """Control the persistent E2B desktop assigned to this conversation."""
    return await ComputerUseTool(thread_id=runtime.context.thread_id)._arun(
        action=action, **kwargs
    )


def create_agent(checkpointer: Any, store: Any) -> Any:
    """Build the Deep Agent with Postgres-backed checkpointer and store."""
    backend = CompositeBackend(
        default=StateBackend(),
        routes={
            "/memories/": StoreBackend(
                namespace=lambda _runtime: ("memories",),
                store=store,
            ),
        },
    )

    return create_deep_agent(
        model=model,
        tools=[internet_search, fetch_url, computer_use],
        backend=backend,
        system_prompt=SYSTEM_PROMPT,
        context_schema=AgentContext,
        checkpointer=checkpointer,
        store=store,
    )
