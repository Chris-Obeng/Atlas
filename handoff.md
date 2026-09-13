# Atlas Implementation Handoff

## Continuation Prompt

Read this file completely before changing anything. Continue and finish the remaining Atlas backend, frontend, Clerk authentication, webhook, assistant-ui, shadcn, and in-app E2B desktop work. Follow the requirements, security rules, TDD sequence, and validation checklist below. Inspect current files and test failures rather than assuming this handoff is perfectly current. Do not ask design questions; use the simplest safe implementation supported by current official docs and installed APIs. Do not overengineer. Do not make any mistake. Do not commit.

## Repository and Safety Context

- Repository root: `C:\Users\hp\Desktop\Atlas`
- Backend: `C:\Users\hp\Desktop\Atlas\backend`
- Frontend: `C:\Users\hp\Desktop\Atlas\frontend`
- Full prior transcript, if exact historical detail is needed: `C:\Users\hp\.claude\projects\C--Users-hp-Desktop-Atlas\fab7667d-3504-473b-8b90-b26f689a0e11.jsonl`
- Repository currently has no commits and project files are untracked. Never use destructive Git commands, clean untracked files, reset, or discard files.
- Do not commit unless user explicitly asks.
- Before overwriting or deleting anything, read it and verify it matches this handoff.
- Use dedicated file/search tools where available.
- Use current official docs and project skills when library behavior is uncertain. Context7 is available and required for current library/API documentation.

## Non-Negotiable User Requirements

1. Keep backend simple, self-hosted, and independent of LangSmith or LangGraph hosted deployment.
2. Preserve existing HTTP paths, request/response schemas, SSE event names, and SQLModel `Thread` fields unless current behavior is unsafe or broken.
3. Use SQLModel for application persistence and schema handling; do not leave raw SQL migration implementation as final solution.
4. Never silently assign legacy thread rows to an arbitrary Clerk user. Require an explicit safe owner or deletion policy.
5. Do not add human-in-the-loop behavior to agent tools.
6. Implement frontend fully with assistant-ui and shadcn.
7. Do not build chat UI from scratch. Assemble and adapt existing assistant-ui registry components and existing shadcn components.
8. Implement Clerk fully: provider, Next.js 16 proxy protection, public sign-in/sign-up pages, bearer tokens, backend verification, per-user ownership, `UserButton`, and verified webhook.
9. Leave environment placeholders until real Clerk values are supplied.
10. When agent starts an E2B desktop, authenticated user must discover and view it inside app, not only in a new browser tab.
11. Keep implementation minimal. Do not add speculative abstractions, services, queues, or tables.
12. Run focused regression tests first, then full validation. Report failures faithfully.
13. Do not claim live Clerk or E2B success without real credentials.
14. Do not make any mistake.

## Security Rules

- Backend must verify Clerk session bearer tokens and derive owner only from verified JWT `sub`.
- Never accept or trust user ID from request path, body, query, or browser state.
- Unauthenticated requests return `401` with `WWW-Authenticate: Bearer`.
- Requests for another user's thread return `404`, not `403`, to avoid existence disclosure.
- Every route that reads, mutates, streams, resumes, inspects, deletes, or exposes a sandbox for a thread must enforce ownership first.
- `CLERK_SECRET_KEY`, `CLERK_JWT_KEY`, and `CLERK_WEBHOOK_SIGNING_SECRET` are server-only.
- Only `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY` may be browser-visible.
- Verify every Clerk webhook request with `verifyWebhook(req)` from `@clerk/nextjs/webhooks`.
- Keep webhook route public in `frontend/proxy.ts`; keep all other app routes protected except sign-in/sign-up.
- Webhooks are eventually consistent and must not be authorization source. Verified session token `sub` remains authoritative.
- If webhook events mutate persistent state, use `svix-id` idempotently. Do not add persistent user sync unless clearly needed by current product behavior.
- Never log bearer tokens, Clerk secrets, webhook secrets, E2B stream URLs, VNC auth keys, or other credentials.
- E2B viewer must use authenticated noVNC URL returned only after backend auth and ownership checks.
- Do not expose internal `Thread.user_id` in public response schemas.

