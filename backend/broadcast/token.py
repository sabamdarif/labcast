# SPDX-FileCopyrightText: 2026 DEV_Faizan <238895052+faizanfatmi@users.noreply.github.com>
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""
LiveKit token generation + a helper to disconnect participants.

Every identity here is short-lived and derived from the Django session or the
LiveKit JWT itself; nothing is stored on the client as a long-term credential.
"""

import asyncio
from datetime import timedelta

from django.conf import settings
from livekit import api


def teacher_token(room_id: str, identity: str) -> str:
    """Publisher token: can publish screen, can subscribe to see who joins."""
    return (
        api.AccessToken(settings.LIVEKIT_API_KEY, settings.LIVEKIT_API_SECRET)
        .with_identity(identity)
        .with_name("Teacher")
        .with_ttl(timedelta(hours=8))
        .with_grants(
            api.VideoGrants(room_join=True, room=room_id, can_publish=True, can_subscribe=True)
        )
        .to_jwt()
    )


def student_token(room_id: str, identity: str, display_name: str) -> str:
    """Subscribe-only token: enforces 'can't publish' at the grant level, not just UI."""
    return (
        api.AccessToken(settings.LIVEKIT_API_KEY, settings.LIVEKIT_API_SECRET)
        .with_identity(identity)
        .with_name(display_name)
        .with_ttl(timedelta(hours=8))
        .with_grants(
            api.VideoGrants(room_join=True, room=room_id, can_publish=False, can_subscribe=True)
        )
        .to_jwt()
    )


def student_identity(attendance) -> str:  # noqa: ANN001
    """
    The LiveKit identity for one student in one class.

    Single source of truth: the join view issues the token with this string and
    the kick paths disconnect by it. If the two ever drift apart, kicking
    silently stops working; a student stays in the room with a dead session.
    """
    return f"student-{attendance.pk}"


def browser_livekit_url(request):  # noqa: ANN001
    """
    The WebSocket URL browsers use to reach LiveKit.

    Everything rides the same host as the site: signaling is served at
    `/livekit` on the request host (Caddy proxies it to the LiveKit container),
    so there is one public URL. `LIVEKIT_PUBLIC_URL` from env overrides.
    """
    if settings.LIVEKIT_PUBLIC_URL:
        return settings.LIVEKIT_PUBLIC_URL
    host = getattr(request, "META", {}).get("HTTP_HOST", "localhost")
    scheme = "wss" if getattr(request, "META", {}).get("wsgi.url_scheme") == "https" else "ws"
    return f"{scheme}://{host}/livekit"


async def _remove_participant(room_id: str, identity: str) -> None:
    async with api.LiveKitAPI(
        settings.LIVEKIT_URL, settings.LIVEKIT_API_KEY, settings.LIVEKIT_API_SECRET
    ) as lkapi:
        await lkapi.room.remove_participant(
            api.RoomParticipantIdentity(room=room_id, identity=identity)
        )


def remote_participant(room_id: str, identity: str) -> bool:
    """
    Disconnect one participant from a LiveKit room (best-effort, sync wrapper).
    Returns True if the request was sent successfully. Used to kick a blocked
    student immediately and to disconnect everyone when a class stops.
    """
    try:
        asyncio.run(_remove_participant(room_id, identity))
        return True
    except Exception:  # noqa: BLE001
        return False


async def _delete_room(room_id: str) -> None:
    async with api.LiveKitAPI(
        settings.LIVEKIT_URL, settings.LIVEKIT_API_KEY, settings.LIVEKIT_API_SECRET
    ) as lkapi:
        await lkapi.room.delete_room(api.DeleteRoomRequest(room=room_id))


def delete_room(room_id: str) -> bool:
    """
    Delete a LiveKit room in one call, disconnecting all participants with ROOM_DELETED.
    """
    try:
        asyncio.run(_delete_room(room_id))
        return True
    except Exception:  # noqa: BLE001
        return False
