# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
# SPDX-FileCopyrightText: 2026 DEV_Faizan <238895052+faizanfatmi@users.noreply.github.com>
import ipaddress

from django.conf import settings

from devices.models import Device, DeviceToken
from devices.pat import clear_pat_cookie, read_pat_cookie, set_pat_cookie


def _peer_is_trusted(remote: str) -> bool:
    """True when REMOTE_ADDR is one of the configured proxy hops (Caddy)."""
    try:
        peer = ipaddress.ip_address(remote)
    except ValueError:
        return False
    return any(
        peer in ipaddress.ip_network(net, strict=False)
        for net in settings.TRUSTED_PROXY_NETS
    )


def get_client_ip(request):  # noqa: ANN001
    """
    The browser's address, not the proxy's.

    Django only ever sees Caddy's container address, because Caddy is a separate
    container and Django's port is not published. Without resolving the real
    peer, every LAN client collapses onto one IP: the teacher's registered device
    never matches (so no PAT is issued and /broadcast/ answers 403), and all
    students share a single Device row.

    X-Forwarded-For is trusted only when the immediate peer is Caddy. The
    LAN-facing listeners deliberately set no `trusted_proxies`, so Caddy discards
    any client-supplied value and writes the genuine peer address itself; the
    check here keeps that guarantee explicit rather than assuming it.
    """
    meta = getattr(request, "META", {})
    remote = meta.get("REMOTE_ADDR", "")
    forwarded = meta.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded and _peer_is_trusted(remote):
        # Left-most entry is the original client; Caddy appends to the chain.
        client = forwarded.split(",")[0].strip()
        if client:
            return client
    return remote


class DeviceDetectionMiddleware:
    """
    Attaches request.client_ip, request.device_token and request.device.

    Identity is the PAT. If a valid PAT is presented, it identifies the device.
    Otherwise we fall back to matching the IP purely to recognize a
    teacher-enrolled (or approved) device on first contact and issue a PAT, so
    the device keeps its identity even if its IP later changes (DHCP). An
    approved device that presents no usable PAT is re-issued one here, on the
    way out — this also recovers a cleared/lost cookie.
    """

    def __init__(self, get_response):  # noqa: ANN001
        self.get_response = get_response

    def __call__(self, request):  # noqa: ANN001, ANN204
        ip = get_client_ip(request)
        presented = read_pat_cookie(request)
        request.client_ip = ip
        request.device_token = DeviceToken.validate(presented)
        request.device = (
            request.device_token.device
            if request.device_token
            else Device.objects.filter(last_seen_ip=ip).order_by("-updated_at").first()
        )

        response = self.get_response(request)

        if request.device_token is not None:
            # Keep the audit address current. Identity is the PAT, so a device
            # that moved (DHCP, different lab seat) still resolves correctly —
            # but the recorded address is what the roster and block screens show,
            # and a stale one is simply wrong.
            device = request.device_token.device
            if ip and device.last_seen_ip != ip:
                device.last_seen_ip = ip
                device.save(update_fields=["last_seen_ip", "updated_at"])
            return response
        if ip and request.device is not None and request.device.is_authorized:
            set_pat_cookie(response, DeviceToken.issue(request.device, ip))
        elif presented:
            clear_pat_cookie(response)
        return response
