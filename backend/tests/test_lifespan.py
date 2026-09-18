import asyncio
from contextlib import asynccontextmanager

import pytest
from sqlalchemy import create_engine as create_sqlalchemy_engine, text

from app import main
from app.deepagent import agent as agent_module


class FakePersistence:
    def __init__(self):
        self.setup_called = False

    async def setup(self):
        self.setup_called = True


def test_lifespan_uses_async_persistence_and_resets_agent(monkeypatch):
    saver = FakePersistence()
    store = FakePersistence()
    calls = []

    @asynccontextmanager
    async def fake_persistence(conn_string):
        calls.append(conn_string)
        yield saver, store

    monkeypatch.setattr(main, "persistence_context", fake_persistence)
    monkeypatch.setattr(main, "create_db_and_tables", lambda: None)
    compiled_agent = object()
    received = []

    def fake_create_agent(checkpointer, graph_store, system_prompt=""):
        received.append((checkpointer, graph_store))
        return compiled_agent

    monkeypatch.setattr(agent_module, "create_agent", fake_create_agent)

    async def run():
        async with main.lifespan(main.app):
            assert calls == [main.settings.postgres_dsn]
            assert received == [(saver, store), (saver, store)]
            assert agent_module.agent is compiled_agent
            assert agent_module.voice_agent is compiled_agent
        assert agent_module.agent is None
        assert agent_module.voice_agent is None

    asyncio.run(run())

    assert calls == [main.settings.postgres_dsn]


def test_lifespan_stops_when_thread_ownership_schema_is_missing(monkeypatch):
    test_engine = create_sqlalchemy_engine("sqlite://")
    with test_engine.begin() as connection:
        connection.execute(
            text(
                "CREATE TABLE thread ("
                "thread_id VARCHAR PRIMARY KEY, title VARCHAR NOT NULL, "
                "created_at DATETIME NOT NULL, sandbox_id VARCHAR)"
            )
        )
    monkeypatch.setattr("app.core.database.engine", test_engine)

    async def run():
        async with main.lifespan(main.app):
            pass

    with pytest.raises(
        RuntimeError,
        match=r"Database migration required: thread\.user_id column is missing\.",
    ) as exc_info:
        asyncio.run(run())

    message = str(exc_info.value)
    assert "SQLModel" in message
    assert ".sql" not in message
