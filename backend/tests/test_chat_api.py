import asyncio

import app.api.v1.chat as chat_module


class FailingAgent:
    async def astream_events(self, *args, **kwargs):
        raise RuntimeError("agent failed")
        yield

    async def aget_state(self, config):
        return type("State", (), {"next": (), "tasks": ()})()


def test_stream_pauses_sandbox_after_agent_error(monkeypatch):
    paused = []

    async def fake_pause(thread_id):
        paused.append(thread_id)

    monkeypatch.setattr(chat_module, "_pause_sandbox_if_exists", fake_pause)

    async def collect():
        return [
            event
            async for event in chat_module._stream_agent(
                FailingAgent(),
                {"messages": []},
                chat_module._build_config("thread-1"),
                "thread-1",
                "user-1",
            )
        ]

    events = asyncio.run(collect())

    assert events[0].event == "error"
    assert paused == ["thread-1"]
