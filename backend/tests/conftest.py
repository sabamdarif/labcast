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


def student_join(client, room, roll, *, follow=False):
    """Give the browser a student session and load the normal room URL."""
    from accounts.models import StudentAccount
    from accounts.student_auth import SESSION_KEY
    from classes.models import LabClass

    student = room.batch.students.filter(roll_number=roll).first()
    account, _ = StudentAccount.objects.get_or_create(
        email=f"student-{student.pk if student else 'outside'}@example.test",
    )
    if student:
        student.account = account
        student.save(update_fields=["account"])
    session = client.session
    session[SESSION_KEY] = {"id": account.pk, "version": account.session_version}
    session.save()
    url = f"/{room.code}/" if isinstance(room, LabClass) else f"/exam/{room.code}/"
    return client.get(url, follow=follow)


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
