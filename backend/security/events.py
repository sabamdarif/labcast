# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
def log_event(event_type: str, detail: str = "") -> None:
    # Local import keeps security.models free of a module-level cycle if it ever
    # starts importing callers' models.
    from .models import SecurityEvent

    SecurityEvent.objects.create(event_type=event_type, detail=detail)