## Completed Backend Work

Backend audit previously fixed and tested these areas:

- `backend/app/api/v1/chat.py`
  - `chat()` and `resume()` are true async generators, fixing `<sys>:0: RuntimeWarning: coroutine 'chat' was never awaited`.
  - Structured SSE streams through FastAPI `EventSourceResponse` and `ServerSentEvent`.
  - Agent context uses `AgentContext(thread_id=thread_id)`.
  - Sandbox pause runs in `finally`.
  - No HITL configuration.
- `backend/app/main.py`
  - Lifespan owns `AsyncPostgresSaver` and `AsyncPostgresStore` context managers.
  - Persistence setup runs before agent construction.
  - Agent resets on shutdown.
- `backend/app/deepagent/e2b.py`
  - Reconnect restores display/VNC helper state.
  - VNC stream starts with authentication and returns authenticated URL.
- `backend/app/deepagent/agenttools/computer_use.py`
  - Blocking E2B calls use `asyncio.to_thread`.
  - Sandbox ID persists on thread.
- Deep Agents backend uses initialized `CompositeBackend`, `StateBackend`, and `StoreBackend` correctly.
- Sync SQLModel operations are no longer incorrectly awaited.
- SSE payloads avoid double encoding.

Do not regress these fixes. Re-read current implementations before editing.

## Current Backend Authentication State

### Configuration

`backend/app/core/config.py` has placeholders/settings equivalent to:

```python
clerk_secret_key: str = ""
clerk_jwt_key: str = ""
clerk_authorized_parties: CommaSeparatedStrings = ["http://localhost:3000"]
```

`backend/.env.example` includes:

```env
CLERK_SECRET_KEY=
CLERK_JWT_KEY=
CLERK_AUTHORIZED_PARTIES=http://localhost:3000
```

### Thread model

`backend/app/schemas/thread.py` currently contains internal ownership:

```python
class Thread(SQLModel, table=True):
    thread_id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    title: str = Field(default="New conversation", max_length=255)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    sandbox_id: str | None = Field(default=None)
    user_id: str = Field(index=True)
```

`ThreadPublic` intentionally omits `user_id`.

### Clerk request authentication

`backend/app/api/dependencies.py` verifies session tokens with Clerk `authenticate_request()` and `AuthenticateRequestOptions`, accepts only `session_token`, applies `authorized_parties`, and returns verified payload `sub` as `CurrentUserIdDep`.

Known defect: `get_existing_thread()` currently opens `Session(engine)` directly. It bypasses `get_session` dependency overrides and likely contributed to failed/hung auth tests. Minimal target shape:

```python
def get_existing_thread(
    thread_id: str,
    session: SessionDep,
    user_id: CurrentUserIdDep,
) -> Thread:
    statement = select(Thread).where(
        Thread.thread_id == thread_id,
        Thread.user_id == user_id,
    )
    thread = session.exec(statement).first()
    if thread is None:
        raise HTTPException(status_code=404, detail="Thread not found")
    return thread
```

Match existing detail text and style after reading file. Do not blindly paste this example.

### Thread routes

`backend/app/api/v1/threads.py` currently:

- Stores verified Clerk owner on create.
- Filters list rows and count by `user_id`.
- Returns `404` for foreign get/delete.
- Does not expose `user_id` in public response.

`backend/app/api/v1/computer_use.py` uses `ExistingThreadDep` before returning stream URL.

## Current Backend Schema Problem

`backend/app/core/database.py` currently calls `SQLModel.metadata.create_all(engine)`, inspects `thread` columns, and raises a migration error referencing a raw SQL file when `user_id` is missing.

`backend/migrations/2026_09_12_add_thread_user_id.sql` was created with `ALTER TABLE` statements. User explicitly rejected this direction: **“use SQLModel not raw sql.”**

Required correction:

