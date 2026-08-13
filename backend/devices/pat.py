# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
# SPDX-FileCopyrightText: 2026 DEV_Faizan <238895052+faizanfatmi@users.noreply.github.com>
"""
PAT cookie plumbing.

The flags live in one place so there is a single thing to audit against R16, and so
Phase 10 has one file to verify rather than a grep across views.
"""

from django.conf import settings
from django.http import HttpResponse


def read_pat_cookie(request: object) -> str:
    return getattr(request, "COOKIES", {}).get(settings.PAT_COOKIE_NAME, "")


def set_pat_cookie(response: HttpResponse, raw_token: str) -> None:
    response.set_cookie(
        settings.PAT_COOKIE_NAME,
        raw_token,
        max_age=settings.PAT_LIFETIME_DAYS * 24 * 60 * 60,
        secure=settings.PAT_COOKIE_SECURE,
        httponly=True,  # out of reach of any injected script
        samesite="Strict",  # never sent on a cross-site request
    )


def clear_pat_cookie(response: HttpResponse) -> None:
    """Drop a PAT the server will not honour, so the browser stops replaying it."""
    response.delete_cookie(settings.PAT_COOKIE_NAME, samesite="Strict")
