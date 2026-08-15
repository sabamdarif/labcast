# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""
Phase 9 — attendance. Covers the attendance row of master_plan.md §17
(join, leave, duration) plus the teacher attendance view.
"""

import datetime

import pytest
from django.conf import settings
from django.utils import timezone

from accounts.models import User
from attendance.models import Attendance
from classes.models import LabClass
from devices.models import Device, DeviceRole, DeviceStatus, DeviceToken

PAT = settings.PAT_COOKIE_NAME


def _approved(ip: str) -> Device:
    return Device.objects.create(
        last_seen_ip=ip, role=DeviceRole.STUDENT, status=DeviceStatus.APPROVED
    )


def _teacher(name: str = "p9_teacher") -> User:
    return User.objects.create_user(name, password="pass", is_teacher=True)


def _class(teacher: User) -> LabClass:
    cls = LabClass.objects.create(name="Phase 9 Class", teacher=teacher)
    cls.start()
    return cls


def _attendance(
    device: Device, cls: LabClass, name: str = "A", roll: str = "1", machine: str = "M1"
) -> Attendance:
    return Attendance.objects.create(
        device=device, lab_class=cls, name=name, roll_number=roll, machine_number=machine
    )


# ---------------------------------------------------------------------------
# Duration
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_duration_is_none_while_present():
    teacher = _teacher()
    cls = _class(teacher)
    attendance = _attendance(_approved("10.8.0.1"), cls)
    assert attendance.duration is None


@pytest.mark.django_db
def test_duration_is_time_delta_after_leave():
    teacher = _teacher()
    cls = _class(teacher)
    attendance = _attendance(_approved("10.8.0.2"), cls)
    joined = timezone.now() - datetime.timedelta(minutes=10)
    Attendance.objects.filter(pk=attendance.pk).update(joined_at=joined)
    attendance.refresh_from_db()

    attendance.leave()

    assert attendance.duration is not None
    assert attendance.duration.total_seconds() == pytest.approx(600, abs=60)


# ---------------------------------------------------------------------------
# leave()
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_leave_sets_left_at():
    teacher = _teacher()
    cls = _class(teacher)
    attendance = _attendance(_approved("10.8.1.1"), cls)

    attendance.leave()

    assert attendance.left_at is not None
    assert attendance.is_present is False


@pytest.mark.django_db
def test_leave_is_idempotent():
    teacher = _teacher()
    cls = _class(teacher)
    attendance = _attendance(_approved("10.8.1.2"), cls)

    attendance.leave()
    first_left_at = attendance.left_at
    attendance.leave()

    assert attendance.left_at == first_left_at


# ---------------------------------------------------------------------------
# Student leave view
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_student_leave_marks_own_attendance(client):
    teacher = _teacher()
    cls = _class(teacher)
    device = _approved("10.8.2.1")
    raw = DeviceToken.issue(device, "10.8.2.1")
    client.cookies[PAT] = raw
    attendance = _attendance(device, cls)

    response = client.post(f"/class/{cls.room_id}/leave/", REMOTE_ADDR="10.8.2.1")

    assert response.status_code == 302
    attendance.refresh_from_db()
    assert attendance.left_at is not None


@pytest.mark.django_db
def test_student_leave_does_not_touch_other_devices(client):
    teacher = _teacher()
    cls = _class(teacher)
    device = _approved("10.8.2.2")
    other = _approved("10.8.2.3")
    raw = DeviceToken.issue(device, "10.8.2.2")
    client.cookies[PAT] = raw
    mine = _attendance(device, cls, "Mine", "2", "M2")
    theirs = _attendance(other, cls, "Theirs", "3", "M3")

    client.post(f"/class/{cls.room_id}/leave/", REMOTE_ADDR="10.8.2.2")

    mine.refresh_from_db()
    theirs.refresh_from_db()
    assert mine.left_at is not None
    assert theirs.left_at is None


@pytest.mark.django_db
def test_student_leave_is_harmless_when_not_joined(client):
    teacher = _teacher()
    cls = _class(teacher)
    device = _approved("10.8.2.4")
    raw = DeviceToken.issue(device, "10.8.2.4")
    client.cookies[PAT] = raw

    response = client.post(f"/class/{cls.room_id}/leave/", REMOTE_ADDR="10.8.2.4")

    assert response.status_code == 302
    assert Attendance.objects.count() == 0


# ---------------------------------------------------------------------------
# Teacher attendance view
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_attendance_view_requires_teacher(client):
    teacher = _teacher()
    cls = _class(teacher)
    response = client.get(f"/classes/{cls.room_id}/attendance/")
    assert response.status_code == 302


@pytest.mark.django_db
def test_attendance_view_shows_records_and_duration(client):
    teacher = _teacher()
    cls = _class(teacher)
    left = _attendance(_approved("10.8.3.1"), cls, "Left", "4", "M4")
    left.leave()
    _attendance(_approved("10.8.3.2"), cls, "Present", "5", "M5")
    client.login(username="p9_teacher", password="pass")

    response = client.get(f"/classes/{cls.room_id}/attendance/")

    assert response.status_code == 200
    assert b"Left" in response.content
    assert b"Present" in response.content
    assert b"1 present" in response.content
    assert b"2 total" in response.content


@pytest.mark.django_db
def test_attendance_view_404_for_other_teachers_class(client):
    _teacher()
    other = _teacher("p9_other")
    cls = _class(other)
    client.login(username="p9_teacher", password="pass")

    response = client.get(f"/classes/{cls.room_id}/attendance/")

    assert response.status_code == 404