- Read both files before changing them.
- Remove raw SQL migration file from final solution after replacing its role. It is untracked, so deletion must be deliberate and only after its safety behavior is represented elsewhere.
- Keep `SQLModel.metadata.create_all()` for fresh databases.
- Build a small Python/SQLModel-compatible schema check or migration command appropriate to current stack. Avoid embedding raw SQL strings.
- `create_all()` does not alter an existing table. Startup must fail clearly if legacy `thread` table lacks `user_id` rather than start insecurely.
- Do not assign legacy rows automatically.
- If SQLModel/SQLAlchemy cannot safely add required non-null ownership without a policy, provide a focused Python migration utility that requires explicit mapping/deletion input and performs ORM-level row updates after schema management, or retain a startup guard and document an explicit operator path. Verify approach against current SQLModel docs before implementation.
- Update error text and tests so they no longer direct users to a `.sql` file.
- Preserve safe failure when legacy ownership cannot be resolved.

## Backend Test State and Required TDD Work

`backend/tests/test_auth.py` covers:

- Unauthenticated thread list returns `401`.
- List contains only authenticated user's threads.
- Foreign thread read returns `404`.
- New thread stores authenticated owner.
- Public response omits `user_id`.
- All foreign thread routes return `404`: get, delete, chat, resume, state, sandbox stream URL.
- All same routes return `401` when unauthenticated.

The latest focused auth run timed out, then background task `bhl5u4w2v` exited with code 1. Output was not inspected before interruption. Do not assume root cause. Inspect available task output if still accessible; otherwise reproduce with focused tests and short timeout.

Likely defects requiring proof:

1. `get_existing_thread` bypasses injected test session.
2. Chat/resume/state signatures may resolve `AgentDep` before `ExistingThreadDep`, producing `503` before expected `401`/`404`.

Fix only after observing failing assertions. Ensure auth and ownership checks execute before agent readiness dependencies. FastAPI dependency order must be validated with real tests, not assumed.

`backend/tests/test_lifespan.py` has a regression that creates a legacy SQLite `thread` table without `user_id` and expects startup failure. It currently expects:

```text
Database migration required: thread.user_id column is missing.
```

Update only migration-path wording needed for SQLModel-only direction. Keep safe failure assertion.

Earlier full suite passed before newest boundary tests:

```text
29 passed, 13 warnings
```

Required TDD sequence:

1. Run one failing auth boundary test and confirm exact failure.
2. Make minimal session-injection/dependency-order fix.
3. Rerun focused test.
4. Run all `backend/tests/test_auth.py`.
5. Add/update SQLModel schema test first, watch it fail for correct reason, implement minimal safe solution, then rerun.
6. Run full backend suite.

Do not weaken tests to fit incorrect behavior. Avoid broad mocks when dependency overrides provide real behavior.

## Current Frontend State

Stack:

- Next.js 16.3.4 App Router
- React 19.2.8
- TypeScript strict mode
- Tailwind CSS 4
- assistant-ui 0.15.19
- `@assistant-ui/react-markdown` 0.14.15
- shadcn components and Base UI
- Clerk target `@clerk/nextjs@7.9.2`

### API and streaming

`frontend/lib/api.ts` is typed and already:

- Calls `useAuth().getToken()` through injected token getter.
- Sends `Authorization: Bearer <token>`.
- Implements thread list/create/delete, chat, and sandbox stream retrieval.

`frontend/lib/sse.ts` parses fragmented SSE, CRLF/LF boundaries, multiple events, JSON fallback, aborts, and reader lock cleanup.

`frontend/lib/assistant-runtime.ts` exposes `createAtlasAdapter(threadId, getToken): ChatModelAdapter`, finds latest user message, sends it to FastAPI, accumulates `text_delta`, and yields accumulated text as assistant-ui local runtime requires.

Preserve API paths and SSE event names.

### Existing assistant-ui and shadcn components

Existing generated components include:

- `frontend/components/thread.aui.tsx`
- `frontend/components/thread-list.aui.tsx`
- `frontend/components/attachment.aui.tsx`
- `frontend/components/follow-up-suggestions.aui.tsx`
- `frontend/components/reasoning.aui.tsx`
- `frontend/components/tool-fallback.aui.tsx`
- `frontend/components/tool-group.aui.tsx`
- `frontend/components/markdown-text.tsx`
- `frontend/components/tooltip-icon-button.tsx`
- `frontend/components/ui/button.tsx`
- `frontend/components/ui/dialog.tsx`
- other shadcn components

