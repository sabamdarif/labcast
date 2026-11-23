# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Verify the ASGI handoff from Django authorization to room events."""

import asyncio

from config.room_events import RoomEvents


def test_django_authorization_starts_event_stream(monkeypatch):
    async def exercise():
        sent = []
        disconnect = asyncio.Event()

        async def authorize(_scope, receive, send):
            assert (await receive())["type"] == "http.request"
            await send({
                "type": "http.response.start", "status": 204,
                "headers": [(b"X-LabCast-Event-Channels", b"room")],
            })
            await send({"type": "http.response.body", "body": b""})

        app = RoomEvents(authorize)

        async def redis_reader():
            app.ready.set()
            await asyncio.Future()

        monkeypatch.setattr(app, "read_events", redis_reader)

        initial_request = True

        async def receive():
            nonlocal initial_request
            if initial_request:
                initial_request = False
                return {"type": "http.request", "body": b""}
            await disconnect.wait()
            return {"type": "http.disconnect"}

        async def send(message):
            sent.append(message)
            if message.get("body") == b"event: change\ndata: ready\n\n":
                disconnect.set()

        await asyncio.wait_for(
            app({"type": "http", "path": "/room-events/class/1/student/"}, receive, send),
            timeout=2,
        )
        assert sent[0]["status"] == 200
        assert (b"content-type", b"text/event-stream") in sent[0]["headers"]
        assert sent[-1]["body"] == b"event: change\ndata: ready\n\n"
        assert not app.listeners

    asyncio.run(exercise())
