import json
import time

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel, create_engine, select
from sqlmodel.pool import StaticPool

from app.api.dependencies import get_current_user_id
from app.api.v1 import voice as voice_module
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


@pytest.fixture()
def session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


@pytest.fixture()
def voice_secret(monkeypatch):
    monkeypatch.setattr(voice_module.settings, "internal_api_secret", "test-secret")
    return "test-secret"


@pytest.fixture(autouse=True)
def no_sandbox_pause(monkeypatch):
    async def no_pause(thread_id):
        return None

    monkeypatch.setattr(voice_module, "_pause_sandbox_if_exists", no_pause)


def test_voice_token_roundtrip(voice_secret):
    token = voice_module.mint_voice_token("user-a", "thread-1")
    assert voice_module.verify_voice_token(token) == ("user-a", "thread-1")


def test_voice_token_rejects_tampering(voice_secret):
    token = voice_module.mint_voice_token("user-a", "thread-1")
    raw, sig = token.split(".", 1)

    with pytest.raises(Exception) as exc:
        voice_module.verify_voice_token(f"{raw}.tampered")
    assert exc.value.status_code == 401

    # A token for a different thread verifies but is bound to that thread —
    # the route re-checks ownership, so it cannot open thread-1.
    other = voice_module.mint_voice_token("user-a", "thread-2")
    assert voice_module.verify_voice_token(other) == ("user-a", "thread-2")


def test_voice_token_expiry(voice_secret, monkeypatch):
    monkeypatch.setattr(voice_module.settings, "voice_token_ttl_seconds", -1)
    token = voice_module.mint_voice_token("user-a", "thread-1")
    with pytest.raises(Exception) as exc:
        voice_module.verify_voice_token(token)
    assert exc.value.status_code == 401


def test_session_requires_auth():
    response = TestClient(app).post(
        "/v1/voice/session", json={"thread_id": "thread-1"}
    )
    assert response.status_code == 401


def test_session_requires_deepgram_key(voice_secret, session, monkeypatch):
    session.add(Thread(thread_id="thread-1", user_id="user-a"))
    session.commit()
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_current_user_id] = lambda: "user-a"
    monkeypatch.setattr(voice_module.settings, "deepgram_api_key", "")
    try:
        response = TestClient(app).post(
            "/v1/voice/session", json={"thread_id": "thread-1"}
        )
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 503


def test_session_mints_tokens(voice_secret, session, monkeypatch):
    session.add(Thread(thread_id="thread-1", user_id="user-a"))
    session.commit()
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_current_user_id] = lambda: "user-a"
    monkeypatch.setattr(voice_module.settings, "deepgram_api_key", "dg-key")
    monkeypatch.setattr(
        voice_module.settings, "public_api_url", "https://api.example.com"
    )

    async def fake_grant():
        return "dg-temp-token", 300

    monkeypatch.setattr(voice_module, "_grant_deepgram_token", fake_grant)
    try:
        response = TestClient(app).post(
            "/v1/voice/session", json={"thread_id": "thread-1"}
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    body = response.json()
    assert body["deepgram_token"] == "dg-temp-token"
    assert body["think_url"] == "https://api.example.com/v1/voice/think"
    assert voice_module.verify_voice_token(body["voice_token"]) == (
        "user-a",
        "thread-1",
    )


def test_session_rejects_non_public_think_url(voice_secret, session, monkeypatch):
    """Deepgram rejects http think endpoints at Settings time — fail at mint.

    Without this the client hangs on "connecting" forever: Deepgram closes the
    socket with INVALID_SETTINGS and SettingsApplied never arrives.
    """
    session.add(Thread(thread_id="thread-1", user_id="user-a"))
    session.commit()
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_current_user_id] = lambda: "user-a"
    monkeypatch.setattr(voice_module.settings, "deepgram_api_key", "dg-key")
    monkeypatch.setattr(
        voice_module.settings, "public_api_url", "http://localhost:8000"
    )
    try:
        response = TestClient(app).post(
            "/v1/voice/session", json={"thread_id": "thread-1"}
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 503
    assert "https" in response.json()["detail"]


def test_session_reports_key_that_cannot_mint_tokens(voice_secret, session, monkeypatch):
    """A key without token-grant permission must fail with a fixable message."""
    session.add(Thread(thread_id="thread-1", user_id="user-a"))
    session.commit()
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_current_user_id] = lambda: "user-a"
    monkeypatch.setattr(voice_module.settings, "deepgram_api_key", "dg-key")
    monkeypatch.setattr(
        voice_module.settings, "public_api_url", "https://api.example.com"
    )

    class FakeResponse:
        status_code = 403
        text = '{"err_code":"FORBIDDEN","err_msg":"Insufficient permissions."}'

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def post(self, *args, **kwargs):
            return FakeResponse()

    monkeypatch.setattr(voice_module.httpx, "AsyncClient", FakeClient)
    try:
        response = TestClient(app).post(
            "/v1/voice/session", json={"thread_id": "thread-1"}
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 502
    assert "Member" in response.json()["detail"]


def test_session_rejects_foreign_thread(voice_secret, session, monkeypatch):
    session.add(Thread(thread_id="theirs", user_id="user-b"))
    session.commit()
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_current_user_id] = lambda: "user-a"
    monkeypatch.setattr(voice_module.settings, "deepgram_api_key", "dg-key")
    monkeypatch.setattr(
        voice_module.settings, "public_api_url", "https://api.example.com"
    )
    try:
        response = TestClient(app).post(
            "/v1/voice/session", json={"thread_id": "theirs"}
        )
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 404