Some generated imports were repaired from nonexistent `@/components/assistant-ui/elements/...` paths to current root component paths. Re-run TypeScript and inspect every remaining import.

`frontend/components/tooltip-icon-button.tsx` was corrected to Base UI's supported:

```tsx
<TooltipProvider delay={0}>
```

Do not revert to unsupported `delayDuration`.

### Custom UI that must be removed or reduced

`frontend/components/chat-thread.tsx` is a hand-built assistant-ui primitive interface. User explicitly requires registry components assembled instead of custom chat UI. Replace its use with existing `thread.aui.tsx`; delete custom duplicate only after proving no imports require it.

`frontend/components/atlas-app.tsx` currently provides responsive shell, thread list, local runtime, `UserButton`, create/delete/select, and desktop button. It currently imports custom `ChatThread` and opens desktop with:

```typescript
window.open(stream.stream_url, "_blank", "noopener,noreferrer");
```

Required changes:

- Keep shell simple.
- Use generated assistant-ui `Thread` and thread-list components where their runtime contracts fit; adapt shell and data integration rather than rebuilding message/composer UI.
- Use shadcn Button/Dialog/Sheet/Tooltip and existing registry components for auxiliary UI.
- Replace new-tab desktop behavior with in-app shadcn Dialog or Sheet containing authenticated stream iframe.
- Preserve loading, no-sandbox, refresh/retry, and expired-stream error states.
- Do not place authenticated stream URL in logs, analytics, persistent storage, or error text.

## In-App E2B Desktop Requirements

Backend already exposes:

```text
GET /v1/threads/{thread_id}/sandbox/stream_url
```

Response includes sandbox ID and authenticated noVNC URL only after auth and ownership checks.

Current thread list is only initial snapshot. Agent may create sandbox during chat run, so frontend must discover it without full manual page reload. Use minimal robust mechanism:

- Observe assistant run/tool activity if existing assistant-ui runtime exposes stable events, or poll authenticated thread/sandbox endpoint only while a run is active and for a short bounded period after tool use.
- `404`/no sandbox before creation is normal; do not surface as fatal.
- Stop polling after sandbox becomes available, run finishes plus grace period, thread changes, component unmounts, or abort.
- Avoid permanent background polling.
- Once available, show clear “View desktop” affordance and optionally auto-open viewer only if doing so does not surprise user. Default to visible affordance.
- Fetch fresh stream URL when viewer opens because auth URL may expire.
- Render URL in iframe inside shadcn Dialog/Sheet sized for 1280x800 aspect ratio and responsive viewport.
- Include reload and open-in-new-tab fallback if needed, but in-app view is primary.
- Keep iframe permissions minimal; validate whether noVNC needs clipboard/fullscreen before granting.
- Never log or persist URL.

If backend SSE already emits tool start/end for `computer_use`, use those events to trigger bounded discovery. Preserve all current event names. Do not add a large realtime subsystem.

## Clerk Frontend State and Remaining Work

`frontend/app/layout.tsx` wraps content in `ClerkProvider`.

`frontend/app/page.tsx` currently protects server page with:

```tsx
const { ... } = await auth();
```

Read exact file and use current Clerk 7/Next.js 16 supported pattern. Existing summary reports `await auth.protect()`; verify installed package declarations/docs after dependency installation.

`frontend/proxy.ts` currently protects everything except:

```typescript
"/sign-in(.*)", "/sign-up(.*)"
```

Add chosen webhook path, recommended `/api/webhooks/clerk(.*)`, to public matcher. Keep API/trpc matcher and static exclusions appropriate for Next.js 16.

Public catch-all pages exist:

- `frontend/app/sign-in/[[...sign-in]]/page.tsx`
- `frontend/app/sign-up/[[...sign-up]]/page.tsx`

`frontend/components/atlas-app.tsx` includes `UserButton`.

### Dependency blocker

`frontend/package.json` does not yet include Clerk. Required exact dependency:

```json
"@clerk/nextjs": "7.9.2"
```

