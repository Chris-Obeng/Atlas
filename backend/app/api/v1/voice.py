"""Speech-to-speech voice mode via Deepgram Voice Agent.

Deepgram hosts the audio loop (Flux STT -> think -> Flux TTS) over a single
WebSocket. The browser voice SDK connects straight to agent.deepgram.com,
authenticating with a short-lived Deepgram JWT that this backend mints from
its server-only API key; the API key itself never reaches the browser.

The *think* step is ours: Deepgram POSTs an OpenAI chat-completions request
to /v1/voice/think, and this endpoint runs the Atlas deep agent and streams
OpenAI-format chunks back.

Security model:

- POST /v1/voice/session (Clerk session token) mints the short-lived Deepgram
  token and the HMAC-signed voice token, after enforcing thread ownership.
- POST /v1/voice/think is reachable by Deepgram's servers, not browsers — it
  authenticates via the voice token (longer-lived than a ~60s Clerk JWT) and
  re-checks thread ownership.
- WS /v1/voice/agent is an alternative server-side relay transport: it
  authenticates the Clerk JWT sent as the `bearer` subprotocol and enforces
  thread ownership before opening an upstream socket with the API key. The
  current browser client connects directly, so this exists for deployments
  that must keep even the temporary token off the client.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import logging
import time
import uuid
from typing import Any, AsyncIterable

import httpx
import websockets
from clerk_backend_api import AuthenticateRequestOptions, authenticate_request
from fastapi import APIRouter, HTTPException, Query, Request, WebSocket, status
from fastapi.responses import StreamingResponse
from sqlmodel import Session, select

from app.api.dependencies import CurrentUserIdDep
from app.api.v1.chat import (
    _iter_agent_events,
    _pause_sandbox_if_exists,
    _schedule_background,
)
from app.core.config import settings
from app.core.database import SessionDep, engine
from app.deepagent import agent as agent_module
from app.schemas.thread import ChatMessage, Thread
from app.schemas.voice import VoiceSessionRequest, VoiceSessionResponse

router = APIRouter(prefix="/voice", tags=["voice"])

logger = logging.getLogger(__name__)

DEEPGRAM_AGENT_URL = "wss://agent.deepgram.com/v1/agent/converse"
# Token-based auth: the backend exchanges its server-only API key for a
# short-lived JWT the browser can hold. Deepgram defaults that TTL to 30s and
# the client re-mints on every (re)connect, so a few minutes is ample headroom
# without leaving a long-lived credential in the client.
# Docs: https://developers.deepgram.com/reference/auth/tokens/grant
DEEPGRAM_GRANT_URL = "https://api.deepgram.com/v1/auth/grant"
DEEPGRAM_TOKEN_TTL_SECONDS = 300

# Spoken once when the agent goes straight to tools — keeps Deepgram's
# think stream alive and narrates the wait instead of dead air.
_TOOL_FILLER = "Give me a moment to work on that. "


def _voice_secret() -> str:
    """HMAC key for voice tokens — dedicated secret, else the internal one."""
    return settings.voice_token_secret or settings.internal_api_secret


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _b64url_decode(data: str) -> bytes:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))


def mint_voice_token(user_id: str, thread_id: str) -> str:
    payload = {
        "sub": user_id,
        "tid": thread_id,
        "exp": int(time.time()) + settings.voice_token_ttl_seconds,
    }
    raw = _b64url(json.dumps(payload, separators=(",", ":")).encode())
    sig = _b64url(
        hmac.new(_voice_secret().encode(), raw.encode(), hashlib.sha256).digest()
    )
    return f"{raw}.{sig}"


def verify_voice_token(token: str) -> tuple[str, str]:
    """Return (user_id, thread_id) or raise 401."""
    raw, sep, sig = token.partition(".")
    if not sep or not raw or not sig:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid voice token.")
    secret = _voice_secret()
    expected = _b64url(
        hmac.new(secret.encode(), raw.encode(), hashlib.sha256).digest()
    )
    if not secret or not hmac.compare_digest(sig, expected):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid voice token.")
    try:
        payload = json.loads(_b64url_decode(raw))
        if payload["exp"] < time.time():
            raise ValueError("expired")
        return payload["sub"], payload["tid"]
    except (ValueError, KeyError, TypeError):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid voice token.")


def _grant_failure_response(status_code: int, body: str) -> HTTPException:
    """Turn a failed Deepgram token grant into an actionable 502.

    A 403 means the configured API key is valid but lacks permission to mint
    browser tokens (Deepgram requires Member role, or a key carrying the token
    grant scope) — the operator has to fix the key, so say that instead of a
    generic "voice is broken" message.
    """
    if status_code in (401, 403):
        detail = (
            "Voice is misconfigured: the Deepgram API key cannot mint browser "
            "tokens. Use a key with Member role (or the token grant scope)."
        )
    else:
        detail = "Could not start the voice session."
    logger.error(
        "Deepgram token grant failed: status=%s body=%s", status_code, body[:200]
    )
    return HTTPException(status.HTTP_502_BAD_GATEWAY, detail)


async def _grant_deepgram_token() -> tuple[str, int]:
    """Exchange the server-only Deepgram API key for a short-lived token.

    The browser voice SDK authenticates its own WebSocket to Deepgram with
    this JWT, so the API key itself never leaves the backend.
    """
    async with httpx.AsyncClient(timeout=10.0) as client:
        response = await client.post(
            DEEPGRAM_GRANT_URL,
            headers={"Authorization": f"Token {settings.deepgram_api_key}"},
            json={"ttl_seconds": DEEPGRAM_TOKEN_TTL_SECONDS},
        )
    if response.status_code >= 400:
        raise _grant_failure_response(response.status_code, response.text)
    payload = response.json()
    return (
        payload["access_token"],
        int(payload.get("expires_in") or DEEPGRAM_TOKEN_TTL_SECONDS),
    )


def _validate_public_think_url() -> None:
    """Deepgram calls think_url from its servers; it must be public https.

    Deepgram validates the think endpoint when applying the agent Settings:
    a non-https URL is rejected with "Endpoints must use https or wss", and a
    hostname that does not resolve gets "Failed to resolve endpoint". Either
    way the call never reaches SettingsApplied, which looks like the client
    being stuck on "connecting" forever. Fail here instead, with the fix.
    """
    if not settings.public_api_url.startswith("https://"):
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Voice needs a public https URL for Deepgram's think callback. "
            f"PUBLIC_API_URL is '{settings.public_api_url}'. Set it to your "
            "deployed backend URL, or expose localhost through an https "
            "tunnel (cloudflared/ngrok) during development.",
        )


@router.post("/session", response_model=VoiceSessionResponse)
async def create_voice_session(
    body: VoiceSessionRequest,
    session: SessionDep,
    user_id: CurrentUserIdDep,
) -> VoiceSessionResponse:
    """Return the credentials a voice call needs for `thread_id`.

    `deepgram_token` is the short-lived Deepgram JWT the browser SDK opens its
    socket with; `voice_token` authenticates the think callback Deepgram makes
    back to us. `think_url` must be publicly reachable by Deepgram's servers
    (set PUBLIC_API_URL).
    """
    if not settings.deepgram_api_key or not _voice_secret():
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Voice is not configured."
        )
    _validate_public_think_url()

    thread = session.get(Thread, body.thread_id)
    if thread is None or thread.user_id != user_id:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, f"Thread '{body.thread_id}' not found."
        )

    deepgram_token, deepgram_expires_in = await _grant_deepgram_token()

    return VoiceSessionResponse(
        deepgram_token=deepgram_token,
        deepgram_expires_in=deepgram_expires_in,
        think_url=f"{settings.public_api_url.rstrip('/')}/v1/voice/think",
        voice_token=mint_voice_token(user_id, body.thread_id),
        expires_in=settings.voice_token_ttl_seconds,
    )


def _verify_clerk_token(token: str) -> str | None:
    """Verify a raw Clerk session JWT outside an HTTP request.

    The browser voice SDK carries it as a `bearer` Sec-WebSocket-Protocol —
    same token, same verification as the REST dependency, only wrapped in a
    fabricated httpx.Request.
    """
    request = httpx.Request(
        "GET",
        "https://atlas.local/v1/voice/agent",
        headers={"Authorization": f"Bearer {token}"},
    )
    try:
        auth_state = authenticate_request(
            request,
            AuthenticateRequestOptions(
                secret_key=settings.clerk_secret_key or None,
                jwt_key=settings.clerk_jwt_key or None,
                authorized_parties=settings.clerk_authorized_parties,
                accepts_token=["session_token"],
            ),
        )
    except Exception:
        return None
    user_id = (auth_state.payload or {}).get("sub")
    return user_id if auth_state.is_authenticated and user_id else None


@router.websocket("/agent")
async def voice_agent_ws(
    websocket: WebSocket,
    thread_id: Annotated[str, Query(min_length=1)],
) -> None:
    """Bidirectional relay: browser voice SDK <-> Deepgram Voice Agent.

    Auth arrives as `bearer,<jwt>` in Sec-WebSocket-Protocol (the only place
    a browser WebSocket can carry a credential). The upstream connection uses
    the server-only Deepgram key via `Token` auth.
    """
    subprotocols = websocket.scope.get("subprotocols") or []
    scheme = subprotocols[0] if subprotocols else None
    token = subprotocols[1] if len(subprotocols) >= 2 else ""

    if not settings.deepgram_api_key:
        await websocket.close(code=1011)
        return

    user_id = _verify_clerk_token(token)
    if not user_id:
        await websocket.close(code=4401)
        return

    with Session(engine) as session:
        thread = session.get(Thread, thread_id)
    if thread is None or thread.user_id != user_id:
        await websocket.close(code=4404)
        return

    await websocket.accept(subprotocol=scheme)

    try:
        upstream = await websockets.connect(
            DEEPGRAM_AGENT_URL,
            additional_headers={
                "Authorization": f"Token {settings.deepgram_api_key}"
            },
            open_timeout=20,
        )
    except Exception as e:
        logger.error("Deepgram agent connect failed: %s", type(e).__name__)
        await websocket.close(code=1011)
        return

    async def pump_client() -> None:
        while True:
            message = await websocket.receive()
            if message["type"] == "websocket.disconnect":
                return
            if message.get("text") is not None:
                await upstream.send(message["text"])
            elif message.get("bytes") is not None:
                await upstream.send(message["bytes"])

    async def pump_upstream() -> None:
        async for frame in upstream:
            if isinstance(frame, (bytes, bytearray)):
                await websocket.send_bytes(bytes(frame))
            else:
                await websocket.send_text(frame)

    tasks = {
        asyncio.create_task(pump_client()),
        asyncio.create_task(pump_upstream()),
    }
    try:
        done, pending = await asyncio.wait(
            tasks, return_when=asyncio.FIRST_COMPLETED
        )
        for task in pending:
            task.cancel()
        for task in done:
            task.result()  # surface relay errors to the log
    finally:
        await upstream.close()
        try:
            await websocket.close()
        except Exception:
            pass


def _bearer_token(request: Request) -> str:
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Voice token required.")
    return token


def _message_text(content: Any) -> str:
    """OpenAI content is a plain string or a list of typed parts."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(
            part.get("text", "")
            for part in content
            if isinstance(part, dict) and part.get("type") == "text"
        )
    return ""


