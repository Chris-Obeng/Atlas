# Backend Audit Fixes

## Scope

Focused fixes for Atlas self-hosted FastAPI backend. Existing HTTP paths, SSE event names, and SQLModel `Thread` fields remain unchanged. No LangSmith deployment, LangGraph deployment SDK, managed-agent feature, or HITL middleware was added.

## Confirmed Fixes

- FastAPI chat and resume routes are true async generators. This removes `RuntimeWarning: coroutine 'chat' was never awaited` under native SSE handling.
- SSE payloads remain structured until FastAPI serializes them, preventing double JSON encoding.
- Deep Agents 0.7 receives initialized `CompositeBackend`, `StateBackend`, and `StoreBackend` instances.
- `computer_use` is registered at agent creation and receives thread ID through `AgentContext`.
- LangGraph uses `AsyncPostgresSaver` and `AsyncPostgresStore` for app-lifespan persistence.
- SQLAlchemy receives `postgresql+psycopg://`; LangGraph/psycopg receives `postgresql://`.
- Sync SQLModel CRUD runs in regular FastAPI path operations. Streaming execution no longer retains a request-scoped DB session.
- Computer-use sandbox IDs are loaded and saved with short-lived SQLModel sessions.
- Blocking E2B connect, create, stream, action, and pause calls run outside the event loop where used by async code.
- E2B reconnect restores Desktop 2.5.0 stream state, including display `:0` and VNC helper initialization.
- VNC streams require authentication. Stream URL and auth key are not logged.
- Sandbox reconnect replaces nonexistent `resume()` use; reconnect resumes paused E2B sandboxes.
- Sandbox cleanup runs after agent streaming, and thread deletion still removes DB data when E2B cleanup fails.
- CORS accepts comma-separated origins through typed Pydantic settings.
- OpenAPI generation succeeds for all current routes.

## HITL Policy

Agent tools execute autonomously. No `interrupt_on` or HITL middleware is configured. Existing `/resume` and `/state` routes remain for API compatibility, but normal runs do not create tool-approval interrupts.

## Automated Validation

Run from repository root:

```powershell
uv run --directory backend pytest -q
uv run --directory backend python -m compileall -q app tests
uv run --directory backend python -c "from app.main import app; print(app.title)"
```

Tests cover configuration, Deep Agents construction, async lifespan resources, E2B lifecycle, SQLModel session boundaries, thread cleanup, authenticated stream URLs, SSE wire format, async-generator route shape, and OpenAPI route generation.

## Not Live-Verified

Automated tests use isolated fakes and test credentials. They do not prove live connectivity to PostgreSQL, the chat gateway (seekai.cc), Deepgram, Tavily, or E2B. Run live checks with valid credentials and services before deployment. No production-readiness claim is made from mocked tests alone.
