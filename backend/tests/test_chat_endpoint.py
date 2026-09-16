import inspect

from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.api.dependencies import get_agent, get_existing_thread
from app.api.v1 import chat as chat_module
from app.core.database import get_session
from app.main import app
from app.schemas.thread import ChatMessage, Thread


class StreamingAgent:
    async def astream_events(self, *args, **kwargs):
        yield {
            "event": "on_chat_model_stream",
            "data": {"chunk": type("Chunk", (), {"content": "hello"})()},
        }

    async def aget_state(self, config):
        return type("State", (), {"next": (), "tasks": ()})()


def test_chat_is_async_generator_endpoint():
    assert inspect.isasyncgenfunction(chat_module.chat)


def test_chat_endpoint_awaits_stream_without_runtime_warning(monkeypatch):
    async def no_pause(thread_id):
        return None

    monkeypatch.setattr(chat_module, "_pause_sandbox_if_exists", no_pause)
    app.dependency_overrides[get_existing_thread] = lambda: Thread(
        thread_id="thread-1"
    )
    app.dependency_overrides[get_agent] = lambda: StreamingAgent()

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(Thread(thread_id="thread-1", user_id="test-user"))
        session.commit()
        app.dependency_overrides[get_session] = lambda: session
        try:
            response = TestClient(app).post(
                "/v1/threads/thread-1/chat",
                json={"message": "hello"},
            )
        finally:
            app.dependency_overrides.clear()
        messages = session.exec(
            select(ChatMessage).where(ChatMessage.thread_id == "thread-1")
        ).all()

    assert response.status_code == 200
    assert 'event: text_delta' in response.text
    assert 'data: {"token": "hello"}' in response.text
