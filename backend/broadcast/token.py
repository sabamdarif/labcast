# SPDX-FileCopyrightText: 2026 DEV_Faizan <238895052+faizanfatmi@users.noreply.github.com>
"""
LiveKit token generation — short-lived per-session media credentials.

PAT  = long-term device identity (devices.DeviceToken).
This = short-lived LiveKit JWT, issued when a session starts (master_plan.md §4).
"""

from datetime import timedelta

from django.conf import settings
from livekit import api


def teacher_token(room_id: str, identity: str) -> str:
    """
    Publisher token: can publish screen, can subscribe to see who joins.
    Requires TeacherDeviceRequiredMixin on the calling view (R15).
    """
    return (
        api.AccessToken(settings.LIVEKIT_API_KEY, settings.LIVEKIT_API_SECRET)
        .with_identity(identity)
        .with_name("Teacher")
        .with_ttl(timedelta(hours=8))
        .with_grants(
            api.VideoGrants(
                room_join=True,
                room=room_id,
                can_publish=True,
                can_subscribe=True,
            )
        )
        .to_jwt()
    )


def student_token(room_id: str, identity: str, display_name: str) -> str:
    """
    Subscribe-only token: enforces R5 at the LiveKit grant level, not just UI.
    A student who obtains a teacher token cannot use it here — identities are
    separate and can_publish is hard-off.
    """
    return (
        api.AccessToken(settings.LIVEKIT_API_KEY, settings.LIVEKIT_API_SECRET)
        .with_identity(identity)
        .with_name(display_name)
        .with_ttl(timedelta(hours=8))
        .with_grants(
            api.VideoGrants(
                room_join=True,
                room=room_id,
                can_publish=False,
                can_subscribe=True,
            )
        )
        .to_jwt()
    )


def browser_livekit_url(request: object) -> str:
    """
    Derive the WebSocket URL browsers use to reach LiveKit.

    LIVEKIT_PUBLIC_URL from env takes precedence. Falls back to request's
    Host header, using wss:// when the page is served over HTTPS (prevents
    mixed-content blocks).
    """
    if settings.LIVEKIT_PUBLIC_URL:
        return settings.LIVEKIT_PUBLIC_URL
    host = getattr(request, "META", {}).get("HTTP_HOST", "localhost")  # type: ignore[attr-defined]
    hostname = host.split(":")[0]
    scheme = "wss" if getattr(request, "META", {}).get("wsgi.url_scheme") == "https" else "ws"  # type: ignore[attr-defined]
    return f"{scheme}://{hostname}:7880"
