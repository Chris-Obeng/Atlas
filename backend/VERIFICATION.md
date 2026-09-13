# Backend Verification

## Automated Checks

From repository root:

```powershell
uv sync --directory backend --group dev
uv run --directory backend pytest -q
uv run --directory backend python -m compileall -q app tests
uv run --directory backend python -c "from app.main import app; print(app.title)"
```

Expected import-check output:

```text
Atlas AI Agent
```

Automated suite verifies:

- `/`, `/health`, and `/openapi.json` respond without starting external services.
- Existing thread, chat, resume, state, and sandbox-stream routes appear in OpenAPI.
- Chat and resume SSE handlers are async generator functions.
- Chat emits single-encoded `text_delta` data and no unawaited-coroutine warning.
- Deep Agents uses initialized backends and compile-time tool registration.
- Async PostgreSQL saver/store setup is awaited during lifespan.
- Sync SQLModel work uses bounded sessions or sync path operations.
- E2B creation and reconnect do not block async request execution.
- Reconnected E2B Desktop state restores display and VNC stream support.
- VNC streams require authentication and receive auth key in generated URL.
- Sandbox pause and kill lifecycle calls use configured E2B credentials.

## Environment

Copy `backend/.env.example` to `backend/.env`, then set:

```env
DATABASE_URL=postgresql://postgres:postgres@localhost:5432/atlas
GOOGLE_API_KEY=your_google_key
MODEL_NAME=your_gemini_model
TAVILY_API_KEY=your_tavily_key
E2B_API_KEY=your_e2b_key
CORS_ORIGINS=http://localhost:3000
```

`DATABASE_URL` may also use `postgresql+psycopg://`; settings normalize it for SQLAlchemy and LangGraph consumers.

## Live Integration Checks

These checks require real services and are not part of isolated test suite.

1. Start PostgreSQL and create configured database.
2. Start backend:

```powershell
uv run --directory backend fastapi dev app/main.py
```

3. Verify base endpoints:

```powershell
curl.exe http://127.0.0.1:8000/
curl.exe http://127.0.0.1:8000/health
curl.exe http://127.0.0.1:8000/openapi.json
```

4. Create thread, send chat message with `curl.exe -N`, and confirm `text_delta` followed by `done` without `coroutine 'chat' was never awaited`.
5. Request computer-use action. Confirm sandbox ID persists, authenticated stream URL opens, and sandbox pauses after stream finishes.
6. Send another computer-use request on same thread. Confirm reconnect preserves desktop state.
7. Delete thread. Confirm DB row is deleted and E2B sandbox is killed.
8. Confirm LangGraph checkpoint and store data persists across app restart.

## Expected Limits

- Tools run autonomously. No HITL tool approval is configured.
- `/resume` and `/state` remain for API compatibility but normal tool calls do not interrupt.
- Never log or share E2B stream URLs; authenticated URL contains access credentials.
- Live PostgreSQL, Gemini, Tavily, and E2B success must not be claimed until these checks run with valid credentials.