Multiple `pnpm add @clerk/nextjs@7.9.2 --save-exact` calls were denied because external npm source installation lacked approval. Do not bypass that denial, use alternate installers, edit lockfile manually, or repeatedly retry without explicit user approval. If permission is now available, install exact package normally and retain lockfile consistency. If still denied, leave code ready and report validation blocked.

Latest TypeScript failures were only unresolved Clerk imports and resulting implicit callback types:

```text
Cannot find module '@clerk/nextjs'
Cannot find module '@clerk/nextjs/server'
```

After install, rerun TypeScript before changing callback annotations; module resolution may fix inferred types.

### Environment placeholders

Ensure `frontend/.env.example` contains only placeholders:

```env
NEXT_PUBLIC_API_URL=http://localhost:8000
NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY=
CLERK_SECRET_KEY=
CLERK_WEBHOOK_SIGNING_SECRET=
```

Use existing API variable name if different. Do not duplicate. `.gitignore` already includes `!.env.example`; preserve that.

## Clerk Webhook

Implement minimal verified Next.js route, recommended:

```text
frontend/app/api/webhooks/clerk/route.ts
```

Requirements:

- Import `verifyWebhook` from `@clerk/nextjs/webhooks`.
- Pass incoming `NextRequest` directly.
- Catch verification errors and return `400` without leaking request/signature details.
- Return `200` for valid supported and ignored events.
- Make route public in `proxy.ts`.
- `CLERK_WEBHOOK_SIGNING_SECRET` is read server-side automatically by Clerk helper.
- At minimum explicitly switch on `user.created`, `user.updated`, and `user.deleted` so supported lifecycle is visible and safely acknowledged.
- Do not create a user table unless current product needs persisted user profile data. Thread ownership already uses verified token `sub`; webhook delivery must not gate sign-in, thread creation, or authorization.
- If no durable side effect exists, verified no-op lifecycle handling is acceptable and simplest. Explain this in code comment/docs without noisy logs.
- If adding side effects later, use `svix-id` idempotency and SQLModel persistence.
- Add focused handler tests: invalid signature returns `400`; valid ignored/supported event returns `200` using safe Clerk helper mocking where cryptographic fixture setup would test SDK rather than application behavior.

Use Clerk project skills in `.agents/skills` and current Context7/official docs before final implementation. Do not use stale API examples.

## Required Implementation Order

Follow TDD. Keep each change narrow.

1. **Establish baseline without destructive setup**
   - Inspect `git status`; remember all files may be untracked.
   - Read project instruction files and relevant skills.
   - Inspect failed auth task output if accessible.
   - Run one focused backend auth-boundary test.
2. **Fix backend dependency boundary**
   - Make `get_existing_thread` consume `SessionDep`.
   - Ensure authentication and ownership execute before `AgentDep` readiness checks on chat/resume/state.
   - Rerun focused and complete auth tests.
3. **Replace raw SQL migration direction**
   - Consult current SQLModel docs.
   - Write/update failing tests for fresh schema and legacy schema without owner column.
   - Implement smallest SQLModel-compatible safe startup/migration policy.
   - Remove `.sql` migration only once references and safety behavior are replaced.
4. **Validate backend before frontend expansion**
   - Run full tests, compile/import/OpenAPI checks.
5. **Install Clerk dependency only with approval**
   - Add exact `@clerk/nextjs@7.9.2` through pnpm.
   - Do not bypass package-manager permission.
6. **Finish Clerk baseline**
   - Validate `ClerkProvider`, page protection, `proxy.ts`, catch-all pages, `UserButton`, `getToken()` null handling, and bearer propagation.
7. **Implement verified webhook**
   - Test first.
   - Add route, public matcher, environment placeholder.
   - Keep token `sub` authoritative; avoid unnecessary user table.
8. **Replace custom chat UI**
   - Compile and repair existing registry-generated assistant-ui imports/contracts.
   - Assemble generated `Thread` and thread-list with shadcn shell.
   - Remove duplicate custom `ChatThread` only when unused.
9. **Add in-app E2B viewer**
   - Write focused component/hook tests where current frontend test setup supports them.
   - Add bounded discovery during active run.
   - Fetch fresh authenticated stream URL on open.
   - Embed iframe in shadcn Dialog/Sheet.
