import inspect

from fastapi.testclient import TestClient

from app.api.v1 import chat as chat_module
from app.main import app


def test_public_api_smoke_without_lifespan():
    client = TestClient(app)

    root = client.get("/")
    health = client.get("/health")
    openapi = client.get("/openapi.json")

    assert root.status_code == 200
    assert root.json()["name"] == "Atlas AI Agent API"
    assert health.status_code == 200
    assert health.json() == {"status": "healthy"}
    assert openapi.status_code == 200

    paths = openapi.json()["paths"]
    assert "/v1/threads/" in paths
    assert "/v1/threads/{thread_id}" in paths
    assert "/v1/threads/{thread_id}/chat" in paths
    assert "/v1/threads/{thread_id}/resume" in paths
    assert "/v1/threads/{thread_id}/state" in paths
    assert "/v1/threads/{thread_id}/sandbox/stream_url" in paths
    assert inspect.isasyncgenfunction(chat_module.chat)
    assert inspect.isasyncgenfunction(chat_module.resume)
