# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Verify the ASGI handoff from Django authorization to room events."""

import asyncio
import http.client
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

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


def test_uvicorn_worker_handles_rapid_http11_keepalive(tmp_path):
    app_file = tmp_path / "keepalive_app.py"
    app_file.write_text(
        "from config.room_events import RoomEvents\n"
        "async def ok(scope, receive, send):\n"
        "    await receive()\n"
        "    await send({'type': 'http.response.start', 'status': 200, "
        "'headers': [(b'content-length', b'2')]})\n"
        "    await send({'type': 'http.response.body', 'body': b'ok'})\n"
        "application = RoomEvents(ok)\n"
    )
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]

    backend_dir = Path(__file__).resolve().parents[1]
    env = dict(os.environ, PYTHONPATH=f"{tmp_path}{os.pathsep}{backend_dir}")
    proc = subprocess.Popen(
        [
            sys.executable, "-m", "gunicorn",
            "--no-control-socket",
            "--bind", f"127.0.0.1:{port}",
            "--workers", "1",
            "--worker-class", "uvicorn_worker.UvicornWorker",
            "--keep-alive", "125",
            "keepalive_app:application",
        ],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        conn = None
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                stderr = proc.stderr.read() if proc.stderr else ""
                raise AssertionError(f"gunicorn exited early: {stderr}")
            try:
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
                conn.request("GET", "/health/")
                first = conn.getresponse()
                assert first.status == 200
                assert first.read() == b"ok"
                break
            except OSError:
                if conn is not None:
                    conn.close()
                    conn = None
                time.sleep(0.05)
        else:
            raise AssertionError("gunicorn did not become ready in time")

        assert conn is not None
        for _ in range(10):
            conn.request("GET", "/health/")
            response = conn.getresponse()
            assert response.status == 200
            assert response.read() == b"ok"
        conn.close()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
