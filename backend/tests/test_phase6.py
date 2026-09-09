# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
# SPDX-FileCopyrightText: 2026 DEV_Faizan <238895052+faizanfatmi@users.noreply.github.com>
"""
Phase 6 (refactored) — blocking & anti-spam. Tiering is driven by
Device.is_known_lab; anti-spam lives in Ask-To-Join; the audit log is admin-only.
"""

from datetime import timedelta

import pytest
from django.conf import settings
from django.utils import timezone

from accounts.models import User
from classes.models import LabClass
from devices.models import (
    AccessRequest,
    AccessRequestStatus,
    Device,
    DeviceRole,
    DeviceStatus,
    DeviceToken,
)
from security.models import BlockRecord, SecurityEvent


def _device(ip: str, status: str = DeviceStatus.APPROVED, known: bool = False) -> Device:
    return Device.objects.create(
        last_seen_ip=ip, status=status, is_known_lab=known, role=DeviceRole.STUDENT
    )


def _teacher(name: str = "p6_teacher") -> User:
    return User.objects.create_user(name, password="pass", is_teacher=True)


def _cls(teacher: User, name: str = "Phase 6 Class") -> LabClass:
    return LabClass.objects.create(name=name, teacher=teacher)


# ---------------------------------------------------------------------------
# BlockRecord — creation and tiered expiry
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_spam_block_on_unknown_device_is_indefinite():
    device = _device("10.8.0.1")
    record = BlockRecord.block(device, "10.8.0.1", "rate limit")
    assert record.expires_at is None


@pytest.mark.django_db
def test_spam_block_on_known_lab_device_expires_at_next_midnight():
    device = _device("10.8.0.2", known=True)
    record = BlockRecord.block(device, "10.8.0.2", "rate limit")
    assert record.expires_at is not None
    assert record.expires_at.hour == 0
    assert record.expires_at.minute == 0
    assert record.expires_at.date() == timezone.localdate() + timedelta(days=1)


@pytest.mark.django_db
def test_manual_block_is_indefinite_even_on_known_lab():
    device = _device("10.8.0.3", known=True)
    record = BlockRecord.block(device, "10.8.0.3", "admin", tiered=False)
    assert record.expires_at is None


@pytest.mark.django_db
def test_block_marks_device_blocked_revokes_pat_and_blocks_requests():
    teacher = _teacher()
    cls = _cls(teacher)
    device = _device("10.8.0.4")
    raw = DeviceToken.issue(device, "10.8.0.4")
    AccessRequest.objects.create(device=device, lab_class=cls, ip_address="10.8.0.4")

    BlockRecord.block(device, "10.8.0.4", "test")

    device.refresh_from_db()
    assert device.status == DeviceStatus.BLOCKED
    assert DeviceToken.validate(raw) is None
    assert AccessRequest.objects.get(device=device).status == AccessRequestStatus.BLOCKED
    assert SecurityEvent.objects.filter(event_type="device_blocked").exists()
    cls.delete()
    teacher.delete()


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
    assert SecurityEvent.objects.filter(event_type="device_unblocked", detail="by teacher").exists()


@pytest.mark.django_db
def test_unblock_device_view_requires_teacher(client):
    response = client.post("/dashboard/blocked/1/unblock/")
    assert response.status_code == 302


@pytest.mark.django_db
def test_unblock_device_view_lifts_the_block(client):
    teacher = _teacher("unblock_teacher")
    device = _device("10.8.2.2", status=DeviceStatus.BLOCKED)
    BlockRecord.block(device, "10.8.2.2", "test")

    client.login(username="unblock_teacher", password="pass")
    response = client.post(f"/dashboard/blocked/{device.pk}/unblock/")

    assert response.status_code == 302
    device.refresh_from_db()
    assert device.status == DeviceStatus.PENDING
    assert BlockRecord.active_for(device) is None
    teacher.delete()