def _last_user_text(messages: list[dict]) -> str:
    for message in reversed(messages):
        if message.get("role") == "user":
            return _message_text(message.get("content")).strip()
    return ""


def _chunk(completion_id: str, model: str, delta: dict, finish: str | None = None) -> str:
    payload = {
        "id": completion_id,
        "object": "chat.completion.chunk",
        "created": int(time.time()),
        "model": model,
        "choices": [{"index": 0, "delta": delta, "finish_reason": finish}],
    }
    return f"data: {json.dumps(payload)}\n\n"


def _persist_turn(session, thread_id: str, user_text: str, assistant_text: str) -> None:
    """Write the voice turn to thread history — deduped against retries.

    Deepgram may re-send a think request (fallback chain, network retry); a
    leading user row with identical text is the same turn, not a new one.
    """
    latest_user = session.exec(
        select(ChatMessage)
        .where(
            ChatMessage.thread_id == thread_id, ChatMessage.role == "user"
        )
        .order_by(ChatMessage.created_at.desc())
        .limit(1)
    ).first()
    if not (latest_user and latest_user.content == user_text):
        session.add(
            ChatMessage(thread_id=thread_id, role="user", content=user_text)
        )
    if assistant_text:
        session.add(
            ChatMessage(
                thread_id=thread_id, role="assistant", content=assistant_text
            )
        )
    session.commit()


