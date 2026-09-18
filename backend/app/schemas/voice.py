from pydantic import BaseModel, Field


class VoiceSessionRequest(BaseModel):
    """Body for POST /v1/voice/session — the thread the call belongs to."""

    thread_id: str = Field(min_length=1)


class VoiceSessionResponse(BaseModel):
    """Everything the browser needs to open a Deepgram Voice Agent session.

    `deepgram_token` is a short-lived Deepgram JWT (temp token) used as the
    WebSocket credential. `voice_token` is our HMAC-signed token that
    Deepgram echoes back to the think endpoint — it proves the caller may
    drive `thread_id` and survives far longer than a Clerk session token.
    """

    deepgram_token: str
    deepgram_expires_in: int
    think_url: str
    voice_token: str
    expires_in: int
