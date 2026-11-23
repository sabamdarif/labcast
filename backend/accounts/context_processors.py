# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Expose enabled sign-in methods and active student account to templates."""

from typing import Any

from django.conf import settings
from django.http import HttpRequest

from .student_auth import current_account, student_memberships


def authentication(request: HttpRequest) -> dict[str, Any]:
    data: dict[str, Any] = {
        "google_enabled": bool(settings.GOOGLE_CLIENT_ID and settings.GOOGLE_CLIENT_SECRET),
    }
    session = getattr(request, "session", None)
    if session and session.get("student_account"):
        account = current_account(request)
        if account:
            data["student_account"] = account
            data["current_student"] = (
                student_memberships(request).select_related("batch", "account").first()
            )
    return data

