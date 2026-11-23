# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 DEV_Faizan <238895052+faizanfatmi@users.noreply.github.com>
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""
LiveKit token generation + a helper to disconnect participants.

Every identity here is short-lived and derived from the Django session or the
LiveKit JWT itself; nothing is stored on the client as a long-term credential.
"""

import asyncio
import base64
import hashlib
import hmac
import logging
import time
from datetime import timedelta

from django.conf import settings
from django.http import HttpRequest
from livekit import api

logger = logging.getLogger(__name__)


def teacher_token(room_id: str, identity: str) -> str:
    """Publisher token: can publish screen, can subscribe to see who joins."""
    return (
        api.AccessToken(settings.LIVEKIT_API_KEY, settings.LIVEKIT_API_SECRET)
        .with_identity(identity)
        .with_name("Teacher")
        .with_ttl(timedelta(minutes=5))
        .with_grants(
            api.VideoGrants(
                room_join=True,
                room=room_id,
                can_publish=True,
                can_publish_sources=["screen_share", "screen_share_audio"],
                can_subscribe=True,
            )
        )
        .to_jwt()
    )


def student_token(
    room_id: str, identity: str, display_name: str, admission_binding: str = ""
) -> str:
    """Subscribe-only token: enforces 'can't publish' at the grant level, not just UI."""
    return (
        api.AccessToken(settings.LIVEKIT_API_KEY, settings.LIVEKIT_API_SECRET)
        .with_identity(identity)
        .with_name(display_name)
        .with_attributes({"labcast_admission": admission_binding})
        .with_ttl(timedelta(minutes=5))
        .with_grants(
            api.VideoGrants(
                room_join=True,
                room=room_id,
                can_publish=False,
                can_publish_data=False,
                can_subscribe=True,
            )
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


def browser_livekit_url(request: HttpRequest) -> str:
    """Route signaling through the validated web origin."""
    scheme = "wss" if request.is_secure() else "ws"
    return f"{scheme}://{request.get_host()}/livekit"


def browser_turn_servers(request: HttpRequest, identity: str):
    if not settings.TURN_SECRET:
        from .turn import get_cloudflare_turn_credentials

        return get_cloudflare_turn_credentials()
    host = request.get_host()
    host = host.split("]", 1)[0] + "]" if host.startswith("[") else host.split(":")[0]
    username = f"{int(time.time()) + 14400}:{identity}"
    signature = hmac.new(settings.TURN_SECRET.encode(), username.encode(), hashlib.sha1)
    return [{
        "urls": [f"turns:{host}:5349?transport=tcp"],
        "username": username,
        "credential": base64.b64encode(signature.digest()).decode(),
    }]


async def _remove_participant(room_id: str, identity: str) -> None:
    async with asyncio.timeout(4), api.LiveKitAPI(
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
    except api.ServerError as error:
        if error.code == api.ServerErrorCode.NOT_FOUND:
            return True
        logger.warning("LiveKit guest disconnect failed for room %s: %s", room_id, error.code)
        return False
    except Exception:
        logger.exception("LiveKit room operation failed for room %s", room_id)
        return False


async def _delete_room(room_id: str) -> None:
    async with asyncio.timeout(4), api.LiveKitAPI(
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
    except api.ServerError as error:
        if error.code == api.ServerErrorCode.NOT_FOUND:
            return True
        logger.warning("LiveKit room disconnect failed for room %s: %s", room_id, error.code)
        return False
    except Exception:
        logger.exception("LiveKit room operation failed for room %s", room_id)
        return False


def update_room_metadata(room_id: str, metadata: str) -> None:
    async def update() -> None:
        async with asyncio.timeout(4), api.LiveKitAPI(
            settings.LIVEKIT_URL, settings.LIVEKIT_API_KEY, settings.LIVEKIT_API_SECRET
        ) as lkapi:
            request = api.UpdateRoomMetadataRequest(room=room_id, metadata=metadata)
            try:
                await lkapi.room.update_room_metadata(request)
            except api.ServerError as error:
                if error.code != api.ServerErrorCode.NOT_FOUND:
                    raise
                room = await lkapi.room.create_room(
                    api.CreateRoomRequest(name=room_id, metadata=metadata),
                )
                if room.metadata != metadata:
                    await lkapi.room.update_room_metadata(request)

    asyncio.run(update())
