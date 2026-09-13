import inspect

from fastapi.testclient import TestClient

from app.api.dependencies import get_agent, get_existing_thread
from app.api.v1 import chat as chat_module
from app.main import app
from app.schemas.thread import Thread


class StreamingAgent:
    async def astream_events(self, *args, **kwargs):
        yield {
            "event": "on_chat_model_stream",
            "data": {"chunk": type("Chunk", (), {"content": "hello"})()},
        }

    def get_state(self, config):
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

    try:
        response = TestClient(app).post(
            "/v1/threads/thread-1/chat",
            json={"message": "hello"},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert 'event: text_delta' in response.text
    assert 'data: {"token": "hello"}' in response.text
