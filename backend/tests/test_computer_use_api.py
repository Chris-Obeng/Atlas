from fastapi.testclient import TestClient

from app.api.dependencies import get_agent, get_current_user_id, get_existing_thread
from app.core.database import get_session
from app.main import app
from app.schemas.thread import Thread


class FakeSession:
    def __init__(self, thread=None):
        self.thread = thread

    def get(self, model, thread_id):
        if self.thread and self.thread.thread_id == thread_id:
            return self.thread
        return None


def test_stream_url_returns_404_for_missing_thread():
    app.dependency_overrides[get_session] = lambda: FakeSession()
    app.dependency_overrides[get_agent] = lambda: object()
    app.dependency_overrides[get_current_user_id] = lambda: "user-test"
    app.dependency_overrides[get_existing_thread] = lambda: (_ for _ in ()).throw(
        __import__("fastapi").HTTPException(status_code=404, detail="Not found")
    )

    try:
        response = TestClient(app).get(
            "/v1/threads/missing/sandbox/stream_url"
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 404


def test_stream_url_returns_404_without_sandbox():
    app.dependency_overrides[get_session] = lambda: FakeSession(
        Thread(thread_id="thread-1")
    )
    app.dependency_overrides[get_agent] = lambda: object()
    app.dependency_overrides[get_current_user_id] = lambda: "user-test"
    app.dependency_overrides[get_existing_thread] = lambda: Thread(
        thread_id="thread-1", user_id="user-test"
    )

    try:
        response = TestClient(app).get(
            "/v1/threads/thread-1/sandbox/stream_url"
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 404


def test_stream_url_uses_authenticated_helper(monkeypatch):
    thread = Thread(thread_id="thread-1", sandbox_id="sandbox-1", user_id="user-test")
    app.dependency_overrides[get_session] = lambda: FakeSession(thread)
    app.dependency_overrides[get_agent] = lambda: object()
    app.dependency_overrides[get_current_user_id] = lambda: "user-test"
    app.dependency_overrides[get_existing_thread] = lambda: thread
    monkeypatch.setattr(
        "app.api.v1.computer_use.get_stream_url",
        lambda sandbox_id: "https://stream.example/authenticated",
    )

    try:
        response = TestClient(app).get(
            "/v1/threads/thread-1/sandbox/stream_url"
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json() == {
        "thread_id": "thread-1",
        "sandbox_id": "sandbox-1",
        "stream_url": "https://stream.example/authenticated",
    }
