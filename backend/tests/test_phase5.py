# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
# SPDX-FileCopyrightText: 2026 DEV_Faizan <238895052+faizanfatmi@users.noreply.github.com>
"""
Phase 5 — PAT system. Covers the PAT row of master_plan.md §17 (valid, invalid,
expired, revoked) plus IP binding, cookie flags, the two-factor publish gate and the
yearly lifecycle job.
"""

import hashlib
import logging
from datetime import timedelta
from io import StringIO

import pytest
from django.conf import settings
from django.contrib.admin.sites import AdminSite
from django.core.management import call_command
from django.http import HttpResponse
from django.test import RequestFactory, override_settings
from django.urls import path
from django.utils import timezone
from django.views.generic import View

from accounts.models import User
from accounts.views import TeacherDeviceRequiredMixin
from devices.admin import DeviceAdmin
from devices.models import (
    AccessRequest,
    Device,
    DeviceRole,
    DeviceStatus,
    DeviceToken,
    hash_pat,
)

PAT = settings.PAT_COOKIE_NAME


# ---------------------------------------------------------------------------
# Probe views — a test-only urlconf, activated with @pytest.mark.urls.
# Phase 8 owns the real publish view; what is under test here is the gate on it.
# ---------------------------------------------------------------------------


class _PublishProbe(TeacherDeviceRequiredMixin, View):
    def get(self, request):
        return HttpResponse("published")


class _IdentityProbe(View):
    """Echoes the identity the middleware resolved, so tests can assert on it."""

    def get(self, request):
        device = request.device
        token = request.device_token
        return HttpResponse(f"{device.pk if device else ''}:{token.pk if token else ''}")


urlpatterns = [
    path("publish-probe/", _PublishProbe.as_view()),
    path("identity-probe/", _IdentityProbe.as_view()),
]


def _approved(ip: str, role: str = DeviceRole.STUDENT) -> Device:
    return Device.objects.create(last_seen_ip=ip, role=role, status=DeviceStatus.APPROVED)


# ---------------------------------------------------------------------------
# hash_pat / generation
# ---------------------------------------------------------------------------


def test_hash_pat_is_sha256_hex():
    digest = hash_pat("token-value")
    assert digest == hashlib.sha256(b"token-value").hexdigest()
    assert len(digest) == 64


@pytest.mark.django_db
def test_issue_stores_only_the_digest():
    device = _approved("10.7.0.1")
    raw = DeviceToken.issue(device, "10.7.0.1")

    assert len(raw) >= 43  # 256 bits, base64url-encoded
    token = DeviceToken.objects.get(device=device)
    assert token.token_hash == hash_pat(raw)
    assert not DeviceToken.objects.filter(token_hash=raw).exists()


@pytest.mark.django_db
def test_issue_is_unpredictable():
    device = _approved("10.7.0.2")
    assert DeviceToken.issue(device, "10.7.0.2") != DeviceToken.issue(device, "10.7.0.2")


@pytest.mark.django_db
def test_issue_expires_in_a_year():
    device = _approved("10.7.0.3")
    DeviceToken.issue(device, "10.7.0.3")
    token = DeviceToken.objects.get(device=device)
    expected = timezone.now() + timedelta(days=settings.PAT_LIFETIME_DAYS)
    assert abs((token.expires_at - expected).total_seconds()) < 60


@pytest.mark.django_db
def test_issue_replaces_the_previous_pat():
    device = _approved("10.7.0.4")
    first = DeviceToken.issue(device, "10.7.0.4")
    second = DeviceToken.issue(device, "10.7.0.4")

    assert DeviceToken.objects.filter(device=device).count() == 2
    assert DeviceToken.validate(first, "10.7.0.4") is None
    assert DeviceToken.validate(second, "10.7.0.4") is not None


# ---------------------------------------------------------------------------
# validate — the §17 matrix
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_validate_accepts_a_bound_token():
    device = _approved("10.7.1.1")
    raw = DeviceToken.issue(device, "10.7.1.1")
    token = DeviceToken.validate(raw, "10.7.1.1")
    assert token is not None
    assert token.device == device


