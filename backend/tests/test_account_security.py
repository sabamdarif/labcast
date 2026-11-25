# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Exercise verification, recovery, and account authorization boundaries."""

import re
from datetime import timedelta
from smtplib import SMTPException

import pytest
from allauth.account.models import EmailAddress
from allauth.mfa.models import Authenticator
from allauth.mfa.recovery_codes.internal.auth import RecoveryCodes
from allauth.mfa.totp.internal.auth import TOTP
from django.core import mail
from django.core.cache import cache
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from accounts.invitations import AccountAdapter, GoogleAdapter, digest
from accounts.mfa import MFAAdapter
from accounts.models import TeacherInvitation, User

pytestmark = pytest.mark.django_db
PASSWORD = "A secure teacher password 48291"


def verification_code():
    match = re.search(r"\b([0-9]{6})\b", str(mail.outbox[-1].body))
    assert match
    return match[1]


@pytest.mark.parametrize("url", ["/accounts/signup/", "/accounts/auth/signup/"])
def test_signup_waits_for_email_code(client, url):
    response = client.post(url, {
        "email": "new@example.test", "password1": PASSWORD, "password2": PASSWORD,
    })
    user = User.objects.get(email="new@example.test")
    assert not user.is_teacher
    assert response["Location"] == reverse("account_email_verification_sent")
    assert len(mail.outbox) == 1
    assert "Hello from LabCast!" in mail.outbox[0].body
    assert "Verify this email address for your LabCast teacher account." in mail.outbox[0].body
    assert "given your email address" not in mail.outbox[0].body
    assert user.username not in mail.outbox[0].body
    code = verification_code()
    assert client.post(response["Location"], {"code": "WRONG1"}).status_code == 200
    user.refresh_from_db()
    assert not user.is_teacher
    assert client.post(response["Location"], {"code": code}).status_code == 302
    user.refresh_from_db()
    assert user.is_teacher
    assert client.get("/accounts/settings/").status_code == 200


def test_unverified_existing_session_cannot_manage_classrooms(client):
    teacher = User.objects.create_user("teacher", password=PASSWORD, is_teacher=True)
    EmailAddress.objects.filter(user=teacher).update(verified=False)
    client.force_login(teacher)
    response = client.get("/dashboard/")
    assert response.status_code == 302
    assert "/confirm-email/" in response["Location"]
    assert client.post("/dashboard/", {"name": "Unauthorized"}).status_code in (302, 429)
    assert not teacher.batches.exists()


def test_mail_failure_does_not_verify_or_lose_account(client, monkeypatch):
    def unavailable(*args, **kwargs):
        raise SMTPException("delivery unavailable")

    monkeypatch.setattr(AccountAdapter, "send_mail", unavailable)
    response = client.post("/accounts/signup/", {
        "email": "retry@example.test", "password1": PASSWORD, "password2": PASSWORD,
    })
    assert response.status_code == 503
    user = User.objects.get(email="retry@example.test")
    assert not user.is_teacher
    assert not EmailAddress.objects.filter(user=user, verified=True).exists()
    monkeypatch.setattr(AccountAdapter, "send_mail", AccountAdapter.__bases__[0].send_mail)
    cache.clear()
    response = client.post("/accounts/login/", {"login": user.email, "password": PASSWORD})
    assert response.status_code == 302, response.context["form"].errors
    assert len(mail.outbox) == 1


def test_duplicate_signup_is_indistinguishable(client):
    User.objects.create_user(
        "teacher", email="taken@example.test", password=PASSWORD, is_teacher=True,
    )
    response = client.post("/accounts/signup/", {
        "email": "TAKEN@example.test", "password1": PASSWORD, "password2": PASSWORD,
    })
    assert response["Location"] == reverse("account_email_verification_sent")
    assert User.objects.filter(email__iexact="taken@example.test").count() == 1


def test_account_settings_and_reauthentication(client):
    user = User.objects.create_user("teacher", password=PASSWORD, is_teacher=True)
    assert client.get("/accounts/settings/").status_code == 302
    client.force_login(user)
    page = client.get("/accounts/settings/")
    assert page.status_code == 200
    assert b"Manage two-factor authentication" in page.content
    assert page["Cache-Control"] == "no-store, private"
    old_email = user.email
    client.post(reverse("account_email"), {"email": "new@example.test", "action_add": ""})
    user.refresh_from_db()
    assert user.email == old_email
    assert not EmailAddress.objects.filter(user=user, email="new@example.test").exists()
    response = client.post(reverse("usersessions_list"))
    assert response.status_code == 302
    assert "reauthenticate" in response["Location"]


