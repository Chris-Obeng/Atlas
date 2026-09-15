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

    def fake_context(kind, value):
        @asynccontextmanager
        async def manager(conn_string):
            calls.append((kind, conn_string))
            yield value

        return manager

    monkeypatch.setattr(
        main,
        "checkpointer_context",
        fake_context("saver", saver),
    )
    monkeypatch.setattr(
        main,
        "store_context",
        fake_context("store", store),
    )
    monkeypatch.setattr(main, "create_db_and_tables", lambda: None)
    compiled_agent = object()
    monkeypatch.setattr(
        agent_module, "create_agent", lambda checkpointer, graph_store: compiled_agent
    )

    async def run():
        async with main.lifespan(main.app):
            assert calls == [
                ("saver", main.settings.postgres_dsn),
                ("store", main.settings.postgres_dsn),
            ]
            assert agent_module.agent is compiled_agent
        assert agent_module.agent is None

    asyncio.run(run())

    assert calls == [
        ("saver", main.settings.postgres_dsn),
        ("store", main.settings.postgres_dsn),
    ]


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
