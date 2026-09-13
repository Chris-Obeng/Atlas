from fastapi.testclient import TestClient

from app.api.dependencies import get_agent, get_current_user_id
from app.core.database import get_session
from app.deepagent import e2b as e2b_module
from app.main import app
from app.schemas.thread import Thread


class FakeSession:
    def __init__(self, thread):
        self.thread = thread
        self.deleted = None
        self.committed = False

    def get(self, model, thread_id):
        if self.thread and self.thread.thread_id == thread_id:
            return self.thread
        return None

    def delete(self, thread):
        self.deleted = thread

    def commit(self):
        self.committed = True


def test_delete_thread_uses_lifecycle_helper_and_deletes_record(monkeypatch):
    thread = Thread(thread_id="thread-1", sandbox_id="sandbox-1", user_id="user-test")
    session = FakeSession(thread)
    killed = []
    monkeypatch.setattr(
        "app.api.v1.threads.kill_sandbox", lambda sandbox_id: killed.append(sandbox_id)
    )
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_agent] = lambda: object()
    app.dependency_overrides[get_current_user_id] = lambda: "user-test"

    try:
        response = TestClient(app).delete("/v1/threads/thread-1")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 204
    assert killed == ["sandbox-1"]
    assert session.deleted is thread
    assert session.committed


def test_delete_thread_continues_when_cleanup_fails(monkeypatch):
    thread = Thread(thread_id="thread-1", sandbox_id="sandbox-1", user_id="user-test")
    session = FakeSession(thread)

    def fail_cleanup(_sandbox_id):
        raise RuntimeError("E2B unavailable")

    monkeypatch.setattr("app.api.v1.threads.kill_sandbox", fail_cleanup)
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_agent] = lambda: object()
    app.dependency_overrides[get_current_user_id] = lambda: "user-test"

    try:
        response = TestClient(app).delete("/v1/threads/thread-1")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 204
    assert session.deleted is thread
    assert session.committed
