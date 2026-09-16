from deepagents.backends import CompositeBackend
from langgraph.checkpoint.memory import MemorySaver
from langgraph.store.memory import InMemoryStore

import app.deepagent.agent as agent_module
from app.deepagent.agent import AgentContext, create_agent


def test_create_agent_uses_current_backend_api():
    graph = create_agent(MemorySaver(), InMemoryStore())

    assert graph is not None


def test_create_agent_registers_computer_use(monkeypatch):
    captured = {}

    def fake_create_deep_agent(**kwargs):
        captured.update(kwargs)
        return object()

    monkeypatch.setattr(agent_module, "create_deep_agent", fake_create_deep_agent)
    store = InMemoryStore()

    create_agent(MemorySaver(), store)

    assert isinstance(captured["backend"], CompositeBackend)
    assert captured["context_schema"] is AgentContext
    assert {tool.name for tool in captured["tools"]} == {
        "internet_search",
        "fetch_url",
        "computer_use",
    }


def test_agent_context_carries_thread_id():
    context = AgentContext(thread_id="thread-1", user_id="user-1")
    assert context.thread_id == "thread-1"
    assert context.user_id == "user-1"
