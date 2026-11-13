# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""
Cloudflare TURN credential generation for cross-network WebRTC relay.

Fetches short-lived TURN credentials from Cloudflare Realtime API to enable
off-LAN clients (cellular, different wifi) to relay video through Cloudflare's
global edge network.
"""

import json
import logging
import time
import urllib.request
from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.cache import cache

try:
    import fcntl
except ImportError:
    fcntl = None  # type: ignore[assignment]

logger = logging.getLogger(__name__)

_CACHE_KEY = "cloudflare_turn_ice_servers"
_DEFAULT_TTL_SECONDS = 172800  # 48 hours (Cloudflare maximum)
_SOFT_REFRESH_SECONDS = 86400  # 24 hours soft refresh
_FAILURE_BACKOFF_SECONDS = 60
_MISSING = object()


def _get_lock_file() -> Path:
    cache_dir = getattr(
        settings,
        "_cache_path",
        Path(getattr(settings, "BASE_DIR", ".")) / "data" / "cache",
    )
    return Path(cache_dir) / "turn_refresh.lock"


def _fetch_ice_servers(key_id: str, api_token: str, ttl_seconds: int) -> list[dict[str, Any]]:
    """Call the Cloudflare Realtime API. Raises on any failure."""
    url = f"https://rtc.live.cloudflare.com/v1/turn/keys/{key_id}/credentials/generate-ice-servers"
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


def _fetch_and_cache(key_id: str, api_token: str, ttl_seconds: int) -> list[dict[str, Any]]:
    try:
        ice_servers = _fetch_ice_servers(key_id, api_token, ttl_seconds)
    except Exception as e:
        logger.warning("Failed to fetch Cloudflare TURN credentials: %s", e)
        cache.set(
            _CACHE_KEY,
            {"ice_servers": [], "soft_expires_at": time.time() + _FAILURE_BACKOFF_SECONDS},
            _FAILURE_BACKOFF_SECONDS,
        )
        return []

    now = time.time()
    payload = {
        "ice_servers": ice_servers,
        "fetched_at": now,
        "soft_expires_at": now + _SOFT_REFRESH_SECONDS,
    }
    cache.set(_CACHE_KEY, payload, ttl_seconds)
    logger.info("Fetched Cloudflare TURN credentials (ttl=%ss)", ttl_seconds)
    return ice_servers


def _try_refresh_background(
    key_id: str,
    api_token: str,
    ttl_seconds: int,
    cached: dict[str, Any],
) -> None:
    """Non-blocking background refresh when soft expiry has passed."""
    if fcntl is None:
        return
    lock_file = _get_lock_file()
    try:
        lock_file.parent.mkdir(parents=True, exist_ok=True)
        with open(lock_file, "w") as f:
            try:
                fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                return  # Another worker is refreshing; return immediately

            try:
                ice_servers = _fetch_ice_servers(key_id, api_token, ttl_seconds)
                now = time.time()
                payload = {
                    "ice_servers": ice_servers,
                    "fetched_at": now,
                    "soft_expires_at": now + _SOFT_REFRESH_SECONDS,
                }
                cache.set(_CACHE_KEY, payload, ttl_seconds)
                logger.info("Refreshed Cloudflare TURN credentials (ttl=%ss)", ttl_seconds)
            except Exception as e:
                logger.warning("Failed to refresh Cloudflare TURN credentials: %s", e)
                cached["soft_expires_at"] = time.time() + 300
                cache.set(_CACHE_KEY, cached, ttl_seconds)
            finally:
                fcntl.flock(f.fileno(), fcntl.LOCK_UN)
    except Exception as e:
        logger.debug("Could not acquire lock for TURN refresh: %s", e)


def _fetch_cold(key_id: str, api_token: str, ttl_seconds: int) -> list[dict[str, Any]]:
    if fcntl is None:
        return _fetch_and_cache(key_id, api_token, ttl_seconds)

    lock_file = _get_lock_file()
    try:
        lock_file.parent.mkdir(parents=True, exist_ok=True)
        with open(lock_file, "w") as f:
            try:
                fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                got_lock = True
            except OSError:
                got_lock = False

            if got_lock:
                try:
                    return _fetch_and_cache(key_id, api_token, ttl_seconds)
                finally:
                    fcntl.flock(f.fileno(), fcntl.LOCK_UN)
            else:
                for _ in range(15):
                    time.sleep(0.1)
                    cached = cache.get(_CACHE_KEY, _MISSING)
                    if cached is not _MISSING:
                        if isinstance(cached, dict):
                            return cached.get("ice_servers", [])
                        if isinstance(cached, list):
                            return cached
                return _fetch_and_cache(key_id, api_token, ttl_seconds)
    except Exception as e:
        logger.debug("Error during cold cache lock: %s", e)
        return _fetch_and_cache(key_id, api_token, ttl_seconds)


def get_cloudflare_turn_credentials(
    ttl_seconds: int = _DEFAULT_TTL_SECONDS,
) -> list[dict[str, Any]]:
    """
    Fetch TURN credentials from Cloudflare Realtime API, memoised in Django's cache.

    Uses lockless stale-while-revalidate caching with 48h TTL and 24h soft refresh.
    Returns ICE servers structure compatible with RTCPeerConnection.
    """
    key_id = settings.CLOUDFLARE_TURN_KEY_ID
    api_token = settings.CLOUDFLARE_TURN_API_TOKEN

    if not key_id or not api_token:
        logger.debug("Cloudflare TURN not configured (missing KEY_ID or API_TOKEN)")
        return []

    cached = cache.get(_CACHE_KEY, _MISSING)
    if cached is not _MISSING:
        if isinstance(cached, list):
            return cached
        if isinstance(cached, dict):
            now = time.time()
            if now < cached.get("soft_expires_at", 0):
                return cached.get("ice_servers", [])
            _try_refresh_background(key_id, api_token, ttl_seconds, cached)
            return cached.get("ice_servers", [])

    return _fetch_cold(key_id, api_token, ttl_seconds)