def test_teacher_identity_is_displayed_as_email(client):
    user = User.objects.create_user(
        "internal-teacher-id", email="instructor@example.test", password=PASSWORD, is_teacher=True,
    )
    client.post("/accounts/login/", {"login": user.email, "password": PASSWORD})
    response = client.get("/dashboard/")
    assert response.status_code == 200
    assert f"Signed in as {user.email}".encode() in response.content
    assert user.username.encode() not in response.content
    account = client.get("/accounts/settings/")
    assert user.email.encode() in account.content
    assert b"Successfully signed in as" not in account.content
    assert b"Back to account settings" not in account.content
    assert user.username.encode() not in account.content


def test_authenticator_storage_and_single_use_recovery():
    user = User.objects.create_user("teacher", password=PASSWORD, is_teacher=True)
    adapter = MFAAdapter()
    encrypted = adapter.encrypt("secret-value")
    assert encrypted != "secret-value"
    assert adapter.decrypt(encrypted) == "secret-value"
    TOTP.activate(user, "JBSWY3DPEHPK3PXP")
    assert "JBSWY3DPEHPK3PXP" not in str(Authenticator.objects.get(user=user).data)
    recovery = RecoveryCodes.activate(user)
    code = recovery.get_unused_codes()[0]
    assert recovery.validate_code(code)
    assert not recovery.validate_code(code)


def test_invitation_mismatch_does_not_bind_account(client):
    token = "invite-token"
    invite = TeacherInvitation.objects.create(
        email="invited@example.test", digest=digest(token),
        expires_at=timezone.now() + timedelta(days=1),
    )
    client.post(reverse("accounts:accept-invite", args=[token]))
    response = client.post("/accounts/signup/", {
        "email": "other@example.test", "password1": PASSWORD, "password2": PASSWORD,
    })
    assert response.status_code == 200
    assert not User.objects.filter(email="other@example.test").exists()
    invite.refresh_from_db()
    assert not invite.user_id


def test_google_does_not_activate_unverified_email(rf):
    from allauth.socialaccount.models import SocialAccount, SocialLogin

    request = rf.get("/")
    request.session = {}
    user = User(username="google", email="google@example.test")
    sociallogin = SocialLogin(
        user=user, account=SocialAccount(provider="google", uid="google-subject"),
        email_addresses=[EmailAddress(email=user.email, primary=True, verified=False)],
    )
    result = GoogleAdapter(request).save_user(request, sociallogin)
    assert not result.is_teacher


def test_password_change_ends_other_session(client):
    user = User.objects.create_user("teacher", password=PASSWORD, is_teacher=True)
    other = Client()
    for browser in (client, other):
        assert browser.post("/accounts/login/", {
            "login": user.email, "password": PASSWORD,
        }).status_code == 302
    assert other.get("/dashboard/").status_code == 200
    response = client.post(reverse("account_change_password"), {
        "oldpassword": PASSWORD, "password1": PASSWORD + "new", "password2": PASSWORD + "new",
    })
    assert response.status_code == 302
    user.refresh_from_db()
    assert user.check_password(PASSWORD + "new")
    assert other.get("/dashboard/").status_code == 302
    assert client.get("/dashboard/").status_code == 200


def test_verification_expires_and_attempt_limit_aborts(client):
    url = reverse("account_email_verification_sent")
    client.post("/accounts/signup/", {
        "email": "expired@example.test", "password1": PASSWORD, "password2": PASSWORD,
    })
    code = verification_code()
    session = client.session
    state = session["account_email_verification_code"]
    state["at"] -= 901
    session["account_email_verification_code"] = state
    session.save()
    assert client.post(url, {"code": code}).status_code == 302
    assert not User.objects.get(email="expired@example.test").is_teacher
    cache.clear()
    client.post("/accounts/login/", {"login": "expired@example.test", "password": PASSWORD})
    for _ in range(3):
        client.post(url, {"code": "WRONG1"})
    assert "account_email_verification_code" not in client.session
    assert not User.objects.get(email="expired@example.test").is_teacher