async def _think_stream(
    agent: Any,
    session,
    thread_id: str,
    user_id: str,
    user_text: str,
    model: str,
) -> AsyncIterable[str]:
    completion_id = f"chatcmpl-{uuid.uuid4().hex[:24]}"
    final_content = ""

    yield _chunk(completion_id, model, {"role": "assistant"})

    try:
        filler_sent = False
        async for kind, payload in _iter_agent_events(
            agent,
            {"messages": [{"role": "user", "content": user_text}]},
            {"configurable": {"thread_id": thread_id}},
            thread_id,
            user_id,
        ):
            if kind == "text":
                final_content += payload
                yield _chunk(completion_id, model, {"content": payload})
            elif kind == "tool_start" and not final_content and not filler_sent:
                # The agent went straight to a tool with no narration — say
                # something so the think stream stays warm and the call feels
                # responsive while the desktop/search runs.
                filler_sent = True
                final_content += _TOOL_FILLER
                yield _chunk(completion_id, model, {"content": _TOOL_FILLER})
    except asyncio.CancelledError:
        raise
    except Exception as e:
        logger.exception("Voice think failed for thread %s", thread_id)
        apology = "Sorry, something went wrong on my end."
        final_content += apology
        yield _chunk(completion_id, model, {"content": apology})

    yield _chunk(completion_id, model, {}, finish="stop")
    yield "data: [DONE]\n\n"

    try:
        _persist_turn(session, thread_id, user_text, final_content)
    except Exception:
        logger.exception("Could not persist voice turn for thread %s", thread_id)
    # Same detached pause as the chat SSE route — never on the response path.
    _schedule_background(_pause_sandbox_if_exists(thread_id))