@pytest.mark.django_db
def test_blocked_devices_view_lists_and_requires_teacher(client):
    teacher = _teacher("blocks_teacher")
    device = _device("10.8.2.3", status=DeviceStatus.BLOCKED)
    BlockRecord.block(device, "10.8.2.3", "test")

    response = client.get("/dashboard/blocked/")
    assert response.status_code == 302

    client.login(username="blocks_teacher", password="pass")
    response = client.get("/dashboard/blocked/")
    assert response.status_code == 200
    assert b"10.8.2.3" in response.content
    teacher.delete()


# ---------------------------------------------------------------------------
# Anti-spam on Ask-To-Join
# ---------------------------------------------------------------------------


def _ask_url(cls: LabClass) -> str:
    return f"/class/{cls.code}/ask/"


@pytest.mark.django_db
def test_ask_blocks_after_rate_limit_is_exceeded(client):
    teacher = _teacher()
    cls = _cls(teacher)
    cls.start()  # Ask To Join only while ACTIVE
    device = _device("10.8.3.2", known=True)
    for i in range(settings.ENROLL_RATE_LIMIT):
        ar = AccessRequest.objects.create(
            device=device,
            lab_class=cls,
            ip_address="10.8.3.2",
            status=AccessRequestStatus.REJECTED,
        )
        AccessRequest.objects.filter(pk=ar.pk).update(
            created_at=timezone.now() - timedelta(minutes=i, seconds=5)
        )
    before = AccessRequest.objects.count()

    response = client.post(
        _ask_url(cls),
        {"name": "A", "roll_number": "1", "machine_number": "M1", "os": "Linux"},
        REMOTE_ADDR="10.8.3.2",
    )

    assert response.status_code == 302
    device.refresh_from_db()
    assert device.status == DeviceStatus.BLOCKED
    assert AccessRequest.objects.count() == before  # no new request was created
    assert BlockRecord.active_for(device) is not None
    cls.delete()
    teacher.delete()


@pytest.mark.django_db
def test_ask_requests_older_than_the_window_do_not_count(client):
    teacher = _teacher()
    cls = _cls(teacher)
    cls.start()
    device = _device("10.8.3.3")
    for i in range(settings.ENROLL_RATE_LIMIT):
        ar = AccessRequest.objects.create(
            device=device,
            lab_class=cls,
            ip_address="10.8.3.3",
            status=AccessRequestStatus.REJECTED,
        )
        AccessRequest.objects.filter(pk=ar.pk).update(
            created_at=timezone.now() - timedelta(days=1, minutes=i)
        )

    response = client.post(
        _ask_url(cls),
        {"name": "B", "roll_number": "2", "machine_number": "M2", "os": "Windows"},
        REMOTE_ADDR="10.8.3.3",
    )

    device.refresh_from_db()
    assert device.status == DeviceStatus.APPROVED
    assert response.status_code == 302
    assert AccessRequest.objects.filter(device=device, status=AccessRequestStatus.PENDING).exists()
    cls.delete()
    teacher.delete()


# ---------------------------------------------------------------------------
# Security events — admin /host/ only
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_security_events_view_requires_superuser(client):
    response = client.get("/host/security-events/")
    assert response.status_code == 302


@pytest.mark.django_db
def test_security_events_view_rejects_teacher(client):
    teacher = _teacher("events_teacher")
    client.login(username="events_teacher", password="pass")
    response = client.get("/host/security-events/")
    assert response.status_code == 403
    teacher.delete()


@pytest.mark.django_db
def test_security_events_view_lists_events_for_admin(client):
    su = User.objects.create_superuser("events_su", password="pass")
    device = _device("10.8.4.2")
    BlockRecord.block(device, "10.8.4.2", "test")

    client.login(username="events_su", password="pass")
    response = client.get("/host/security-events/")

    assert response.status_code == 200
    assert b"device_blocked" in response.content
    su.delete()
