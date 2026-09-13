from types import SimpleNamespace

from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel, create_engine
from sqlmodel.pool import StaticPool

from app.api.dependencies import get_current_user_id
from app.core.database import get_session
from app.main import app
from app.schemas.thread import Thread


def _test_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


def test_threads_require_authentication(monkeypatch):
    monkeypatch.setattr(
        "app.api.dependencies.authenticate_request",
        lambda _request, _options: SimpleNamespace(
            is_authenticated=False, payload=None
        ),
    )

    response = TestClient(app).get("/v1/threads/")

    assert response.status_code == 401


def test_thread_list_contains_only_authenticated_users_threads():
    session_generator = _test_session()
    session = next(session_generator)
    session.add(Thread(thread_id="mine", user_id="user-a", title="Mine"))
    session.add(Thread(thread_id="theirs", user_id="user-b", title="Theirs"))
    session.commit()
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_current_user_id] = lambda: "user-a"

    try:
        response = TestClient(app).get("/v1/threads/")
    finally:
        app.dependency_overrides.clear()
        session_generator.close()

    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert [item["thread_id"] for item in response.json()["threads"]] == ["mine"]


def test_authenticated_user_cannot_read_another_users_thread():
    session_generator = _test_session()
    session = next(session_generator)
    session.add(Thread(thread_id="theirs", user_id="user-b", title="Theirs"))
    session.commit()
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_current_user_id] = lambda: "user-a"

    try:
        response = TestClient(app).get("/v1/threads/theirs")
    finally:
        app.dependency_overrides.clear()
        session_generator.close()

    assert response.status_code == 404


def test_created_thread_is_owned_by_authenticated_user():
    session_generator = _test_session()
    session = next(session_generator)
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_current_user_id] = lambda: "user-a"

    try:
        response = TestClient(app).post(
            "/v1/threads/", json={"title": "Owned conversation"}
        )
        stored = session.get(Thread, response.json()["thread_id"])
    finally:
        app.dependency_overrides.clear()
        session_generator.close()

    assert response.status_code == 201
    assert stored is not None
    assert stored.user_id == "user-a"
    assert "user_id" not in response.json()


def test_foreign_thread_routes_return_not_found():
    session_generator = _test_session()
    session = next(session_generator)
    session.add(
        Thread(
            thread_id="theirs",
            user_id="user-b",
            title="Theirs",
            sandbox_id="sandbox-b",
        )
    )
    session.commit()
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_current_user_id] = lambda: "user-a"

    try:
        client = TestClient(app)
        responses = [
            client.get("/v1/threads/theirs"),
            client.delete("/v1/threads/theirs"),
            client.post("/v1/threads/theirs/chat", json={"message": "Hello"}),
            client.post(
                "/v1/threads/theirs/resume", json={"decision": "approve"}
            ),
            client.get("/v1/threads/theirs/state"),
            client.get("/v1/threads/theirs/sandbox/stream_url"),
        ]
    finally:
        app.dependency_overrides.clear()
        session_generator.close()

    assert [response.status_code for response in responses] == [404] * 6


def test_sandbox_stream_hides_provider_error(monkeypatch):
    session_generator = _test_session()
    session = next(session_generator)
    session.add(
        Thread(
            thread_id="mine",
            user_id="user-a",
            title="Mine",
            sandbox_id="sandbox-a",
        )
    )
    session.commit()
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_current_user_id] = lambda: "user-a"
    monkeypatch.setattr(
        "app.api.v1.computer_use.get_stream_url",
        lambda _sandbox_id: (_ for _ in ()).throw(
            RuntimeError("provider-secret-detail")
        ),
    )

    try:
        response = TestClient(app).get("/v1/threads/mine/sandbox/stream_url")
    finally:
        app.dependency_overrides.clear()
        session_generator.close()

    assert response.status_code == 502
    assert response.json() == {"detail": "Could not connect to sandbox."}
    assert "provider-secret-detail" not in response.text


def test_thread_routes_require_authentication(monkeypatch):
    monkeypatch.setattr(
        "app.api.dependencies.authenticate_request",
        lambda _request, _options: SimpleNamespace(
            is_authenticated=False, payload=None
        ),
    )
    client = TestClient(app)

    responses = [
        client.get("/v1/threads/thread-1"),
        client.delete("/v1/threads/thread-1"),
        client.post("/v1/threads/thread-1/chat", json={"message": "Hello"}),
        client.post(
            "/v1/threads/thread-1/resume", json={"decision": "approve"}
        ),
        client.get("/v1/threads/thread-1/state"),
        client.get("/v1/threads/thread-1/sandbox/stream_url"),
    ]

    assert [response.status_code for response in responses] == [401] * 6