10. **Final validation**
    - Backend full suite and smoke checks.
    - Frontend lint, TypeScript, and production build.
    - Review secret exposure and route boundaries.
    - Report any credential-dependent checks as unverified.

## Suggested Validation Commands

Use repository's existing package manager and virtual environment. Inspect scripts/config first; adapt paths to shell.

### Backend

From `backend`:

```powershell
python -m pytest tests/test_auth.py -q
python -m pytest tests/test_lifespan.py -q
python -m pytest -q
python -m compileall app
python -c "from app.main import app; print(app.title)"
python -c "from app.main import app; schema=app.openapi(); print(len(schema['paths']))"
```

Also verify focused behaviors using TestClient tests:

- Unauthenticated list/get/delete/chat/resume/state/stream return `401`.
- Foreign-owned equivalents return `404`.
- Own thread works and never exposes `user_id`.
- Chat and resume endpoints produce SSE and no unawaited-coroutine warning.
- Lifespan fails clearly against unsafe legacy schema.
- Fresh DB contains indexed non-null owner field.

Do not run live PostgreSQL/E2B checks unless environment and credentials exist.

### Frontend

From `frontend`, inspect `package.json` scripts, then run equivalents:

```powershell
pnpm exec tsc --noEmit
pnpm lint
pnpm build
```

If tests exist:

```powershell
pnpm test
```

Validate manually or with component tests:

- Signed-out protected page redirects to sign-in.
- Sign-in/sign-up and webhook route are public.
- Webhook rejects invalid signatures.
- API requests have bearer token; missing token fails cleanly.
- User can create/select/delete only own threads.
- assistant-ui generated thread renders composer/messages/tools/markdown.
- Sending message handles fragmented SSE and accumulated text.
- Sandbox created during run becomes discoverable.
- Desktop opens in app and refreshes expired URL safely.
- No secret or authenticated stream URL appears in logs/client persistence.

## Known API and Contract Constraints

Preserve these unless a failing regression proves they are broken:

- Existing `/v1/threads/` collection routes.
- Existing `/v1/threads/{thread_id}` routes.
- Existing chat, resume, state, and sandbox stream URL route paths.
- Existing request and public response schemas.
- Existing SSE event names and structured payloads.
- `Thread.thread_id`, `title`, `created_at`, `sandbox_id`, and internal `user_id`.
- Agent context `thread_id` usage.
- No HITL tool interruption.
- Postgres saver/store lifespan ownership.
- Authenticated E2B noVNC stream generation.

## Final Review Checklist

Before saying work is complete:

- [ ] No raw SQL migration file or error-message reference remains as final implementation.
- [ ] SQLModel owns application data access and schema model.
- [ ] Legacy ownership ambiguity fails safely and has documented explicit operator path.
- [ ] `get_existing_thread` uses injected session.
- [ ] Auth/ownership checks precede agent readiness for protected thread routes.
- [ ] All auth boundary tests pass.
- [ ] `@clerk/nextjs` exact version installed only with approval.
- [ ] Clerk provider, proxy, pages, bearer tokens, and `UserButton` compile.
- [ ] Webhook route verifies signatures and remains public.
- [ ] Webhook is not authorization source.
- [ ] Only public publishable Clerk key is browser-visible.
- [ ] Existing assistant-ui registry components, not custom duplicate UI, render chat.
- [ ] shadcn components form app shell and desktop viewer.
- [ ] E2B desktop created during run becomes visible in app.
- [ ] Desktop URL is fetched after ownership check and never logged/persisted.
- [ ] Backend tests, compile, import, and OpenAPI checks pass.
- [ ] Frontend TypeScript, lint, and build pass.
- [ ] No unsupported claim about live Clerk/E2B behavior.
- [ ] No files lost, no destructive Git operation, no commit.

## Completion Report Format

Report concise facts:

1. Files changed and behavior implemented.
2. Security boundaries verified.
3. Exact validation commands and outcomes.
4. Any remaining blocker, especially package-install permission or missing live credentials.
5. Explicitly state no commit was made.

Do not hide warnings or failed tests. Do not describe work as complete if any required compile/build/test remains failing.
