# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
# SPDX-FileCopyrightText: 2026 DEV_Faizan <238895052+faizanfatmi@users.noreply.github.com>
"""
Phase 6 — anti-spam security. Covers the blocking row of master_plan.md §17
(temp block, tiered expiry, manual unblock), the rate-limit path in enrollment,
and security-event logging (§4).
"""

from datetime import timedelta

import pytest
from django.conf import settings
from django.contrib.admin.sites import AdminSite
from django.test import RequestFactory
from django.utils import timezone

from accounts.models import User
from devices.admin import DeviceAdmin
from devices.models import (
    AccessRequest,
    AccessRequestStatus,
    Device,
    DeviceStatus,
    DeviceToken,
    RegisteredIP,
)
from security.models import BlockRecord, SecurityEvent


def _device(ip: str, status: str = DeviceStatus.APPROVED) -> Device:
    return Device.objects.create(last_seen_ip=ip, status=status)


# ---------------------------------------------------------------------------
# BlockRecord — creation and tiered expiry
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_spam_block_on_unregistered_ip_is_indefinite():
    device = _device("10.8.0.1")
    record = BlockRecord.block(device, "10.8.0.1", "rate limit")
    assert record.expires_at is None


@pytest.mark.django_db
def test_spam_block_on_registered_ip_expires_at_next_midnight():
    RegisteredIP.objects.create(ip_address="10.8.0.2")
    device = _device("10.8.0.2")
    record = BlockRecord.block(device, "10.8.0.2", "rate limit")
    assert record.expires_at is not None
    assert record.expires_at.hour == 0
    assert record.expires_at.minute == 0
    assert record.expires_at.date() == timezone.localdate() + timedelta(days=1)


@pytest.mark.django_db
def test_admin_block_is_indefinite_even_on_registered_ip():
    RegisteredIP.objects.create(ip_address="10.8.0.3")
    device = _device("10.8.0.3")
    record = BlockRecord.block(device, "10.8.0.3", "admin", tiered=False)
    assert record.expires_at is None


@pytest.mark.django_db
def test_block_marks_device_blocked_revokes_pat_and_blocks_requests():
    device = _device("10.8.0.4")
    raw = DeviceToken.issue(device, "10.8.0.4")
    AccessRequest.objects.create(device=device, ip_address="10.8.0.4")

    BlockRecord.block(device, "10.8.0.4", "test")

    device.refresh_from_db()
    assert device.status == DeviceStatus.BLOCKED
    assert DeviceToken.validate(raw, "10.8.0.4") is None
    assert (
        AccessRequest.objects.get(device=device).status == AccessRequestStatus.BLOCKED
    )
    assert SecurityEvent.objects.filter(event_type="device_blocked").exists()


# ---------------------------------------------------------------------------
# Lazy expiry and active_for
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_active_for_returns_none_without_a_record():
    device = _device("10.8.1.1")
    assert BlockRecord.active_for(device) is None


@pytest.mark.django_db
def test_active_for_returns_indefinite_block():
    device = _device("10.8.1.2", status=DeviceStatus.BLOCKED)
    record = BlockRecord.block(device, "10.8.1.2", "test")
    assert BlockRecord.active_for(device) == record


@pytest.mark.django_db
def test_expired_block_lifts_lazily_on_first_read():
    device = _device("10.8.1.3", status=DeviceStatus.BLOCKED)
    record = BlockRecord.block(device, "10.8.1.3", "test")
    record.expires_at = timezone.now() - timedelta(seconds=1)
    record.save(update_fields=["expires_at"])

    assert BlockRecord.active_for(device) is None

    device.refresh_from_db()
    assert device.status == DeviceStatus.PENDING
    assert SecurityEvent.objects.filter(
        event_type="device_unblocked", detail="auto-expired"
    ).exists()


# ---------------------------------------------------------------------------
# Unblock
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_lift_for_handles_a_device_without_a_record():
    device = _device("10.8.2.1", status=DeviceStatus.BLOCKED)
    BlockRecord.lift_for(device, detail="by teacher")
    device.refresh_from_db()
    assert device.status == DeviceStatus.PENDING
    assert SecurityEvent.objects.filter(
        event_type="device_unblocked", detail="by teacher"
    ).exists()


@pytest.mark.django_db
def test_unblock_device_view_requires_teacher(client):
    response = client.post("/dashboard/blocks/1/unblock/")
    assert response.status_code == 302


@pytest.mark.django_db
def test_unblock_device_view_lifts_the_block(client):
    teacher = User.objects.create_user("unblock_teacher", password="pass", is_teacher=True)
    device = _device("10.8.2.2", status=DeviceStatus.BLOCKED)
    BlockRecord.block(device, "10.8.2.2", "test")

    client.login(username="unblock_teacher", password="pass")
    response = client.post(f"/dashboard/blocks/{device.pk}/unblock/")

    assert response.status_code == 302
    device.refresh_from_db()
    assert device.status == DeviceStatus.PENDING
    assert BlockRecord.active_for(device) is None
    teacher.delete()


