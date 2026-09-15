# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""
Cloudflare TURN credential generation for cross-network WebRTC relay.

Fetches short-lived TURN credentials from Cloudflare Realtime API to enable
off-LAN clients (cellular, different wifi) to relay video through Cloudflare's
global edge network.
"""

import json
import logging
import urllib.request
from typing import Any

from django.conf import settings
from django.core.cache import cache

logger = logging.getLogger(__name__)

_CACHE_KEY = "cloudflare_turn_ice_servers"
_DEFAULT_TTL_SECONDS = 3600
# Hand out a cached entry only until just before Cloudflare expires it, so a
# viewer that connects late never receives already-dead credentials.
_CACHE_SAFETY_MARGIN_SECONDS = 300
# A failed fetch is cached too — briefly. Without this, a wrong key or an API
# outage means one blocking outbound call per join render, and a 250-student
# class start turns into 250 of them.
_FAILURE_BACKOFF_SECONDS = 60

# Distinguishes "nothing cached" from "cached an empty result" — cache.get()
# returns None for a miss, but [] is a legitimate cached value.
_MISSING = object()


def _fetch_ice_servers(key_id: str, api_token: str, ttl_seconds: int) -> list[dict[str, Any]]:
    """Call the Cloudflare Realtime API. Raises on any failure."""
    url = (
        "https://rtc.live.cloudflare.com/v1/turn/keys/"
        f"{key_id}/credentials/generate-ice-servers"
    )
    req = urllib.request.Request(
        url,
        data=json.dumps({"ttl": ttl_seconds}).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_token}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=5) as response:
        data = json.loads(response.read().decode("utf-8"))
    return data.get("iceServers", [])


def get_cloudflare_turn_credentials(
    ttl_seconds: int = _DEFAULT_TTL_SECONDS,
) -> list[dict[str, Any]]:
    """
    Fetch TURN credentials from Cloudflare Realtime API, memoised in Django's cache.

    Returns ICE servers structure compatible with RTCPeerConnection, including
    both STUN and TURN servers with temporary credentials.

    Args:
        ttl_seconds: Credential lifetime (default 1 hour). Max 172800 (48 hours).

    Returns:
        List of ICE server configs:
        [
            {"urls": ["stun:stun.cloudflare.com:3478"]},
            {
                "urls": ["turn:turn.cloudflare.com:3478?transport=udp", ...],
                "username": "...",
                "credential": "..."
            }
        ]

    Fallback:
        Returns [] if env vars not set or the API call fails. This is safe —
        browsers will use default STUN servers and LAN-only connections still work.

    Cost: the HTTP call happens once per TTL window per worker process, not once
    per page render. Every student join renders a page.
    """
    key_id = settings.CLOUDFLARE_TURN_KEY_ID
    api_token = settings.CLOUDFLARE_TURN_API_TOKEN

    if not key_id or not api_token:
        logger.debug("Cloudflare TURN not configured (missing KEY_ID or API_TOKEN)")
        return []

    cached = cache.get(_CACHE_KEY, _MISSING)
    if cached is not _MISSING:
        return cached  # type: ignore[return-value]

    try:
        ice_servers = _fetch_ice_servers(key_id, api_token, ttl_seconds)
    except Exception as e:
        logger.warning("Failed to fetch Cloudflare TURN credentials: %s", e)
        cache.set(_CACHE_KEY, [], _FAILURE_BACKOFF_SECONDS)
        return []

    logger.info("Fetched Cloudflare TURN credentials (ttl=%ss)", ttl_seconds)
    cache.set(
        _CACHE_KEY,
        ice_servers,
        max(ttl_seconds - _CACHE_SAFETY_MARGIN_SECONDS, 60),
    )
    return ice_servers