def test_think_requires_voice_token(session):
    session.add(Thread(thread_id="thread-1", user_id="user-a"))
    session.commit()
    app.dependency_overrides[get_session] = lambda: session
    try:
        response = TestClient(app).post(
            "/v1/voice/think",
            json={"messages": [{"role": "user", "content": "hi"}]},
        )
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 401


def test_think_rejects_foreign_thread(voice_secret, session):
    session.add(Thread(thread_id="theirs", user_id="user-b"))
    session.commit()
    app.dependency_overrides[get_session] = lambda: session
    token = voice_module.mint_voice_token("user-a", "theirs")
    try:
        response = TestClient(app).post(
            "/v1/voice/think",
            headers={"Authorization": f"Bearer {token}"},
            json={"messages": [{"role": "user", "content": "hi"}]},
        )
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 404


def test_think_streams_openai_chunks(voice_secret, session, monkeypatch):
    session.add(Thread(thread_id="thread-1", user_id="user-a"))
    session.commit()
    app.dependency_overrides[get_session] = lambda: session
    monkeypatch.setattr(
        voice_module.agent_module, "voice_agent", StreamingAgent()
    )
    token = voice_module.mint_voice_token("user-a", "thread-1")
    try:
        response = TestClient(app).post(
            "/v1/voice/think",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "model": "atlas",
                "stream": True,
                "messages": [{"role": "user", "content": "hi"}],
            },
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert "chat.completion.chunk" in response.text
    assert '"delta": {"content": "hello"}' in response.text or '"content": "hello"' in response.text
    assert "data: [DONE]" in response.text

    rows = session.exec(
        select(ChatMessage).where(ChatMessage.thread_id == "thread-1")
    ).all()
    assert [(row.role, row.content) for row in rows] == [
        ("user", "hi"),
        ("assistant", "hello"),
    ]


def test_think_non_streaming_json(voice_secret, session, monkeypatch):
    session.add(Thread(thread_id="thread-1", user_id="user-a"))
    session.commit()
    app.dependency_overrides[get_session] = lambda: session
    monkeypatch.setattr(
        voice_module.agent_module, "voice_agent", StreamingAgent()
    )
    token = voice_module.mint_voice_token("user-a", "thread-1")
    try:
        response = TestClient(app).post(
            "/v1/voice/think",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "model": "atlas",
                "stream": False,
                "messages": [{"role": "user", "content": "hi"}],
            },
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    body = response.json()
    assert body["object"] == "chat.completion"
    assert body["choices"][0]["message"]["content"] == "hello"
    assert body["choices"][0]["finish_reason"] == "stop"
