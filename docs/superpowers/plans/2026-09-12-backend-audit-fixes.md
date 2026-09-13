# Backend Audit Fixes Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make Atlas backend start, stream, persist, and manage E2B sandboxes correctly while preserving existing HTTP, SSE, and SQLModel contracts.

**Architecture:** Keep self-hosted FastAPI architecture. Use current Deep Agents backend instances, LangGraph async PostgreSQL persistence, runtime context for per-request computer use, and small E2B lifecycle helpers. No LangSmith deployment or managed LangGraph platform features.

**Tech Stack:** Python 3.14, FastAPI 0.141, SQLModel 0.0.42, Deep Agents 0.7.13, LangGraph PostgreSQL persistence 3.1.2, E2B Desktop 2.5.0, pytest.

**Spec:** Approved in-chat focused-fix design: preserve contracts, write regression tests first, fix confirmed root causes only, then validate.

## Global Constraints

- Preserve current `/v1` paths, request models, response models, SSE event names, and `Thread` table fields.
- Do not add LangSmith, LangGraph deployment SDK, managed-agent deployment, or hosted-platform-only features.
- Keep synchronous SQLModel for CRUD. Do not hold request-scoped sessions across SSE iteration.
- Use public E2B APIs where available. Do not log stream URLs or auth keys.
- Do not commit unless user explicitly requests it.

---

### Task 1: Test Harness and Configuration Contracts

**Files:**
- Modify: `backend/pyproject.toml`
- Create: `backend/tests/conftest.py`
- Create: `backend/tests/test_config.py`

**Interfaces:**
- Consumes: existing environment variables and `Settings`.
- Produces: pytest environment plus `Settings.sqlalchemy_url`, `Settings.postgres_dsn`, and parsed `Settings.cors_origins`.

- [ ] **Step 1: Add pytest as a development dependency**

Add:

```toml
[dependency-groups]
dev = [
    "pytest==8.4.2",
]
```

- [ ] **Step 2: Seed required environment variables before app imports**

Create `backend/tests/conftest.py`:

```python
import os

os.environ.setdefault("DATABASE_URL", "postgresql://user:pass@localhost:5432/atlas")
os.environ.setdefault("GOOGLE_API_KEY", "test-google-key")
os.environ.setdefault("MODEL_NAME", "gemini-test")
os.environ.setdefault("TAVILY_API_KEY", "test-tavily-key")
os.environ.setdefault("E2B_API_KEY", "test-e2b-key")
```

- [ ] **Step 3: Write failing URL and CORS tests**

Create tests asserting:

```python
from app.core.config import Settings


def test_database_urls_are_driver_specific():
    settings = Settings(
        database_url="postgresql://user:pass@localhost:5432/atlas",
        google_api_key="g",
        model_name="m",
        tavily_api_key="t",
        e2b_api_key="e",
    )
    assert settings.sqlalchemy_url == "postgresql+psycopg://user:pass@localhost:5432/atlas"
    assert settings.postgres_dsn == "postgresql://user:pass@localhost:5432/atlas"


def test_cors_origins_parse_comma_separated_value():
    settings = Settings(
        database_url="postgresql://localhost/atlas",
        google_api_key="g",
        model_name="m",
        tavily_api_key="t",
        e2b_api_key="e",
        cors_origins="http://localhost:3000, https://app.example.com",
    )
    assert settings.cors_origins == [
        "http://localhost:3000",
        "https://app.example.com",
    ]
```

- [ ] **Step 4: Run tests and verify failure**

Run: `uv sync --directory backend --group dev && uv run --directory backend pytest tests/test_config.py -q`

Expected: FAIL because `sqlalchemy_url` and `postgres_dsn` do not exist, and CORS validation returns wrong type.

- [ ] **Step 5: Implement typed configuration**

Use one raw `database_url` setting, two derived URL properties, and a `list[str]` CORS field with a `field_validator(..., mode="before")` that accepts comma-separated strings.

- [ ] **Step 6: Point SQLModel at SQLAlchemy URL**

