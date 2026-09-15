from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel, create_engine, select
from sqlmodel.pool import StaticPool

from app.core.config import settings
from app.core.database import get_session
from app.main import app
from app.schemas.user import User


SECRET = "test-internal-secret"
HEADERS = {"X-Atlas-Internal-Secret": SECRET}


def _created_event(user_id: str = "user_1") -> dict:
    return {
        "type": "user.created",
        "data": {
            "id": user_id,
            "email_addresses": [
                {"id": "email_1", "email_address": "one@example.com"},
                {"id": "email_2", "email_address": "two@example.com"},
            ],
            "primary_email_address_id": "email_2",
            "first_name": "Ada",
            "last_name": "Lovelace",
            "image_url": "https://img.example.com/ada.png",
        },
    }


def _test_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


def _client_with(session: Session) -> TestClient:
    app.dependency_overrides[get_session] = lambda: session
    return TestClient(app)


def test_sync_rejects_missing_or_wrong_secret(monkeypatch):
    monkeypatch.setattr(settings, "internal_api_secret", SECRET)
    session_generator = _test_session()
    session = next(session_generator)
    client = _client_with(session)

    try:
        missing = client.post("/v1/users/sync", json=_created_event())
        wrong = client.post(
            "/v1/users/sync",
            json=_created_event(),
            headers={"X-Atlas-Internal-Secret": "nope"},
        )
    finally:
        app.dependency_overrides.clear()
        session_generator.close()

    assert missing.status_code == 403
    assert wrong.status_code == 403


def test_sync_rejects_when_secret_not_configured(monkeypatch):
    monkeypatch.setattr(settings, "internal_api_secret", "")
    session_generator = _test_session()
    session = next(session_generator)
    client = _client_with(session)

    try:
        response = client.post(
            "/v1/users/sync", json=_created_event(), headers=HEADERS
        )
    finally:
        app.dependency_overrides.clear()
        session_generator.close()

    assert response.status_code == 403


def test_sync_creates_user_with_primary_email(monkeypatch):
    monkeypatch.setattr(settings, "internal_api_secret", SECRET)
    session_generator = _test_session()
    session = next(session_generator)
    client = _client_with(session)

    try:
        response = client.post(
            "/v1/users/sync", json=_created_event(), headers=HEADERS
        )
        stored = session.get(User, "user_1")
    finally:
        app.dependency_overrides.clear()
        session_generator.close()

    assert response.status_code == 200
    assert response.json() == {"id": "user_1", "action": "created"}
    assert stored is not None
    assert stored.email == "two@example.com"
    assert stored.first_name == "Ada"
    assert stored.last_name == "Lovelace"

def test_sync_retried_event_is_idempotent(monkeypatch):
    monkeypatch.setattr(settings, "internal_api_secret", SECRET)
    session_generator = _test_session()
    session = next(session_generator)
    client = _client_with(session)

    try:
        first = client.post(
            "/v1/users/sync", json=_created_event(), headers=HEADERS
        )
        retry = client.post(
            "/v1/users/sync", json=_created_event(), headers=HEADERS
        )
        users = session.exec(select(User)).all()
    finally:
        app.dependency_overrides.clear()
        session_generator.close()

    assert first.json()["action"] == "created"
    assert retry.json()["action"] == "updated"
    assert len(users) == 1
    assert users[0].id == "user_1"


def test_sync_updates_existing_user(monkeypatch):
    monkeypatch.setattr(settings, "internal_api_secret", SECRET)
    session_generator = _test_session()
    session = next(session_generator)
    session.add(User(id="user_1", email="old@example.com", first_name="Old"))
    session.commit()
    client = _client_with(session)

    try:
        response = client.post(
            "/v1/users/sync", json=_created_event(), headers=HEADERS
        )
        stored = session.get(User, "user_1")
    finally:
        app.dependency_overrides.clear()
        session_generator.close()

    assert response.json()["action"] == "updated"
    assert stored is not None
    assert stored.email == "two@example.com"
    assert stored.first_name == "Ada"


def test_sync_deletes_user(monkeypatch):
    monkeypatch.setattr(settings, "internal_api_secret", SECRET)
    session_generator = _test_session()
    session = next(session_generator)
    session.add(User(id="user_1", email="one@example.com"))
    session.commit()
    client = _client_with(session)

    try:
        response = client.post(
            "/v1/users/sync",
            json={"type": "user.deleted", "data": {"id": "user_1"}},
            headers=HEADERS,
        )
        stored = session.get(User, "user_1")
    finally:
        app.dependency_overrides.clear()
        session_generator.close()

    assert response.status_code == 200
    assert response.json()["action"] == "deleted"
    assert stored is None


def test_sync_ignores_unsupported_event(monkeypatch):
    monkeypatch.setattr(settings, "internal_api_secret", SECRET)
    session_generator = _test_session()
    session = next(session_generator)
    client = _client_with(session)

    try:
        response = client.post(
            "/v1/users/sync",
            json={"type": "session.created", "data": {"id": "sess_1"}},
            headers=HEADERS,
        )
    finally:
        app.dependency_overrides.clear()
        session_generator.close()

    assert response.status_code == 200
    assert response.json()["action"] == "ignored"
