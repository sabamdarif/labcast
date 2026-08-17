# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""
Phase 7 — class management. Covers the classes row of master_plan.md §17
(authorized, unauthorized, blocked student) plus class lifecycle, the join
roster, and teacher kick/block of joined devices.
"""

import pytest
from django.conf import settings

from accounts.models import User
from attendance.models import Attendance
from classes.models import ClassStatus, LabClass
from devices.models import Device, DeviceRole, DeviceStatus, DeviceToken
from security.models import BlockRecord

PAT = settings.PAT_COOKIE_NAME


def _approved(ip: str, role: str = DeviceRole.STUDENT) -> Device:
    return Device.objects.create(last_seen_ip=ip, role=role, status=DeviceStatus.APPROVED)


def _pending(ip: str) -> Device:
    return Device.objects.create(last_seen_ip=ip, status=DeviceStatus.PENDING)


def _teacher(name: str = "class_teacher") -> User:
    return User.objects.create_user(name, password="pass", is_teacher=True)


def _class(teacher: User, name: str = "Networking 101") -> LabClass:
    return LabClass.objects.create(name=name, teacher=teacher)


# ---------------------------------------------------------------------------
# Class creation and listing
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_class_list_requires_teacher(client):
    response = client.get("/classes/")
    assert response.status_code == 302


@pytest.mark.django_db
def test_class_list_shows_only_own_classes(client):
    teacher = _teacher()
    other = _teacher("other_teacher")
    _class(teacher, "My Class")
    _class(other, "Other Class")

    client.login(username="class_teacher", password="pass")
    response = client.get("/classes/")

    assert b"My Class" in response.content
    assert b"Other Class" not in response.content


@pytest.mark.django_db
def test_create_class_requires_teacher(client):
    response = client.post("/classes/new/")
    assert response.status_code == 302


@pytest.mark.django_db
def test_create_class_creates_pending_class(client):
    teacher = _teacher()
    client.login(username="class_teacher", password="pass")

    response = client.post("/classes/new/")

    assert response.status_code == 200
    data = response.json()
    assert "room_id" in data
    assert "join_url" in data
    cls = LabClass.objects.get()
    assert cls.teacher == teacher
    assert cls.status == ClassStatus.PENDING


# ---------------------------------------------------------------------------
# Start and stop
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_start_class_via_view(client):
    teacher = _teacher()
    cls = _class(teacher)
    client.login(username="class_teacher", password="pass")

    client.post(f"/classes/{cls.room_id}/start/")
    cls.refresh_from_db()
    assert cls.status == ClassStatus.ACTIVE
    assert cls.started_at is not None


@pytest.mark.django_db
def test_start_class_is_idempotent(client):
    teacher = _teacher()
    cls = _class(teacher)
    client.login(username="class_teacher", password="pass")

    client.post(f"/classes/{cls.room_id}/start/")
    started_at = LabClass.objects.get(pk=cls.pk).started_at
    client.post(f"/classes/{cls.room_id}/start/")
    assert LabClass.objects.get(pk=cls.pk).started_at == started_at


@pytest.mark.django_db
def test_stop_class_ends_active_attendance(client):
    teacher = _teacher()
    cls = _class(teacher)
    cls.start()
    device = _approved("10.8.0.1")
    attendance = Attendance.objects.create(
        device=device, lab_class=cls, name="A", roll_number="1", machine_number="M1"
    )
    client.login(username="class_teacher", password="pass")

    client.post(f"/classes/{cls.room_id}/stop/")

    cls.refresh_from_db()
    assert cls.status == ClassStatus.ENDED
    attendance.refresh_from_db()
    assert attendance.left_at is not None


# ---------------------------------------------------------------------------
# Detail view
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_detail_requires_teacher(client):
    teacher = _teacher()
    cls = _class(teacher)
    response = client.get(f"/classes/{cls.room_id}/")
    assert response.status_code == 302


@pytest.mark.django_db
def test_detail_shows_joined_count_and_roster(client):
    teacher = _teacher()
    cls = _class(teacher)
    cls.start()
    d1 = _approved("10.8.1.1")
    d2 = _approved("10.8.1.2")
    Attendance.objects.create(
        device=d1, lab_class=cls, name="Alice", roll_number="1", machine_number="M1"
    )
    Attendance.objects.create(
        device=d2, lab_class=cls, name="Bob", roll_number="2", machine_number="M2"
    )
    client.login(username="class_teacher", password="pass")

    response = client.get(f"/classes/{cls.room_id}/")

    assert b"2" in response.content  # joined count
    assert b"Alice" in response.content
    assert b"Bob" in response.content
    assert b"Kick" in response.content
    assert b"Block" in response.content


# ---------------------------------------------------------------------------
# Student join — state machine
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_join_pending_class_shows_not_started(client):
    teacher = _teacher()
    cls = _class(teacher)
    response = client.get(f"/class/{cls.room_id}/")
    assert b"not started" in response.content


@pytest.mark.django_db
def test_join_ended_class_shows_ended(client):
    teacher = _teacher()
    cls = _class(teacher)
    cls.start()
    cls.end()
    response = client.get(f"/class/{cls.room_id}/")
    assert b"ended" in response.content


@pytest.mark.django_db
def test_join_unknown_device_shows_enroll_link(client):
    teacher = _teacher()
    cls = _class(teacher)
    cls.start()
    response = client.get(f"/class/{cls.room_id}/", REMOTE_ADDR="10.8.2.1")
    assert b"Enroll" in response.content


@pytest.mark.django_db
def test_join_approved_device_shows_form(client):
    teacher = _teacher()
    cls = _class(teacher)
    cls.start()
    device = _approved("10.8.2.2")
    raw = DeviceToken.issue(device, "10.8.2.2")
    client.cookies[PAT] = raw

    response = client.get(f"/class/{cls.room_id}/", REMOTE_ADDR="10.8.2.2")

    assert b"Join class" in response.content
    assert b"Name" in response.content
    assert b"Roll number" in response.content
    assert b"Machine number" in response.content


@pytest.mark.django_db
def test_join_form_is_not_prefilled(client):
    teacher = _teacher()
    cls = _class(teacher)
    cls.start()
    device = _approved("10.8.2.3")
    raw = DeviceToken.issue(device, "10.8.2.3")
    client.cookies[PAT] = raw

    response = client.get(f"/class/{cls.room_id}/", REMOTE_ADDR="10.8.2.3")

    # Django's as_p renders empty identity fields without a value attribute.
    # The CSRF hidden input carries value=, so assert the fields specifically.
    assert b'name="name"' in response.content
    assert b'name="roll_number"' in response.content
    assert b'name="machine_number"' in response.content
    assert b'value="Alice"' not in response.content


@pytest.mark.django_db
def test_join_post_creates_attendance(client):
    teacher = _teacher()
    cls = _class(teacher)
    cls.start()
    device = _approved("10.8.3.1")
    raw = DeviceToken.issue(device, "10.8.3.1")
    client.cookies[PAT] = raw

    response = client.post(
        f"/class/{cls.room_id}/",
        {"name": "Charlie", "roll_number": "42", "machine_number": "M3"},
        REMOTE_ADDR="10.8.3.1",
    )

    assert response.status_code == 302
    attendance = Attendance.objects.get()
    assert attendance.device == device
    assert attendance.lab_class == cls
    assert attendance.name == "Charlie"
    assert attendance.roll_number == "42"
    assert attendance.machine_number == "M3"
    assert attendance.left_at is None


@pytest.mark.django_db
def test_join_duplicate_post_creates_single_attendance(client):
    teacher = _teacher()
    cls = _class(teacher)
    cls.start()
    device = _approved("10.8.3.2")
    raw = DeviceToken.issue(device, "10.8.3.2")
    client.cookies[PAT] = raw

    data = {"name": "Dave", "roll_number": "7", "machine_number": "M4"}
    client.post(f"/class/{cls.room_id}/", data, REMOTE_ADDR="10.8.3.2")
    client.post(f"/class/{cls.room_id}/", data, REMOTE_ADDR="10.8.3.2")

    assert Attendance.objects.count() == 1


@pytest.mark.django_db
def test_join_post_redirects_to_get_when_class_is_not_active(client):
    teacher = _teacher()
    cls = _class(teacher)
    cls.start()
    cls.end()
    device = _approved("10.8.3.3")
    raw = DeviceToken.issue(device, "10.8.3.3")
    client.cookies[PAT] = raw

    response = client.post(
        f"/class/{cls.room_id}/",
        {"name": "Eve", "roll_number": "99", "machine_number": "M5"},
        REMOTE_ADDR="10.8.3.3",
    )

    assert response.status_code == 302
    assert Attendance.objects.count() == 0


@pytest.mark.django_db
def test_join_blocked_device_shows_blocked(client):
    teacher = _teacher()
    cls = _class(teacher)
    cls.start()
    device = _approved("10.8.4.1")
    BlockRecord.block(device, "10.8.4.1", "test")
    raw = DeviceToken.issue(device, "10.8.4.1")
    client.cookies[PAT] = raw

    response = client.get(f"/class/{cls.room_id}/", REMOTE_ADDR="10.8.4.1")

    assert b"blocked" in response.content


@pytest.mark.django_db
def test_join_blocked_device_post_does_not_create_attendance(client):
    teacher = _teacher()
    cls = _class(teacher)
    cls.start()
    device = _approved("10.8.4.2")
    BlockRecord.block(device, "10.8.4.2", "test")
    raw = DeviceToken.issue(device, "10.8.4.2")
    client.cookies[PAT] = raw

    response = client.post(
        f"/class/{cls.room_id}/",
        {"name": "F", "roll_number": "1", "machine_number": "M6"},
        REMOTE_ADDR="10.8.4.2",
    )

    assert response.status_code == 302
    assert Attendance.objects.count() == 0


@pytest.mark.django_db
def test_join_pending_device_shows_enroll_link(client):
    teacher = _teacher()
    cls = _class(teacher)
    cls.start()
    _pending("10.8.4.3")  # no PAT issued for pending devices
    response = client.get(f"/class/{cls.room_id}/", REMOTE_ADDR="10.8.4.3")
    assert b"Enroll" in response.content


# ---------------------------------------------------------------------------
# Kick
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_kick_ends_attendance(client):
    teacher = _teacher()
    cls = _class(teacher)
    cls.start()
    device = _approved("10.8.5.1")
    attendance = Attendance.objects.create(
        device=device, lab_class=cls, name="G", roll_number="3", machine_number="M7"
    )
    client.login(username="class_teacher", password="pass")

    response = client.post(f"/classes/{cls.room_id}/joined/{attendance.pk}/kick/")

    assert response.status_code == 302
    attendance.refresh_from_db()
    assert attendance.left_at is not None
    assert cls.attendance.filter(left_at__isnull=True).count() == 0  # type: ignore[attr-defined]


@pytest.mark.django_db
def test_kick_requires_teacher(client):
    teacher = _teacher()
    cls = _class(teacher)
    cls.start()
    device = _approved("10.8.5.2")
    attendance = Attendance.objects.create(
        device=device, lab_class=cls, name="H", roll_number="4", machine_number="M8"
    )
    response = client.post(f"/classes/{cls.room_id}/joined/{attendance.pk}/kick/")
    assert response.status_code == 302


# ---------------------------------------------------------------------------
# Block
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_block_blocks_device_and_ends_attendance(client):
    teacher = _teacher()
    cls = _class(teacher)
    cls.start()
    device = _approved("10.8.6.1")
    attendance = Attendance.objects.create(
        device=device, lab_class=cls, name="I", roll_number="5", machine_number="M9"
    )
    client.login(username="class_teacher", password="pass")

    response = client.post(f"/classes/{cls.room_id}/joined/{attendance.pk}/block/")

    assert response.status_code == 302
    device.refresh_from_db()
    assert device.status == DeviceStatus.BLOCKED
    attendance.refresh_from_db()
    assert attendance.left_at is not None
    assert BlockRecord.active_for(device) is not None


@pytest.mark.django_db
def test_block_requires_teacher(client):
    teacher = _teacher()
    cls = _class(teacher)
    cls.start()
    device = _approved("10.8.6.2")
    attendance = Attendance.objects.create(
        device=device, lab_class=cls, name="J", roll_number="6", machine_number="M10"
    )
    response = client.post(f"/classes/{cls.room_id}/joined/{attendance.pk}/block/")
    assert response.status_code == 302


# ---------------------------------------------------------------------------
# Delete
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_delete_class(client):
    teacher = _teacher()
    cls = _class(teacher)
    client.login(username="class_teacher", password="pass")

    client.post(f"/classes/{cls.room_id}/delete/")
    assert LabClass.objects.count() == 0


@pytest.mark.django_db
def test_delete_refuses_active_class(client):
    teacher = _teacher()
    cls = _class(teacher)
    cls.start()
    client.login(username="class_teacher", password="pass")

    client.post(f"/classes/{cls.room_id}/delete/")
    assert LabClass.objects.count() == 1


# ---------------------------------------------------------------------------
# Joined state — active attendance exists
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_joined_state_shows_you_are_in(client):
    teacher = _teacher()
    cls = _class(teacher)
    cls.start()
    device = _approved("10.8.7.1")
    raw = DeviceToken.issue(device, "10.8.7.1")
    client.cookies[PAT] = raw
    Attendance.objects.create(
        device=device, lab_class=cls, name="K", roll_number="8", machine_number="M11"
    )

    response = client.get(f"/class/{cls.room_id}/", REMOTE_ADDR="10.8.7.1")

    assert b"are in this class" in response.content