Change `backend/app/core/database.py`:

```python
engine = create_engine(settings.sqlalchemy_url)
```

- [ ] **Step 7: Run focused tests**

Run: `uv run --directory backend pytest tests/test_config.py -q`

Expected: PASS.

### Task 2: Current Deep Agents Construction

**Files:**
- Modify: `backend/app/deepagent/agent.py`
- Test: `backend/tests/test_agent.py`

**Interfaces:**
- Consumes: checkpointer and store instances.
- Produces: compiled Deep Agent with current backend constructors, registered `computer_use`, and runtime context schema.

- [ ] **Step 1: Write failing construction test**

Patch model/tools where needed, call `create_agent(checkpointer, store)`, then assert construction does not raise old backend-factory `TypeError` and compiled graph exposes `computer_use` among model tools.

- [ ] **Step 2: Run test and verify failure**

Run: `uv run --directory backend pytest tests/test_agent.py -q`

Expected: FAIL with `backend must be an initialized backend instance`.

- [ ] **Step 3: Replace removed backend factory**

Construct:

```python
backend = CompositeBackend(
    default=StateBackend(),
    routes={
        "/memories/": StoreBackend(
            namespace=lambda _runtime: ("memories",),
            store=store,
        ),
    },
)
```

Pass this initialized backend to `create_deep_agent`.

- [ ] **Step 4: Register thread-aware computer use**

Define immutable `AgentContext(thread_id: str)` and register a `@tool(args_schema=ComputerUseInput)` function whose injected `ToolRuntime[AgentContext]` creates `ComputerUseTool(thread_id=runtime.context.thread_id)` and delegates to `_arun`.

Pass `context_schema=AgentContext` and include this tool in `tools=[internet_search, fetch_url, computer_use]`.

- [ ] **Step 5: Run focused test**

Run: `uv run --directory backend pytest tests/test_agent.py -q`

Expected: PASS.

### Task 3: Async PostgreSQL Agent Persistence

**Files:**
- Modify: `backend/app/main.py`
- Test: `backend/tests/test_lifespan.py`

**Interfaces:**
- Consumes: `settings.postgres_dsn`.
- Produces: async checkpointer/store kept open for FastAPI lifespan and reset global agent on shutdown.

- [ ] **Step 1: Write failing lifespan test**

Patch async context managers and `create_agent`; assert `AsyncPostgresSaver.from_conn_string` and `AsyncPostgresStore.from_conn_string` receive raw `postgresql://` DSN, both `setup()` methods are awaited, and `agent_module.agent` becomes `None` after lifespan exits.

- [ ] **Step 2: Run test and verify failure**

Run: `uv run --directory backend pytest tests/test_lifespan.py -q`

Expected: FAIL because lifespan uses synchronous persistence with SQLAlchemy URL and leaves global agent set.

- [ ] **Step 3: Use async persistence classes**

Import `AsyncPostgresSaver` from `langgraph.checkpoint.postgres.aio` and `AsyncPostgresStore` from `langgraph.store.postgres.aio`. Use `async with`, `await setup()`, and `settings.postgres_dsn`.

- [ ] **Step 4: Reset global agent in `finally`**

Set `agent_module.agent = None` during shutdown even when request serving raises.

- [ ] **Step 5: Run focused test**

Run: `uv run --directory backend pytest tests/test_lifespan.py -q`

Expected: PASS.

### Task 4: Computer-Use Persistence and E2B Lifecycle

**Files:**
- Modify: `backend/app/deepagent/agenttools/computer_use.py`
- Create: `backend/app/deepagent/e2b.py`
- Test: `backend/tests/test_computer_use_tool.py`
- Test: `backend/tests/test_e2b.py`

**Interfaces:**
- Consumes: thread ID and global SQLModel engine.
- Produces: short-lived session reads/writes, public reconnect helper, safe pause/kill helpers, authenticated stream helper.

- [ ] **Step 1: Write failing session tests**

Patch `Session` with a synchronous fake. Assert `_load_sandbox_id()` and `_save_sandbox_id()` use synchronous `get`, `add`, and `commit` without awaiting them. Assert each operation closes its own session.

