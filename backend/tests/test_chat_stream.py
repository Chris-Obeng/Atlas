from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

import asyncio

from app.api.dependencies import get_agent, get_existing_thread
from app.api.v1 import chat as chat_module
from app.core.database import get_session
from app.main import app
from app.schemas.chat import TextDeltaData
from app.schemas.thread import ChatMessage, Thread


class StreamingAgent:
    async def astream_events(self, *args, **kwargs):
        yield {
            "event": "on_chat_model_stream",
            "data": {"chunk": type("Chunk", (), {"content": "hello"})()},
        }

    async def aget_state(self, config):
        return type("State", (), {"next": (), "tasks": ()})()


def test_sse_keeps_structured_data_for_single_encoding():
    event = chat_module._sse("text_delta", TextDeltaData(token="hi"))

    assert event.event == "text_delta"
    assert event.data == {"token": "hi"}


def test_state_reports_no_interrupt_without_hitl():
    result = asyncio.run(
        chat_module.get_thread_state(
            "thread-1", Thread(thread_id="thread-1"), StreamingAgent()
        )
    )

    assert result.is_interrupted is False
    assert result.pending_tool is None
    assert result.pending_input is None


def test_chat_endpoint_streams_without_unawaited_coroutine(monkeypatch):
    async def no_pause(thread_id):
        return None

    monkeypatch.setattr(chat_module, "_pause_sandbox_if_exists", no_pause)
    app.dependency_overrides[get_existing_thread] = lambda: Thread(
        thread_id="thread-1"
    )
    app.dependency_overrides[get_agent] = lambda: StreamingAgent()

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(Thread(thread_id="thread-1", user_id="test-user"))
        session.commit()

        app.dependency_overrides[get_session] = lambda: session
        try:
            response = TestClient(app).post(
                "/v1/threads/thread-1/chat",
                json={"message": "hello"},
            )
        finally:
            app.dependency_overrides.clear()

        messages = session.exec(
            select(ChatMessage).where(ChatMessage.thread_id == "thread-1")
        ).all()

    assert response.status_code == 200
    assert "event: text_delta" in response.text
    assert 'data: {"token": "hello"}' in response.text
    assert [(message.role, message.content) for message in messages] == [
        ("user", "hello"),
        ("assistant", "hello"),
    ]


# --- Inline reasoning filter -------------------------------------------------


def test_think_filter_strips_a_complete_reasoning_block():
    filter_ = chat_module._ThinkTagFilter()

    assert filter_.feed("<think>secret reasoning</think>Answer.") == "Answer."
    assert filter_.flush() == ""


def test_think_filter_keeps_text_around_reasoning():
    filter_ = chat_module._ThinkTagFilter()

    out = filter_.feed("Before<think>hidden</think>After")

    assert out == "BeforeAfter"


def test_think_filter_handles_tags_split_across_chunks():
    filter_ = chat_module._ThinkTagFilter()
    chunks = ["Hi <thi", "nk>plan", "ning</thi", "nk> there"]

    streamed = "".join(filter_.feed(chunk) for chunk in chunks)

    assert streamed == "Hi  there"
    assert "planning" not in streamed


def test_think_filter_holds_back_a_partial_tag_only():
    filter_ = chat_module._ThinkTagFilter()

    # A bare "<" might begin a tag, so it is held back for one chunk.
    assert filter_.feed("text <") == "text "
    assert filter_.feed(" 3") == "< 3"


def test_think_filter_drops_unterminated_reasoning():
    filter_ = chat_module._ThinkTagFilter()

    assert filter_.feed("Sure.<think>still thinking") == "Sure."
    assert filter_.flush() == ""


def test_think_filter_emits_plain_text_unchanged():
    filter_ = chat_module._ThinkTagFilter()

    assert filter_.feed("plain answer") == "plain answer"
    assert filter_.flush() == ""


def test_chat_endpoint_strips_inline_reasoning(monkeypatch):
    class ThinkingAgent:
        async def astream_events(self, *args, **kwargs):
            for piece in ("<think>weigh", "ing options</think>", "Final answer."):
                yield {
                    "event": "on_chat_model_stream",
                    "data": {"chunk": type("Chunk", (), {"content": piece})()},
                }

        async def aget_state(self, config):
            return type("State", (), {"next": (), "tasks": ()})()

    async def no_pause(thread_id):
        return None

    monkeypatch.setattr(chat_module, "_pause_sandbox_if_exists", no_pause)
    app.dependency_overrides[get_existing_thread] = lambda: Thread(
        thread_id="thread-1"
    )
    app.dependency_overrides[get_agent] = lambda: ThinkingAgent()

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(Thread(thread_id="thread-1", user_id="test-user"))
        session.commit()

        app.dependency_overrides[get_session] = lambda: session
        try:
            response = TestClient(app).post(
                "/v1/threads/thread-1/chat",
                json={"message": "hello"},
            )
        finally:
            app.dependency_overrides.clear()

        messages = session.exec(
            select(ChatMessage).where(ChatMessage.thread_id == "thread-1")
        ).all()

    assert response.status_code == 200
    assert "<think>" not in response.text
    assert "weigh" not in response.text
    assert 'data: {"token": "Final answer."}' in response.text
    assert [(message.role, message.content) for message in messages] == [
        ("user", "hello"),
        ("assistant", "Final answer."),
    ]
