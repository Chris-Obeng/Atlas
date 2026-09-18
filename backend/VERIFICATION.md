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
# Gateway key for MODEL_BASE_URL. Never name it OPENAI_API_KEY: a real OpenAI
# key exported in the environment outranks `.env` and the gateway rejects
# every call with 401 "Invalid token".
MODEL_API_KEY=your_gateway_key
# Must be a model the gateway serves (GET {MODEL_BASE_URL}/models).
MODEL_NAME=glm-5.3-flash
MODEL_BASE_URL=https://seekai.cc/v1
TAVILY_API_KEY=your_tavily_key
E2B_API_KEY=your_e2b_key
CORS_ORIGINS=http://localhost:3000
```

`DATABASE_URL` may also use `postgresql+psycopg://`; settings normalize it for SQLAlchemy and LangGraph consumers.

## Voice (Deepgram) key check

The browser voice SDK authenticates its own WebSocket with a short-lived
Deepgram JWT that `POST /v1/voice/session` mints through
`POST https://api.deepgram.com/v1/auth/grant`. That grant requires an API key
with **Member or higher** authorization; a scope-restricted key returns
`403 {"err_code":"FORBIDDEN","err_msg":"Insufficient permissions."}` and voice
will fail with a 502 even though the key can still open the agent WebSocket.

Verify the configured key in one step (prints the HTTP status only):

```bash
curl -s -o /dev/null -w "%{http_code}\n" -X POST https://api.deepgram.com/v1/auth/grant \
  -H "Authorization: Token $DEEPGRAM_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"ttl_seconds":300}'
```

Expected: `200`. A `403` means the key needs to be replaced with one that has
the Member role (or the token grant scope).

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
- Live PostgreSQL, chat-gateway, Deepgram, Tavily, and E2B success must not be claimed until these checks run with valid credentials.
