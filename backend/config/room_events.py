# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Publish room changes after commit and fan them out without holding Django threads."""

import asyncio
import logging
import random
from collections import defaultdict
from contextlib import suppress
from functools import lru_cache, partial
from hashlib import sha256
from typing import Any

from django.conf import settings
from django.db import transaction
from django.http import HttpResponse
from redis import Redis
from redis.asyncio import Redis as AsyncRedis
from redis.exceptions import RedisError

logger = logging.getLogger(__name__)


def _prefix() -> str:
    secret = settings.SECRET_KEY
    if not secret:
        raise RuntimeError("SECRET_KEY is required for room events")
    return f"labcast:events:{sha256(secret.encode()).hexdigest()[:16]}"


def event_channel(kind: str, pk: int | str, audience: str = "room") -> str:
    return f"{_prefix()}:{kind}:{pk}:{audience}"


def session_event(session_key: str) -> str:
    return event_channel("session", sha256(session_key.encode()).hexdigest())


@lru_cache(maxsize=2)
def _publisher(url: str) -> Redis:
    return Redis.from_url(url, socket_timeout=1, socket_connect_timeout=1)


def _publish(channels: tuple[str, ...]) -> None:
    url = settings.ROOM_EVENTS_REDIS_URL
    if not url:
        return
    try:
        with _publisher(url).pipeline(transaction=False) as pipeline:
            for channel in channels:
                pipeline.publish(channel, "")
            pipeline.execute()
    except RedisError:
        logger.warning("Unable to publish room update", exc_info=True)


def notify(*channels: str) -> None:
    transaction.on_commit(partial(_publish, channels))


def authorize_events(*channels: str) -> HttpResponse:
    return HttpResponse(status=204, headers={
        "X-LabCast-Event-Channels": " ".join(channels),
        "Cache-Control": "private, no-store",
    })


class RoomEvents:
    def __init__(self, django):
        self.django = django
        self.listeners: dict[str, set[asyncio.Event]] = defaultdict(set)
        self.ready = asyncio.Event()
        self.reauthorize: set[asyncio.Event] = set()
        self.requests = asyncio.Semaphore(8)
        self.reader: asyncio.Task[None] | None = None

    async def read_events(self):
        async with AsyncRedis.from_url(
            settings.ROOM_EVENTS_REDIS_URL, decode_responses=True, socket_connect_timeout=2,
            health_check_interval=20,
        ) as redis, redis.pubsub(ignore_subscribe_messages=False) as subscription:
            await subscription.psubscribe(f"{_prefix()}:*")
            async for message in subscription.listen():
                if message["type"] == "psubscribe":
                    self.ready.set()
                    for subscribers in self.listeners.values():
                        for listener in subscribers:
                            listener.set()
                elif message["type"] == "pmessage":
                    channel = message["channel"]
                    listeners = self.listeners.get(channel)
                    if not listeners:
                        continue
                    if channel.split(":")[3] in {"account", "batch", "session"}:
                        self.reauthorize.update(listeners)
                    for listener in listeners:
                        listener.set()

    async def stream(self, channels: list[str], send):
        listener = asyncio.Event()
        for channel in channels:
            self.listeners[channel].add(listener)
        if self.reader is None or self.reader.done():
            self.ready.clear()
            self.reader = asyncio.create_task(self.read_events())
        reader = self.reader
        try:
            await send({
                "type": "http.response.start", "status": 200,
                "headers": [
                    (b"content-type", b"text/event-stream"),
                    (b"cache-control", b"private, no-store"),
                ],
            })
            async with asyncio.TaskGroup() as tasks:
                streaming = tasks.create_task(self.send_updates(listener, send))
                await asyncio.wait((reader, streaming), return_when=asyncio.FIRST_COMPLETED)
                streaming.cancel()
            if reader.done() and not reader.cancelled() and reader.exception():
                logger.warning("Room events connection lost: %s", reader.exception())
            await send({"type": "http.response.body", "body": b""})
        finally:
            self.reauthorize.discard(listener)
            for channel in channels:
                self.listeners[channel].discard(listener)
                if not self.listeners[channel]:
                    del self.listeners[channel]
            if not self.listeners and not reader.done():
                reader.cancel()
                if self.reader is reader:
                    self.reader = None

    async def send_updates(self, listener, send):
        async def send_event(body: bytes):
            await send({"type": "http.response.body", "body": body, "more_body": True})

        await send_event(f"retry: {random.randrange(2500, 5001)}\n\n".encode())
        await self.ready.wait()
        if listener in self.reauthorize:
            return
        listener.clear()
        await send_event(b"event: change\ndata: ready\n\n")
        while True:
            try:
                await asyncio.wait_for(listener.wait(), timeout=25)
            except TimeoutError:
                await send_event(b": keepalive\n\n")
            else:
                if listener in self.reauthorize:
                    return
                listener.clear()
                await send_event(b"event: change\ndata: changed\n\n")

    async def __call__(self, scope, receive, send):
        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 1008})
            return
        if scope["type"] != "http":
            return
        if not scope["path"].startswith("/room-events/"):
            async with self.requests:
                await self.django(scope, receive, send)
            return

        first_message = await receive()
        if first_message["type"] == "http.disconnect":
            return
        if first_message.get("more_body") or first_message.get("body"):
            await send({"type": "http.response.start", "status": 400, "headers": []})
            await send({"type": "http.response.body", "body": b""})
            return

        authorized_request_received = False

        # Django cancels its receive listener when authorization ends.
        async def authorization_receive():
            nonlocal authorized_request_received
            if not authorized_request_received:
                authorized_request_received = True
                return first_message
            return await asyncio.Future()

        channels: list[str] = []
        streaming = False

        async def capture(message: dict[str, Any]):
            nonlocal streaming
            if message["type"] == "http.response.start":
                headers = {name.lower(): value for name, value in message["headers"]}
                if message["status"] == 204 and b"x-labcast-event-channels" in headers:
                    channels.extend(headers[b"x-labcast-event-channels"].decode().split())
                    streaming = True
            if not streaming:
                await send(message)

        async with self.requests:
            await self.django(scope, authorization_receive, capture)
        if not streaming:
            return

        async def wait_for_disconnect():
            while (await receive())["type"] != "http.disconnect":
                pass

        tasks = [
            asyncio.create_task(self.stream(channels, send)),
            asyncio.create_task(wait_for_disconnect()),
        ]
        try:
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                task.result()
        finally:
            for task in tasks:
                task.cancel()
            with suppress(asyncio.CancelledError):
                await asyncio.gather(*tasks)
