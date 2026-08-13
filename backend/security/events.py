# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
def log_event(
    event_type: str, ip_address: str | None = None, device=None, detail: str = ""
) -> None:
    # Local import: security.models imports devices.models, and devices.models must
    # be free of a top-level security import or the two apps cycle at import time.
    from .models import SecurityEvent

    SecurityEvent.objects.create(
        event_type=event_type,
        ip_address=ip_address,
        device=device,
        detail=detail,
    )