@pytest.mark.django_db
def test_validate_rejects_empty_and_unknown():
    assert DeviceToken.validate("", "10.7.1.2") is None
    assert DeviceToken.validate("not-a-real-token", "10.7.1.2") is None


@pytest.mark.django_db
def test_validate_rejects_expired():
    device = _approved("10.7.1.3")
    raw = "expired-token-value"
    DeviceToken.objects.create(
        device=device,
        token_hash=hash_pat(raw),
        ip_address="10.7.1.3",
        expires_at=timezone.now() - timedelta(seconds=1),
    )
    assert DeviceToken.validate(raw, "10.7.1.3") is None


@pytest.mark.django_db
def test_validate_rejects_revoked():
    device = _approved("10.7.1.4")
    raw = DeviceToken.issue(device, "10.7.1.4")
    DeviceToken.objects.get(device=device).revoke()
    assert DeviceToken.validate(raw, "10.7.1.4") is None


@pytest.mark.django_db
def test_validate_rejects_a_token_from_another_ip(caplog):
    device = _approved("10.7.1.5")
    raw = DeviceToken.issue(device, "10.7.1.5")
    with caplog.at_level(logging.WARNING, logger="devices.models"):
        assert DeviceToken.validate(raw, "10.7.1.99") is None
    assert "rejected" in caplog.text


@pytest.mark.django_db
def test_is_active_tracks_expiry_and_revocation():
    device = _approved("10.7.1.6")
    DeviceToken.issue(device, "10.7.1.6")
    token = DeviceToken.objects.get(device=device)
    assert token.is_active

    token.revoke()
    assert not token.is_active
    revoked_at = token.revoked_at
    token.revoke()  # idempotent — a second revoke must not move the timestamp
    assert token.revoked_at == revoked_at


@pytest.mark.django_db
def test_revoke_for_reports_how_many_it_killed():
    device = _approved("10.7.1.7")
    DeviceToken.issue(device, "10.7.1.7")
    assert DeviceToken.revoke_for(device) == 1
    assert DeviceToken.revoke_for(device) == 0


# ---------------------------------------------------------------------------
# Cookie storage and middleware
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_approved_device_is_issued_a_hardened_cookie(client):
    _approved("10.7.2.1")
    response = client.get("/health/", REMOTE_ADDR="10.7.2.1")

    morsel = response.cookies[PAT]
    assert morsel.value
    assert morsel["httponly"]
    assert morsel["samesite"] == "Strict"
    assert morsel["max-age"] == settings.PAT_LIFETIME_DAYS * 24 * 60 * 60
    assert DeviceToken.validate(morsel.value, "10.7.2.1") is not None


@pytest.mark.django_db
@override_settings(PAT_COOKIE_SECURE=True)
def test_pat_cookie_is_secure_when_configured(client):
    _approved("10.7.2.2")
    response = client.get("/health/", REMOTE_ADDR="10.7.2.2")
    assert response.cookies[PAT]["secure"]


@pytest.mark.django_db
def test_unapproved_device_gets_no_pat(client):
    Device.objects.create(last_seen_ip="10.7.2.3", status=DeviceStatus.PENDING)
    response = client.get("/health/", REMOTE_ADDR="10.7.2.3")
    assert PAT not in response.cookies
    assert not DeviceToken.objects.exists()


@pytest.mark.django_db
def test_unknown_ip_gets_no_pat(client):
    response = client.get("/health/", REMOTE_ADDR="10.7.2.4")
    assert PAT not in response.cookies
    assert not DeviceToken.objects.exists()


@pytest.mark.django_db
def test_valid_pat_is_not_reissued(client):
    device = _approved("10.7.2.5")
    client.get("/health/", REMOTE_ADDR="10.7.2.5")
    client.get("/health/", REMOTE_ADDR="10.7.2.5")
    assert DeviceToken.objects.filter(device=device).count() == 1


@pytest.mark.django_db
def test_stale_cookie_is_cleared(client):
    Device.objects.create(last_seen_ip="10.7.2.6", status=DeviceStatus.PENDING)
    client.cookies[PAT] = "a-token-this-server-never-issued"
    response = client.get("/health/", REMOTE_ADDR="10.7.2.6")
    assert response.cookies[PAT].value == ""
    assert response.cookies[PAT]["max-age"] == 0


