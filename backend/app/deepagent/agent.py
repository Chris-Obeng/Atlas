from dataclasses import dataclass
from typing import Any

from deepagents import create_deep_agent
from deepagents.backends import CompositeBackend, StateBackend, StoreBackend
from langchain.tools import ToolRuntime, tool

from app.deepagent.agenttools.computer_use import ComputerUseInput, ComputerUseTool

from app.deepagent.agenttools.fetch_url import fetch_url
from app.deepagent.agenttools.web_search import internet_search
from app.deepagent.utils.model import model
from app.deepagent.utils.prompts import SYSTEM_PROMPT, VOICE_PROMPT_SUFFIX

agent: Any = None
# Speech-to-speech variant used by /v1/voice/think. Shares the same
# checkpointer/store, so voice turns and text turns live in one history.
voice_agent: Any = None


@dataclass(frozen=True)
class AgentContext:
    """Runtime context injected into every tool call (OSS LangGraph
    `Runtime.context` — passed via `context=...` at invoke time; does not
    depend on LangSmith Platform's `server_info`)."""

    thread_id: str
    user_id: str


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


def create_agent(
    checkpointer: Any, store: Any, system_prompt: str = SYSTEM_PROMPT
) -> Any:
    """Build the Deep Agent with Postgres-backed checkpointer and store."""
    # /memories/ is routed to the persistent store, namespaced per user so
    # memories survive across conversations and stay private to their owner.
    # Everything else stays in thread-scoped state.
    backend = CompositeBackend(
        default=StateBackend(),
        routes={
            "/memories/": StoreBackend(
                namespace=lambda rt: (rt.context.user_id, "memories"),
                store=store,
            ),
        },
    )

    return create_deep_agent(
        model=model,
        tools=[internet_search, fetch_url, computer_use],
        backend=backend,
        system_prompt=system_prompt,
        context_schema=AgentContext,
        checkpointer=checkpointer,
        store=store,
    )
