# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
# SPDX-FileCopyrightText: 2026 DEV_Faizan <238895052+faizanfatmi@users.noreply.github.com>
from devices.models import Device, DeviceToken
from devices.pat import clear_pat_cookie, read_pat_cookie, set_pat_cookie


def get_client_ip(request):  # noqa: ANN001
    # ponytail: REMOTE_ADDR is Caddy's container IP in production;
    # real-IP forwarding deferred to a later phase.
    return getattr(request, "META", {}).get("REMOTE_ADDR", "")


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
            return response
        if ip and request.device is not None and request.device.is_authorized:
            set_pat_cookie(response, DeviceToken.issue(request.device, ip))
        elif presented:
            clear_pat_cookie(response)
        return response