- [ ] **Step 2: Write failing E2B lifecycle tests**

Assert reconnect uses `Sandbox._cls_connect_sandbox` in one compatibility helper, does not call nonexistent `resume()`, initializes Desktop stream support after reconnect, and starts stream with `require_auth=True`. Assert URL uses `get_url(auth_key=...)`. Assert pause/kill use class lifecycle APIs with configured API key.

- [ ] **Step 3: Run tests and verify failures**

Run: `uv run --directory backend pytest tests/test_computer_use_tool.py tests/test_e2b.py -q`

Expected: FAIL on awaited synchronous methods, nonexistent `resume`, missing stream initialization, and unauthenticated stream.

- [ ] **Step 4: Remove request-session field from tool**

Keep `ComputerUseTool(thread_id=...)`. Open `Session(engine)` inside `_load_sandbox_id` and `_save_sandbox_id`. This prevents a FastAPI dependency session from spanning streamed execution.

- [ ] **Step 5: Add narrow E2B compatibility helpers**

Centralize SDK-specific code:

```python
def connect_desktop(sandbox_id: str, *, timeout: int | None = None) -> Sandbox:
    sandbox = Sandbox._cls_connect_sandbox(
        sandbox_id,
        timeout=timeout,
        api_key=settings.e2b_api_key,
    )
    sandbox._Sandbox__vnc_server = _VNCServer(sandbox)
    return sandbox
```

Document why private initialization is isolated: E2B Desktop 2.5.0 class reconnect does not initialize its stream helper. Do not call `resume()`; reconnect already resumes paused sandboxes.

Add `pause_sandbox(sandbox_id)` and `kill_sandbox(sandbox_id)` using `_cls_pause` and `_cls_kill`, with configured API key. These class variants are SDK-supported overload implementations and avoid constructing Desktop stream state for lifecycle-only operations.

- [ ] **Step 6: Return authenticated stream URLs**

Connect, stop stale VNC processes when necessary, call `stream.start(require_auth=True)`, get `auth_key`, then call `stream.get_url(auth_key=auth_key)`. Never log URL or key.

- [ ] **Step 7: Run focused tests**

Run: `uv run --directory backend pytest tests/test_computer_use_tool.py tests/test_e2b.py -q`

Expected: PASS.

### Task 5: Endpoint Blocking Boundaries and Sandbox Cleanup

**Files:**
- Modify: `backend/app/api/v1/threads.py`
- Modify: `backend/app/api/v1/computer_use.py`
- Modify: `backend/app/api/v1/chat.py`
- Test: `backend/tests/test_threads_api.py`
- Test: `backend/tests/test_computer_use_api.py`
- Test: `backend/tests/test_chat_api.py`

**Interfaces:**
- Consumes: existing HTTP bodies and thread IDs.
- Produces: unchanged HTTP responses and SSE event names without blocking E2B calls on event loop.

- [ ] **Step 1: Write failing endpoint tests**

Cover:
- Missing stream thread returns 404.
- Missing sandbox returns 404.
- Stream endpoint calls E2B helper through `asyncio.to_thread` and returns same `SandboxStreamResponse` shape.
- Thread deletion kills sandbox through helper and still deletes DB row if E2B cleanup fails.
- Chat creates no request-bound DB tool/session.
- Sandbox pause runs in `finally` after success, agent error, or interrupt.

- [ ] **Step 2: Run tests and verify failures**

Run: `uv run --directory backend pytest tests/test_threads_api.py tests/test_computer_use_api.py tests/test_chat_api.py -q`

Expected: FAIL on private E2B calls, request session capture, and missing error-path pause.

- [ ] **Step 3: Make CRUD endpoints synchronous**

Change thread CRUD path operations to `def`. FastAPI runs synchronous path operations in its threadpool, matching synchronous SQLModel usage.

- [ ] **Step 4: Use E2B helpers at async boundaries**