@pytest.mark.django_db
def test_blocked_devices_view_lists_and_requires_teacher(client):
    teacher = User.objects.create_user("blocks_teacher", password="pass", is_teacher=True)
    device = _device("10.8.2.3", status=DeviceStatus.BLOCKED)
    BlockRecord.block(device, "10.8.2.3", "test")

    response = client.get("/dashboard/blocks/")
    assert response.status_code == 302

    client.login(username="blocks_teacher", password="pass")
    response = client.get("/dashboard/blocks/")
    assert response.status_code == 200
    assert b"10.8.2.3" in response.content
    teacher.delete()


# ---------------------------------------------------------------------------
# Enrollment rate limiting
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_enroll_post_is_redirected_when_device_is_blocked(client):
    device = _device("10.8.3.1", status=DeviceStatus.BLOCKED)
    BlockRecord.block(device, "10.8.3.1", "test")
    before = AccessRequest.objects.count()

    response = client.post("/enroll/", REMOTE_ADDR="10.8.3.1")

    assert response.status_code == 302
    assert AccessRequest.objects.count() == before


@pytest.mark.django_db
def test_enroll_blocks_after_rate_limit_is_exceeded(client):
    device = _device("10.8.3.2")
    for i in range(settings.ENROLL_RATE_LIMIT):
        ar = AccessRequest.objects.create(
            device=device,
            ip_address="10.8.3.2",
            status=AccessRequestStatus.REJECTED,
        )
        # auto_now_add ignores values passed to create(); update() bypasses it.
        # Times sit clearly inside the window, not on its edge: the view computes its
        # own now() a moment later, and a request created exactly at the boundary
        # would fall just outside it.
        AccessRequest.objects.filter(pk=ar.pk).update(
            created_at=timezone.now() - timedelta(minutes=i, seconds=5)
        )
    before = AccessRequest.objects.count()

    response = client.post("/enroll/", REMOTE_ADDR="10.8.3.2")

    assert response.status_code == 302
    device.refresh_from_db()
    assert device.status == DeviceStatus.BLOCKED
    assert AccessRequest.objects.count() == before  # no new request was created
    assert BlockRecord.active_for(device) is not None


@pytest.mark.django_db
def test_enroll_requests_older_than_the_window_do_not_count(client):
    device = _device("10.8.3.3")
    for i in range(settings.ENROLL_RATE_LIMIT):
        ar = AccessRequest.objects.create(
            device=device,
            ip_address="10.8.3.3",
            status=AccessRequestStatus.REJECTED,
        )
        AccessRequest.objects.filter(pk=ar.pk).update(
            created_at=timezone.now() - timedelta(days=1, minutes=i)
        )  # way outside the window — must not count

    response = client.post("/enroll/", REMOTE_ADDR="10.8.3.3")

    device.refresh_from_db()
    assert device.status == DeviceStatus.APPROVED
    assert response.status_code == 302
    assert AccessRequest.objects.filter(device=device, status=AccessRequestStatus.PENDING).exists()


# ---------------------------------------------------------------------------
# Security events
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_pat_ip_mismatch_is_logged_as_a_security_event():
    device = _device("10.8.4.1")
    raw = DeviceToken.issue(device, "10.8.4.1")

    assert DeviceToken.validate(raw, "10.8.4.99") is None
    event = SecurityEvent.objects.get(event_type="pat_ip_mismatch")
    assert event.device == device
    assert event.ip_address == "10.8.4.99"
    assert "bound to 10.8.4.1" in event.detail


@pytest.mark.django_db
def test_security_events_view_requires_teacher(client):
    response = client.get("/dashboard/security-events/")
    assert response.status_code == 302


@pytest.mark.django_db
def test_security_events_view_lists_events(client):
    teacher = User.objects.create_user("events_teacher", password="pass", is_teacher=True)
    device = _device("10.8.4.2")
    BlockRecord.block(device, "10.8.4.2", "test")

    client.login(username="events_teacher", password="pass")
    response = client.get("/dashboard/security-events/")

    assert response.status_code == 200
    assert b"device_blocked" in response.content
    teacher.delete()


# ---------------------------------------------------------------------------
# Django admin break-glass action
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_admin_block_action_creates_an_indefinite_record():
    device = _device("10.8.5.1")
    DeviceAdmin(Device, AdminSite()).block_devices(
        RequestFactory().post("/"), Device.objects.filter(pk=device.pk)
    )
    device.refresh_from_db()
    assert device.status == DeviceStatus.BLOCKED
    record = BlockRecord.objects.get(device=device)
    assert record.expires_at is None
    assert record.reason == "Admin block"
