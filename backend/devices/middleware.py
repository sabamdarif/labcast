# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
# SPDX-FileCopyrightText: 2026 DEV_Faizan <238895052+faizanfatmi@users.noreply.github.com>
from devices.models import Device, DeviceToken
from devices.pat import clear_pat_cookie, read_pat_cookie, set_pat_cookie


def get_client_ip(request: object) -> str:
    # ponytail: REMOTE_ADDR is Caddy's container IP in production;
    # real-IP forwarding deferred to Phase 10
    return getattr(request, "META", {}).get("REMOTE_ADDR", "")  # type: ignore[attr-defined]


class DeviceDetectionMiddleware:
    """
    Attaches request.client_ip, request.device_token and request.device.

    Identity comes from the PAT when a valid one is presented; otherwise it falls back
    to matching the IP, which is enough to run enrollment but never enough to
    authorize anything.

    An approved device that presents no usable PAT is issued one here, on the way out.
    That has to happen on the device's own request: approval is performed in the
    *teacher's* browser and device registration from the host-only admin plane, so
    neither can set a cookie on the machine being approved. Re-minting also covers a
    cleared or lost cookie — common on re-imaged lab machines — at the cost of
    trusting the bound IP, which is the trust boundary here regardless
    (master_plan.md §9, "Honest limits").
    """

    def __init__(self, get_response):  # type: ignore[misc]
        self.get_response = get_response

    def __call__(self, request):  # type: ignore[misc]
        ip = get_client_ip(request)
        presented = read_pat_cookie(request)
        request.client_ip = ip
        request.device_token = DeviceToken.validate(presented, ip)
        request.device = (
            request.device_token.device
            if request.device_token
            else Device.objects.filter(last_seen_ip=ip).order_by("-updated_at").first()
        )

        response = self.get_response(request)

        if request.device_token is not None:
            return response
        if ip and request.device is not None and request.device.is_authorized:
            # `ip` is guarded: a PAT bound to "" would match every address-less request.
            set_pat_cookie(response, DeviceToken.issue(request.device, ip))
        elif presented:
            clear_pat_cookie(response)
        return response