Call blocking stream/pause helpers through `asyncio.to_thread`. Thread deletion is synchronous and calls kill helper directly.

- [ ] **Step 5: Always pause sandbox after stream execution**

Move pause into `_stream_agent` `finally`. Preserve primary agent error; cleanup failures only log warnings.

- [ ] **Step 6: Verify thread existence consistently**

Keep existing chat 404. Add same thread existence check to resume and state endpoints without changing response schemas.

- [ ] **Step 7: Run focused tests**

Run: `uv run --directory backend pytest tests/test_threads_api.py tests/test_computer_use_api.py tests/test_chat_api.py -q`

Expected: PASS.

### Task 6: SSE and Autonomous Tool Contracts

**Files:**
- Modify: `backend/app/api/v1/chat.py`
- Test: `backend/tests/test_chat_stream.py`
- Test: `backend/tests/test_chat_endpoint.py`

**Interfaces:**
- Consumes: existing chat request and compatibility resume/state API.
- Produces: same SSE event names with one JSON encoding layer and true async-generator route callables.

- [ ] **Step 1: Write failing SSE wire-format test**

Assert `_sse("text_delta", TextDeltaData(token="hi"))` stores dict/model data, not a pre-serialized JSON string. Verify EventSource response emits object JSON once.

- [ ] **Step 2: Write failing endpoint-shape regression test**

Assert `inspect.isasyncgenfunction(chat)` and `inspect.isasyncgenfunction(resume)`. Send a TestClient chat request and verify `text_delta` output without `coroutine 'chat' was never awaited`.

- [ ] **Step 3: Run tests and verify failures**

Run: `uv run --directory backend pytest tests/test_chat_stream.py tests/test_chat_endpoint.py -q`

Expected: FAIL because chat and resume are coroutine functions returning async generators, and SSE data is pre-serialized.

- [ ] **Step 4: Fix SSE payload handling**

Use:

```python
def _sse(event: str, data: Any) -> ServerSentEvent:
    payload = data.model_dump(mode="json") if hasattr(data, "model_dump") else data
    return ServerSentEvent(data=payload, event=event)
```

- [ ] **Step 5: Make SSE routes async generators**

Iterate `_stream_agent(...)` inside `chat()` and `resume()` and directly yield each event. Do not return an async generator object from an `async def` path operation.

- [ ] **Step 6: Keep tools autonomous**

Do not pass `interrupt_on` or add HITL middleware. Keep resume/state paths for API compatibility, but normal tool execution must not create approval interrupts.

- [ ] **Step 7: Run focused tests**

Run: `uv run --directory backend pytest tests/test_chat_stream.py tests/test_chat_endpoint.py -q`

Expected: PASS with no unawaited-coroutine warning.

### Task 7: Validation and Documentation

**Files:**
- Modify: `backend/FIXES_SUMMARY.md`
- Modify: `backend/VERIFICATION.md` if present

**Interfaces:**
- Consumes: verified implementation and test results.
- Produces: accurate setup and verification instructions.

- [ ] **Step 1: Run full test suite**

Run: `uv run --directory backend pytest -q`

Expected: all tests PASS.

- [ ] **Step 2: Run syntax and import checks**

Run:

```powershell
uv run --directory backend python -m compileall -q app tests
uv run --directory backend python -c "from app.main import app; print(app.title)"
```

Expected: no compile output; title is `Atlas AI Agent`.

- [ ] **Step 3: Run API smoke test without external services**

Use `TestClient` with lifespan disabled or patched dependencies. Verify `/`, `/health`, `/openapi.json`, and all current `/v1/threads` paths exist.

- [ ] **Step 4: Update stale documentation**

Correct claims about backend factories, `sandbox.resume()`, sync DB calls inside async endpoints, authenticated VNC, async PostgreSQL persistence, and test commands. Remove “production-ready” claims not proven by live PostgreSQL/E2B credentials.

- [ ] **Step 5: Record unrun live checks explicitly**

State that real Gemini, Tavily, PostgreSQL, and E2B calls require configured credentials and were not claimed successful unless actually exercised.
