import asyncio
import threading

import e2b_desktop

import app.deepagent.agenttools.computer_use as computer_use_module
from app.deepagent.agenttools.computer_use import ComputerUseTool


class FakeSession:
    records = {}
    instances = []

    def __init__(self, engine):
        self.engine = engine
        self.added = []
        self.committed = False
        self.closed = False
        self.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        self.closed = True

    def get(self, model, thread_id):
        return self.records.get(thread_id)

    def add(self, value):
        self.added.append(value)

    def commit(self):
        self.committed = True


def test_load_sandbox_id_uses_short_lived_sync_session(monkeypatch):
    thread = type("ThreadRecord", (), {"sandbox_id": "sandbox-1"})()
    FakeSession.records = {"thread-1": thread}
    FakeSession.instances = []
    engine = object()
    monkeypatch.setattr(computer_use_module, "Session", FakeSession, raising=False)
    monkeypatch.setattr(computer_use_module, "engine", engine, raising=False)

    result = asyncio.run(ComputerUseTool(thread_id="thread-1")._load_sandbox_id())

    assert result == "sandbox-1"
    assert len(FakeSession.instances) == 1
    assert FakeSession.instances[0].engine is engine
    assert FakeSession.instances[0].closed


def test_save_sandbox_id_uses_short_lived_sync_session(monkeypatch):
    thread = type("ThreadRecord", (), {"sandbox_id": None})()
    FakeSession.records = {"thread-1": thread}
    FakeSession.instances = []
    monkeypatch.setattr(computer_use_module, "Session", FakeSession, raising=False)
    monkeypatch.setattr(computer_use_module, "engine", object(), raising=False)

    asyncio.run(
        ComputerUseTool(thread_id="thread-1")._save_sandbox_id("sandbox-2")
    )

    session = FakeSession.instances[0]
    assert thread.sandbox_id == "sandbox-2"
    assert session.added == [thread]
    assert session.committed
    assert session.closed


def test_sandbox_creation_runs_off_event_loop(monkeypatch):
    create_thread_id = None

    class FakeSandbox:
        sandbox_id = "sandbox-new"

        @classmethod
        def create(cls, **kwargs):
            nonlocal create_thread_id
            create_thread_id = threading.get_ident()
            return cls()

    tool = ComputerUseTool(thread_id="thread-1")

    async def no_existing_sandbox():
        return None

    async def save_sandbox_id(sandbox_id):
        assert sandbox_id == "sandbox-new"

    monkeypatch.setattr(e2b_desktop, "Sandbox", FakeSandbox)
    monkeypatch.setattr(tool, "_load_sandbox_id", no_existing_sandbox)
    monkeypatch.setattr(tool, "_save_sandbox_id", save_sandbox_id)

    async def run():
        event_loop_thread_id = threading.get_ident()
        sandbox = await tool._get_sandbox()
        return event_loop_thread_id, sandbox

    event_loop_thread_id, sandbox = asyncio.run(run())

    assert sandbox.sandbox_id == "sandbox-new"
    assert create_thread_id != event_loop_thread_id
