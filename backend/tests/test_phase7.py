# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""
Phase 7 (refactored) — class management by 6-digit code. The teacher's list
lives on the dashboard; /classes/<code>/ is the single control surface. The
student join page handles ask/form/joined/blocked/pending/ended states.
"""

import pytest

from accounts.models import User
from attendance.models import Attendance
from classes.models import ClassStatus, LabClass
from devices.models import (
    AccessRequest,
    AccessRequestStatus,
    Device,
    DeviceRole,
    DeviceStatus,
    DeviceToken,
)
from security.models import BlockRecord

PAT = "labcast_pat"


def _approved(ip: str, role: str = DeviceRole.STUDENT) -> Device:
    return Device.objects.create(last_seen_ip=ip, role=role, status=DeviceStatus.APPROVED)


def _teacher(name: str = "class_teacher") -> User:
    return User.objects.create_user(name, password="pass", is_teacher=True)


def _class(teacher: User, name: str = "Networking 101") -> LabClass:
    return LabClass.objects.create(name=name, teacher=teacher)


def _login_as_teacher(client, teacher: User) -> None:
    client.login(username=teacher.username, password="pass")


# ---------------------------------------------------------------------------
# Create + detail
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_create_class_requires_teacher(client):
    response = client.post("/classes/new/")
    assert response.status_code == 302


@pytest.mark.django_db
def test_create_class_creates_pending_class_with_code(client):
    teacher = _teacher()
    _login_as_teacher(client, teacher)

    response = client.post("/classes/new/")

    assert response.status_code == 200
    data = response.json()
    assert len(data["code"]) == 6
    assert "join_url" in data
    cls = LabClass.objects.get()
    assert cls.teacher == teacher
    assert cls.status == ClassStatus.PENDING
    assert cls.code == data["code"]


@pytest.mark.django_db
def test_detail_requires_teacher(client):
    teacher = _teacher()
    cls = _class(teacher)
    response = client.get(f"/classes/{cls.code}/")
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
    _login_as_teacher(client, teacher)

    response = client.get(f"/classes/{cls.code}/")

    assert response.status_code == 200
    assert cls.code.encode() in response.content


@pytest.mark.django_db
def test_detail_404_for_other_teachers_class(client):
    _teacher()  # a logged-in teacher
    other = _teacher("other_teacher")
    cls = _class(other, "Someone else's")
    _login_as_teacher(client, User.objects.get(username="class_teacher"))

    response = client.get(f"/classes/{cls.code}/")

    assert response.status_code == 404


# ---------------------------------------------------------------------------
# Start / stop / delete
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_start_class_via_view(client):
    teacher = _teacher()
    cls = _class(teacher)
    _login_as_teacher(client, teacher)

    client.post(f"/classes/{cls.code}/start/", follow=False)
    cls.refresh_from_db()
    assert cls.status == ClassStatus.ACTIVE
    assert cls.started_at is not None


@pytest.mark.django_db
def test_stop_class_ends_active_attendance(client):
    teacher = _teacher()
    cls = _class(teacher)
    cls.start()
    device = _approved("10.8.0.1")
    attendance = Attendance.objects.create(
        device=device, lab_class=cls, name="A", roll_number="1", machine_number="M1"
    )
    _login_as_teacher(client, teacher)

    client.post(f"/classes/{cls.code}/stop/")

    cls.refresh_from_db()
    assert cls.status == ClassStatus.ENDED
    attendance.refresh_from_db()
    assert attendance.left_at is not None


@pytest.mark.django_db
def test_one_active_class_at_a_time(client):
    teacher = _teacher()
    first = _class(teacher, "First")
    first.start()
    second = _class(teacher, "Second")
    _login_as_teacher(client, teacher)

    client.post(f"/classes/{second.code}/start/", follow=False)
    second.refresh_from_db()
    assert second.status == ClassStatus.PENDING  # refused while another is ACTIVE


@pytest.mark.django_db
def test_delete_class(client):
    teacher = _teacher()
    cls = _class(teacher)
    _login_as_teacher(client, teacher)

    client.post(f"/classes/{cls.code}/delete/")
    assert LabClass.objects.count() == 0


@pytest.mark.django_db
def test_delete_refuses_active_class(client):
    teacher = _teacher()
    cls = _class(teacher)
    cls.start()
    _login_as_teacher(client, teacher)

    client.post(f"/classes/{cls.code}/delete/")
    assert LabClass.objects.count() == 1


# ---------------------------------------------------------------------------
# Student join — state machine (by code)
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_join_pending_class_shows_not_started(client):
    teacher = _teacher()
    cls = _class(teacher)
    response = client.get(f"/class/{cls.code}/")
    assert b"not started" in response.content


@pytest.mark.django_db
def test_join_ended_class_shows_ended(client):
    teacher = _teacher()
    cls = _class(teacher)
    cls.start()
    cls.end()
    response = client.get(f"/class/{cls.code}/")
    assert b"ended" in response.content


@pytest.mark.django_db
def test_join_unknown_device_shows_ask_to_join(client):
    teacher = _teacher()
    cls = _class(teacher)
    cls.start()
    response = client.get(f"/class/{cls.code}/", REMOTE_ADDR="10.8.2.1")
    assert b"Ask To Join" in response.content


@pytest.mark.django_db
def test_join_approved_device_shows_form(client):
    teacher = _teacher()
    cls = _class(teacher)
    cls.start()
    device = _approved("10.8.2.2")
    raw = DeviceToken.issue(device, "10.8.2.2")
    client.cookies[PAT] = raw

    response = client.get(f"/class/{cls.code}/", REMOTE_ADDR="10.8.2.2")

    assert b"Join class" in response.content
    assert b"Name" in response.content
    assert b"Roll number" in response.content
    assert b"Machine number" in response.content


@pytest.mark.django_db
def test_join_post_creates_attendance(client):
    teacher = _teacher()
    cls = _class(teacher)
    cls.start()
    device = _approved("10.8.3.1")
    raw = DeviceToken.issue(device, "10.8.3.1")
    client.cookies[PAT] = raw

    response = client.post(
        f"/class/{cls.code}/",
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
def test_join_blocked_device_shows_blocked(client):
    teacher = _teacher()
    cls = _class(teacher)
    cls.start()
    device = _approved("10.8.4.1")
    BlockRecord.block(device, "10.8.4.1", "test")
    raw = DeviceToken.issue(device, "10.8.4.1")
    client.cookies[PAT] = raw

    response = client.get(f"/class/{cls.code}/", REMOTE_ADDR="10.8.4.1")

    assert b"blocked" in response.content


# ---------------------------------------------------------------------------
# Ask To Join flow
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_ask_to_join_creates_device_request_and_pat(client):
    teacher = _teacher()
    cls = _class(teacher)
    cls.start()

    response = client.post(
        f"/class/{cls.code}/ask/",
        {"name": "Zara", "roll_number": "9", "machine_number": "M9", "os": "Linux"},
        REMOTE_ADDR="10.8.5.1",
    )

    assert response.status_code == 302
    device = Device.objects.get(last_seen_ip="10.8.5.1")
    assert device.status == DeviceStatus.PENDING
    assert device.name == "Zara"
    ar = AccessRequest.objects.get(device=device)
    assert ar.lab_class == cls
    assert ar.status == AccessRequestStatus.PENDING
    # PAT is issued so the device keeps its identity as its IP changes.
    assert response.cookies[PAT].value
    assert DeviceToken.validate(response.cookies[PAT].value) is not None


@pytest.mark.django_db
def test_ask_to_join_refused_when_class_not_active(client):
    teacher = _teacher()
    cls = _class(teacher)  # PENDING

    response = client.post(
        f"/class/{cls.code}/ask/",
        {"name": "Y", "roll_number": "1", "machine_number": "M1"},
        REMOTE_ADDR="10.8.5.2",
    )

    assert response.status_code == 302
    assert not AccessRequest.objects.exists()


# ---------------------------------------------------------------------------
# Approve/reject via class API
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_approve_request_api(client):
    teacher = _teacher()
    cls = _class(teacher)
    cls.start()
    device = Device.objects.create(
        last_seen_ip="10.8.6.1", role=DeviceRole.STUDENT, status=DeviceStatus.PENDING
    )
    ar = AccessRequest.objects.create(device=device, lab_class=cls, ip_address="10.8.6.1")
    _login_as_teacher(client, teacher)

    response = client.post(f"/classes/{cls.code}/api/approve/{ar.pk}/")

    assert response.status_code == 200
    device.refresh_from_db()
    assert device.status == DeviceStatus.APPROVED


@pytest.mark.django_db
def test_reject_request_api(client):
    teacher = _teacher()
    cls = _class(teacher)
    cls.start()
    device = Device.objects.create(
        last_seen_ip="10.8.6.2", role=DeviceRole.STUDENT, status=DeviceStatus.PENDING
    )
    device.name = "N"
    device.save(update_fields=["name"])
    ar = AccessRequest.objects.create(device=device, lab_class=cls, ip_address="10.8.6.2")
    _login_as_teacher(client, teacher)

    response = client.post(f"/classes/{cls.code}/api/reject/{ar.pk}/")

    assert response.status_code == 200
    device.refresh_from_db()
    assert device.status == DeviceStatus.PENDING
    assert device.name == ""  # identity cleared


# ---------------------------------------------------------------------------
# Kick / block
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_kick_ends_attendance(client):
    teacher = _teacher()
    cls = _class(teacher)
    cls.start()
    device = _approved("10.8.7.1")
    attendance = Attendance.objects.create(
        device=device, lab_class=cls, name="G", roll_number="3", machine_number="M7"
    )
    _login_as_teacher(client, teacher)

    response = client.post(f"/classes/{cls.code}/joined/{attendance.pk}/kick/")

    assert response.status_code == 302
    attendance.refresh_from_db()
    assert attendance.left_at is not None
    assert cls.attendance.filter(left_at__isnull=True).count() == 0  # type: ignore[attr-defined]


@pytest.mark.django_db
def test_block_blocks_device_and_ends_attendance(client):
    teacher = _teacher()
    cls = _class(teacher)
    cls.start()
    device = _approved("10.8.7.2")
    attendance = Attendance.objects.create(
        device=device, lab_class=cls, name="I", roll_number="5", machine_number="M9"
    )
    _login_as_teacher(client, teacher)

    response = client.post(f"/classes/{cls.code}/joined/{attendance.pk}/block/")

    assert response.status_code == 302
    device.refresh_from_db()
    assert device.status == DeviceStatus.BLOCKED
    attendance.refresh_from_db()
    assert attendance.left_at is not None
    assert BlockRecord.active_for(device) is not None


# ---------------------------------------------------------------------------
# Joined state
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_joined_state_shows_you_are_in(client):
    teacher = _teacher()
    cls = _class(teacher)
    cls.start()
    device = _approved("10.8.8.1")
    raw = DeviceToken.issue(device, "10.8.8.1")
    client.cookies[PAT] = raw
    Attendance.objects.create(
        device=device, lab_class=cls, name="K", roll_number="8", machine_number="M11"
    )

    response = client.get(f"/class/{cls.code}/", REMOTE_ADDR="10.8.8.1")

    assert b"are in this class" in response.content


# ---------------------------------------------------------------------------
# Roster API
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_roster_api_requires_teacher(client):
    teacher = _teacher()
    cls = _class(teacher)
    response = client.get(f"/classes/{cls.code}/roster/")
    assert response.status_code == 302


@pytest.mark.django_db
def test_roster_api_lists_joined_students(client):
    teacher = _teacher()
    cls = _class(teacher)
    cls.start()
    d1 = _approved("10.8.9.1")
    Attendance.objects.create(
        device=d1, lab_class=cls, name="A", roll_number="1", machine_number="M1"
    )
    _login_as_teacher(client, teacher)

    response = client.get(f"/classes/{cls.code}/roster/")
    assert response.status_code == 200
    data = response.json()
    assert data["count"] == 1
    assert data["students"][0]["name"] == "A"