@pytest.mark.django_db
@pytest.mark.urls("tests.test_phase5")
def test_pat_identity_beats_the_ip_match(client):
    holder = _approved("10.7.2.7")
    raw = DeviceToken.issue(holder, "10.7.2.7")
    # A second row on the same address would win the fallback lookup by recency.
    squatter = _approved("10.7.2.7")
    client.cookies[PAT] = raw

    response = client.get("/identity-probe/", REMOTE_ADDR="10.7.2.7")
    device_pk, token_pk = response.content.decode().split(":")
    assert int(device_pk) == holder.pk != squatter.pk
    assert token_pk


@pytest.mark.django_db
def test_approval_delivers_a_pat_on_the_next_visit(client):
    """The Phase 5 deliverable, end to end: enroll → teacher approves → PAT lands."""
    teacher = User.objects.create_user("pat_teacher", password="pass", is_teacher=True)

    client.post("/enroll/", REMOTE_ADDR="10.7.3.1")
    device = Device.objects.get(last_seen_ip="10.7.3.1")
    status_page = client.get("/enroll/status/", REMOTE_ADDR="10.7.3.1")
    assert PAT not in status_page.cookies  # pending — nothing to identify yet

    AccessRequest.objects.get(device=device).approve(teacher)

    status_page = client.get("/enroll/status/", REMOTE_ADDR="10.7.3.1")
    token = DeviceToken.validate(status_page.cookies[PAT].value, "10.7.3.1")
    assert token is not None
    assert token.device == device


# ---------------------------------------------------------------------------
# Revocation
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_removing_a_teacher_device_revokes_its_pat(client):
    superuser = User.objects.create_superuser("pat_su", password="pass")
    device = _approved("10.7.4.1", role=DeviceRole.TEACHER)
    raw = DeviceToken.issue(device, "10.7.4.1")

    client.force_login(superuser)
    client.post(f"/admin-panel/teacher-devices/{device.pk}/remove/")

    assert DeviceToken.validate(raw, "10.7.4.1") is None


@pytest.mark.django_db
def test_rejecting_a_request_revokes_the_devices_pat():
    teacher = User.objects.create_user("pat_rejecter", password="pass", is_teacher=True)
    device = _approved("10.7.4.3")
    raw = DeviceToken.issue(device, "10.7.4.3")

    AccessRequest.objects.create(device=device, ip_address="10.7.4.3").reject(teacher)

    device.refresh_from_db()
    assert device.status == DeviceStatus.REJECTED
    assert DeviceToken.validate(raw, "10.7.4.3") is None


@pytest.mark.django_db
def test_re_approval_after_rejection_mints_a_fresh_pat(client):
    """The old cookie must not walk a re-approved device back in on its stale token."""
    teacher = User.objects.create_user("pat_reapprover", password="pass", is_teacher=True)
    device = _approved("10.7.4.4")
    stale = DeviceToken.issue(device, "10.7.4.4")
    AccessRequest.objects.create(device=device, ip_address="10.7.4.4").reject(teacher)

    AccessRequest.objects.create(device=device, ip_address="10.7.4.4").approve(teacher)

    client.cookies[PAT] = stale
    response = client.get("/enroll/status/", REMOTE_ADDR="10.7.4.4")
    assert DeviceToken.validate(stale, "10.7.4.4") is None
    assert DeviceToken.validate(response.cookies[PAT].value, "10.7.4.4") is not None


@pytest.mark.django_db
def test_blocking_a_device_revokes_its_pat():
    device = _approved("10.7.4.2")
    raw = DeviceToken.issue(device, "10.7.4.2")

    DeviceAdmin(Device, AdminSite()).block_devices(
        RequestFactory().post("/"), Device.objects.filter(pk=device.pk)
    )

    device.refresh_from_db()
    assert device.status == DeviceStatus.BLOCKED
    assert DeviceToken.validate(raw, "10.7.4.2") is None


# ---------------------------------------------------------------------------
# Publish gate — teacher PAT *and* Django login (R15)
# ---------------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.urls("tests.test_phase5")
def test_publish_needs_a_login(client):
    device = _approved("10.7.5.1", role=DeviceRole.TEACHER)
    client.cookies[PAT] = DeviceToken.issue(device, "10.7.5.1")
    # A copied teacher cookie is exactly the Phase 10 replay check.
    response = client.get("/publish-probe/", REMOTE_ADDR="10.7.5.1")
    assert response.status_code == 302