def test_resend_is_throttled(client):
    client.post("/accounts/signup/", {
        "email": "resend@example.test", "password1": PASSWORD, "password2": PASSWORD,
    })
    client.post(reverse("account_email_verification_sent"), {"action": "resend"})
    assert len(mail.outbox) == 1


def test_mfa_login_and_recovery_code_reuse(client):
    user = User.objects.create_user("teacher", password=PASSWORD, is_teacher=True)
    TOTP.activate(user, "JBSWY3DPEHPK3PXP")
    recovery = RecoveryCodes.activate(user)
    code = recovery.get_unused_codes()[0]
    response = client.post("/accounts/login/", {"login": user.email, "password": PASSWORD})
    assert response["Location"] == reverse("mfa_authenticate")
    assert client.get("/dashboard/").status_code == 302
    assert client.post(response["Location"], {"code": code}).status_code == 302
    assert client.get("/dashboard/").status_code == 200
    second = Client()
    second.post("/accounts/login/", {"login": user.email, "password": PASSWORD})
    assert second.post(reverse("mfa_authenticate"), {"code": code}).status_code == 200
    assert second.get("/dashboard/").status_code == 302


def test_password_reset_preserves_mfa_and_revokes_sessions(client):
    from urllib.parse import urlsplit

    user = User.objects.create_user("teacher", password=PASSWORD, is_teacher=True)
    client.post("/accounts/login/", {"login": user.email, "password": PASSWORD})
    TOTP.activate(user, "JBSWY3DPEHPK3PXP")
    recovery = Client()
    recovery.post(reverse("account_reset_password"), {"email": user.email})
    link = re.search(r"https?://\S+/password/reset/key/\S+", str(mail.outbox[-1].body))
    assert link
    response = recovery.get(urlsplit(link[0]).path)
    assert response.status_code == 302
    response = recovery.post(response["Location"], {
        "password1": PASSWORD + "reset", "password2": PASSWORD + "reset",
    })
    assert response.status_code == 302
    user.refresh_from_db()
    assert user.check_password(PASSWORD + "reset")
    assert Authenticator.objects.filter(user=user, type=Authenticator.Type.TOTP).exists()
    assert client.get("/dashboard/").status_code == 302
    assert recovery.get("/dashboard/").status_code == 302
    assert recovery.post("/accounts/login/", {
        "login": user.email, "password": PASSWORD + "reset",
    })["Location"] == reverse("mfa_authenticate")


def test_email_change_with_mfa_keeps_old_address_until_verified(client):
    user = User.objects.create_user("teacher", password=PASSWORD, is_teacher=True)
    TOTP.activate(user, "JBSWY3DPEHPK3PXP")
    RecoveryCodes.activate(user)
    client.force_login(user)
    assert client.post(reverse("account_reauthenticate"), {"password": PASSWORD}).status_code == 302
    old_email = user.email
    response = client.post(reverse("account_email"), {
        "email": "replacement@example.test", "action_add": "",
    })
    assert response.status_code == 302
    user.refresh_from_db()
    assert user.email == old_email
    code = verification_code()
    client.post(reverse("account_email_verification_sent"), {"code": code})
    user.refresh_from_db()
    assert user.email == "replacement@example.test"
    assert Authenticator.objects.filter(user=user, type=Authenticator.Type.TOTP).exists()
    assert not EmailAddress.objects.filter(user=user, email=old_email).exists()


def test_csrf_and_redirect_boundaries():
    browser = Client(enforce_csrf_checks=True)
    assert browser.post("/accounts/signup/", {}).status_code == 403
    user = User.objects.create_user("teacher", password=PASSWORD, is_teacher=True)
    response = Client().post("/accounts/login/?next=https://attacker.example/", {
        "login": user.email, "password": PASSWORD,
    })
    assert response["Location"] == "/dashboard/"


@pytest.mark.parametrize("with_totp", [False, True])
def test_retired_passkey_does_not_block_supported_login(client, with_totp):
    user = User.objects.create_user("teacher", password=PASSWORD, is_teacher=True)
    Authenticator.objects.create(user=user, type=Authenticator.Type.WEBAUTHN, data={})
    if with_totp:
        TOTP.activate(user, "JBSWY3DPEHPK3PXP")
    response = client.post("/accounts/login/", {"login": user.email, "password": PASSWORD})
    expected = reverse("mfa_authenticate") if with_totp else "/dashboard/"
    assert response["Location"] == expected
    assert client.get("/dashboard/").status_code == (302 if with_totp else 200)