@router.post("/think")
async def think(
    request: Request,
    session: SessionDep,
) -> Any:
    """OpenAI-compatible chat-completions endpoint Deepgram calls per turn."""
    user_id, thread_id = verify_voice_token(_bearer_token(request))

    thread = session.get(Thread, thread_id)
    if thread is None or thread.user_id != user_id:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, f"Thread '{thread_id}' not found."
        )

    # Read at request time — the module attribute is assigned in lifespan,
    # not at import.
    agent = agent_module.voice_agent
    if agent is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Agent not ready.")

    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid JSON body.")

    messages = body.get("messages") or []
    if not isinstance(messages, list):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid messages.")

    user_text = _last_user_text(messages)
    model = body.get("model") or "atlas"

    if not user_text:
        # Deepgram can send a turn with no usable user text; answer politely
        # instead of erroring so the call continues.
        user_text = "Hello"

    if not body.get("stream"):
        completion_id = f"chatcmpl-{uuid.uuid4().hex[:24]}"
        final_content = ""
        async for line in _think_stream(
            agent, session, thread_id, user_id, user_text, model
        ):
            if line.startswith("data: {"):
                payload = json.loads(line[5:].strip())
                delta = payload["choices"][0]["delta"].get("content")
                if delta:
                    final_content += delta
        return {
            "id": completion_id,
            "object": "chat.completion",
            "created": int(time.time()),
            "model": model,
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": final_content},
                    "finish_reason": "stop",
                }
            ],
            "usage": {
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "total_tokens": 0,
            },
        }

    return StreamingResponse(
        _think_stream(agent, session, thread_id, user_id, user_text, model),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
