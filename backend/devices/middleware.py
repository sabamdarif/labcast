# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
from devices.models import Device


def get_client_ip(request: object) -> str:
    # ponytail: REMOTE_ADDR is Caddy's container IP in production;
    # real-IP forwarding deferred to Phase 10
    return getattr(request, "META", {}).get("REMOTE_ADDR", "")  # type: ignore[attr-defined]


class DeviceDetectionMiddleware:
    """
    Attaches request.client_ip and request.device on every request.
    Device is matched by last_seen_ip; None if no record exists yet.
    """

    def __init__(self, get_response):  # type: ignore[misc]
        self.get_response = get_response

    def __call__(self, request):  # type: ignore[misc]
        ip = request.META.get("REMOTE_ADDR", "")
        request.client_ip = ip
        request.device = (
            Device.objects.filter(last_seen_ip=ip).order_by("-updated_at").first()
        )
        return self.get_response(request)
