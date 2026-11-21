# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""
Global pytest fixtures for backend tests.
"""

import os

os.environ.setdefault(
    "SECRET_KEY", "test-secret-key-at-least-32-chars-long-for-testing"
)
os.environ.setdefault("LIVEKIT_API_KEY", "devkey")
os.environ.setdefault(
    "LIVEKIT_API_SECRET", "devsecret_labcast_jwt_secret_key_32b"
)

import pytest


@pytest.fixture(autouse=True)
def _disable_ssl_redirect(settings):
    """Test client talks HTTP directly to Django, not through Caddy's TLS
    termination, so SECURE_SSL_REDIRECT would redirect every request to HTTPS
    and break all tests.  Disable it here; Caddy's redirect is tested separately."""
    settings.SECURE_SSL_REDIRECT = False
    settings.WHITENOISE_USE_FINDERS = True


def private_join(client, room, roll, *, follow=False):
    """Issue a deterministic test credential for the existing roster entry."""
    from classes.guest import digest
    from classes.models import GuestAdmission, LabClass

    passcode = f"test-passcode-{room.code}-{roll}"
    student = room.batch.students.filter(roll_number=roll).first()
    if student:
        room_filter = {"lab_class": room} if isinstance(room, LabClass) else {"exam": room}
        GuestAdmission.objects.get_or_create(
            **room_filter, student=student, defaults={"digest": digest(passcode)}
        )
    return client.post("/join/", {"code": room.code, "passcode": passcode}, follow=follow)


@pytest.fixture(autouse=True)
def _verified_teacher_factory(monkeypatch, settings):
    """Existing classroom fixtures represent teachers who completed verification."""
    from allauth.account.models import EmailAddress
    from django.core.cache import cache

    from accounts.models import User

    cache.clear()
    manager = User.objects
    create_user = manager.create_user

    def verified_user(*args, **kwargs):
        if kwargs.get("is_teacher") and not kwargs.get("email"):
            username = kwargs.get("username") or args[0]
            kwargs["email"] = f"{username}@example.test"
        user = create_user(*args, **kwargs)
        if user.is_teacher:
            EmailAddress.objects.get_or_create(
                user=user, email=user.email, defaults={"verified": True, "primary": True},
            )
        return user

    monkeypatch.setattr(manager, "create_user", verified_user)
