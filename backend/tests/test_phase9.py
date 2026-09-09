# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""
Phase 9 (refactored) — attendance. Model duration/leave, the student leave view,
and the teacher roster API (which doubles as the live attendance list).
"""

import datetime

import pytest
from django.utils import timezone

from accounts.models import User
from attendance.models import Attendance
from classes.models import LabClass
from devices.models import Device, DeviceRole, DeviceStatus, DeviceToken

PAT = "labcast_pat"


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
    cls.delete()
    teacher.delete()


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
    cls.delete()
    teacher.delete()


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
    cls.delete()
    teacher.delete()


@pytest.mark.django_db
def test_leave_is_idempotent():
    teacher = _teacher()
    cls = _class(teacher)
    attendance = _attendance(_approved("10.8.1.2"), cls)

    attendance.leave()
    first_left_at = attendance.left_at
    attendance.leave()

    assert attendance.left_at == first_left_at
    cls.delete()
    teacher.delete()


# ---------------------------------------------------------------------------
# Student leave view (by code)
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_student_leave_marks_own_attendance(client):
    teacher = _teacher()
    cls = _class(teacher)
    device = _approved("10.8.2.1")
    raw = DeviceToken.issue(device, "10.8.2.1")
    client.cookies[PAT] = raw
    attendance = _attendance(device, cls)

    response = client.post(f"/class/{cls.code}/leave/", REMOTE_ADDR="10.8.2.1")

    assert response.status_code == 302
    attendance.refresh_from_db()
    assert attendance.left_at is not None
    cls.delete()
    teacher.delete()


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

    client.post(f"/class/{cls.code}/leave/", REMOTE_ADDR="10.8.2.2")

    mine.refresh_from_db()
    theirs.refresh_from_db()
    assert mine.left_at is not None
    assert theirs.left_at is None
    cls.delete()
    teacher.delete()


@pytest.mark.django_db
def test_student_leave_is_harmless_when_not_joined(client):
    teacher = _teacher()
    cls = _class(teacher)
    device = _approved("10.8.2.4")
    raw = DeviceToken.issue(device, "10.8.2.4")
    client.cookies[PAT] = raw

    response = client.post(f"/class/{cls.code}/leave/", REMOTE_ADDR="10.8.2.4")

    assert response.status_code == 302
    assert Attendance.objects.count() == 0
    cls.delete()
    teacher.delete()


# ---------------------------------------------------------------------------
# Teacher roster API (live attendance)
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_roster_api_shows_present_only(client):
    teacher = _teacher()
    cls = _class(teacher)
    present = _approved("10.8.3.1")
    _attendance(present, cls, "Present", "4", "M4")
    left_device = _approved("10.8.3.2")
    left = _attendance(left_device, cls, "Left", "5", "M5")
    left.leave()
    client.login(username="p9_teacher", password="pass")

    response = client.get(f"/classes/{cls.code}/roster/")

    assert response.status_code == 200
    data = response.json()
    names = [s["name"] for s in data["students"]]
    assert names == ["Present"]
    assert data["count"] == 1
    cls.delete()
    teacher.delete()


@pytest.mark.django_db
def test_roster_api_404_for_other_teachers_class(client):
    _teacher()  # p9_teacher exists
    other = _teacher("p9_other")
    cls = _class(other)
    client.login(username="p9_teacher", password="pass")

    response = client.get(f"/classes/{cls.code}/roster/")

    assert response.status_code == 404
    cls.delete()
    other.delete()