@pytest.mark.django_db
@pytest.mark.urls("tests.test_phase5")
def test_publish_needs_a_teacher_pat(client):
    User.objects.create_user("pat_no_device", password="pass", is_teacher=True)
    client.login(username="pat_no_device", password="pass")
    response = client.get("/publish-probe/", REMOTE_ADDR="10.7.5.2")
    assert response.status_code == 403


@pytest.mark.django_db
@pytest.mark.urls("tests.test_phase5")
def test_publish_rejects_a_student_pat(client):
    device = _approved("10.7.5.3")
    client.cookies[PAT] = DeviceToken.issue(device, "10.7.5.3")
    User.objects.create_user("pat_student_dev", password="pass", is_teacher=True)
    client.login(username="pat_student_dev", password="pass")

    response = client.get("/publish-probe/", REMOTE_ADDR="10.7.5.3")
    assert response.status_code == 403


@pytest.mark.django_db
@pytest.mark.urls("tests.test_phase5")
def test_publish_rejects_a_revoked_teacher_device(client):
    device = _approved("10.7.5.4", role=DeviceRole.TEACHER)
    raw = DeviceToken.issue(device, "10.7.5.4")
    Device.objects.filter(pk=device.pk).update(status=DeviceStatus.REVOKED)
    client.cookies[PAT] = raw
    User.objects.create_user("pat_revoked_dev", password="pass", is_teacher=True)
    client.login(username="pat_revoked_dev", password="pass")

    response = client.get("/publish-probe/", REMOTE_ADDR="10.7.5.4")
    assert response.status_code == 403


@pytest.mark.django_db
@pytest.mark.urls("tests.test_phase5")
def test_publish_allows_both_factors(client):
    device = _approved("10.7.5.5", role=DeviceRole.TEACHER)
    client.cookies[PAT] = DeviceToken.issue(device, "10.7.5.5")
    User.objects.create_user("pat_both", password="pass", is_teacher=True)
    client.login(username="pat_both", password="pass")

    response = client.get("/publish-probe/", REMOTE_ADDR="10.7.5.5")
    assert response.status_code == 200
    assert response.content == b"published"


@pytest.mark.django_db
@pytest.mark.urls("tests.test_phase5")
def test_publish_rejects_a_non_teacher_account(client):
    device = _approved("10.7.5.6", role=DeviceRole.TEACHER)
    client.cookies[PAT] = DeviceToken.issue(device, "10.7.5.6")
    User.objects.create_user("pat_not_teacher", password="pass")
    client.login(username="pat_not_teacher", password="pass")

    response = client.get("/publish-probe/", REMOTE_ADDR="10.7.5.6")
    assert response.status_code == 403


# ---------------------------------------------------------------------------
# Yearly lifecycle job
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_rotate_pats_deletes_only_dead_tokens():
    live_device = _approved("10.7.6.1")
    DeviceToken.issue(live_device, "10.7.6.1")

    revoked_device = _approved("10.7.6.2")
    DeviceToken.issue(revoked_device, "10.7.6.2")
    DeviceToken.revoke_for(revoked_device)

    expired_device = _approved("10.7.6.3")
    DeviceToken.objects.create(
        device=expired_device,
        token_hash=hash_pat("long-gone"),
        ip_address="10.7.6.3",
        expires_at=timezone.now() - timedelta(days=1),
    )

    out = StringIO()
    call_command("rotate_pats", stdout=out)

    assert "Deleted 2" in out.getvalue()
    assert list(DeviceToken.objects.values_list("device", flat=True)) == [live_device.pk]


@pytest.mark.django_db
def test_rotate_pats_dry_run_changes_nothing():
    device = _approved("10.7.6.4")
    DeviceToken.issue(device, "10.7.6.4")
    DeviceToken.revoke_for(device)

    out = StringIO()
    call_command("rotate_pats", "--dry-run", stdout=out)

    assert "1 dead PAT(s) would be deleted." in out.getvalue()
    assert DeviceToken.objects.count() == 1
