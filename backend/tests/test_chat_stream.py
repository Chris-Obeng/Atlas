from fastapi.testclient import TestClient

from app.api.dependencies import get_agent, get_existing_thread
from app.api.v1 import chat as chat_module
from app.main import app
from app.schemas.chat import TextDeltaData
from app.schemas.thread import Thread


class StreamingAgent:
    async def astream_events(self, *args, **kwargs):
        yield {
            "event": "on_chat_model_stream",
            "data": {"chunk": type("Chunk", (), {"content": "hello"})()},
        }

    def get_state(self, config):
        return type("State", (), {"next": (), "tasks": ()})()


def test_sse_keeps_structured_data_for_single_encoding():
    event = chat_module._sse("text_delta", TextDeltaData(token="hi"))

    assert event.event == "text_delta"
    assert event.data == {"token": "hi"}


def test_state_reports_no_interrupt_without_hitl():
    result = chat_module.get_thread_state(
        "thread-1", StreamingAgent(), Thread(thread_id="thread-1")
    )

    assert result.is_interrupted is False
    assert result.pending_tool is None
    assert result.pending_input is None


def test_chat_endpoint_streams_without_unawaited_coroutine(monkeypatch):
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
    assert "event: text_delta" in response.text
    assert 'data: {"token": "hello"}' in response.text