def test_inactive_teacher_cannot_sign_in(client):
    teacher = User.objects.create_user(
        "inactive", password=PASSWORD, is_teacher=True, is_active=False,
    )
    response = client.post("/accounts/login/", {"login": teacher.email, "password": PASSWORD})
    assert response["Location"] == reverse("account_inactive")
    assert client.get("/dashboard/").status_code == 302


def test_google_identity_must_be_linked_before_it_can_sign_in(rf, settings):
    from allauth.core.context import request_context
    from allauth.socialaccount.adapter import get_adapter
    from allauth.socialaccount.models import SocialAccount, SocialLogin

    settings.SOCIALACCOUNT_PROVIDERS = {
        "google": {"APPS": [{"client_id": "test-client", "secret": "test-secret"}]},
    }
    teacher = User.objects.create_user("teacher", password=PASSWORD, is_teacher=True)
    request = rf.get("/")
    request.user = teacher
    request.session = {}

    def provider_login():
        return SocialLogin(
            provider=get_adapter(request).get_provider(request, "google"),
            user=User(email=teacher.email),
            account=SocialAccount(provider="google", uid="google-subject"),
            email_addresses=[EmailAddress(email=teacher.email, verified=True, primary=True)],
        )

    with request_context(request):
        unlinked = provider_login()
        unlinked.lookup()
        assert not unlinked.is_existing
        assert not SocialAccount.objects.filter(user=teacher).exists()

        unlinked.connect(request, teacher)
        linked = provider_login()
        linked.lookup()
        assert linked.is_existing
        assert linked.user == teacher


def test_account_settings_layout_renders_profile_dropdown(client):
    teacher = User.objects.create_user(
        "nav-teacher", email="navteacher@example.test", password=PASSWORD, is_teacher=True,
    )
    client.force_login(teacher)
    response = client.get("/accounts/settings/")
    assert response.status_code == 200
    content = response.content.decode()

    assert '<a href="/dashboard/">Dashboard</a>' not in content
    assert 'class="profile-dropdown"' in content
    assert 'class="profile-dropdown__trigger"' in content
    assert 'id="profile-dropdown-trigger"' in content
    assert 'class="profile-dropdown__name">navteacher@example.test</span>' in content
    assert 'class="user-avatar">N</div>' in content


def test_exam_actions_do_not_leak_messages_to_account_pages(client):
    from classes.models import Batch
    from exams.models import Exam, ExamQuestion, QuestionTestCase

    teacher = User.objects.create_user(
        "exam-teacher", email="examteacher@example.test", password=PASSWORD, is_teacher=True,
    )
    batch = Batch.objects.create(teacher=teacher, name="CS-A")
    exam = Exam.objects.create(teacher=teacher, batch=batch, title="uyts")
    question = ExamQuestion.objects.create(
        exam=exam, title="Sum", description_markdown="Print sum.",
    )
    QuestionTestCase.objects.create(question=question, expected_output="42")

    client.force_login(teacher)
    assert client.post(reverse("exams:publish", args=[exam.pk])).status_code == 302
    assert client.post(reverse("exams:end", args=[exam.pk])).status_code == 302

    settings_page = client.get("/accounts/settings/")
    assert settings_page.status_code == 200
    assert b"account-notice" not in settings_page.content
    assert b"is now live" not in settings_page.content
    assert b"ended." not in settings_page.content

    password_page = client.get(reverse("account_change_password"))
    assert password_page.status_code == 200
    assert b"account-notice" not in password_page.content
    assert b"is now live" not in password_page.content


def test_account_settings_hides_and_drains_queued_messages(client):
    teacher = User.objects.create_user(
        "settings-teacher", email="settingsteacher@example.test",
        password=PASSWORD, is_teacher=True,
    )
    client.force_login(teacher)
    assert client.post(reverse("account_reauthenticate"), {"password": PASSWORD}).status_code == 302
    assert client.post(reverse("account_email"), {
        "email": "next@example.test", "action_add": "",
    }).status_code == 302

    settings_page = client.get("/accounts/settings/")
    assert settings_page.status_code == 200
    assert b"account-notice" not in settings_page.content

    password_page = client.get(reverse("account_change_password"))
    assert password_page.status_code == 200
    assert b"account-notice" not in password_page.content

