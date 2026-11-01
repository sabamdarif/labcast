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
from classes.models import Batch, BatchStudent, LabClass


def _teacher(name: str = "p9_teacher") -> User:
    return User.objects.create_user(name, password="pass", is_teacher=True)


def _class(teacher: User) -> LabClass:
    batch = Batch.objects.create(teacher=teacher, name="2025-29")
    cls = LabClass.objects.create(name="Phase 9 Class", teacher=teacher, batch=batch)
    cls.start()
    return cls


def _student(cls: LabClass, roll: str = "1", name: str = "A") -> BatchStudent:
    return BatchStudent.objects.create(batch=cls.batch, roll_number=roll, name=name)


def _attendance(
    cls: LabClass, name: str = "A", roll: str = "1", machine: str = "M1"
) -> Attendance:
    student = _student(cls, roll=roll, name=name)
    return Attendance.objects.create(
        student=student, lab_class=cls, name=name, roll_number=roll, machine_number=machine
    )


# ---------------------------------------------------------------------------
# Duration
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_duration_is_none_while_present():
    teacher = _teacher()
    cls = _class(teacher)
    attendance = _attendance(cls)
    assert attendance.duration is None
    cls.delete()
    teacher.delete()


@pytest.mark.django_db
def test_duration_is_time_delta_after_leave():
    teacher = _teacher()
    cls = _class(teacher)
    attendance = _attendance(cls)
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
    attendance = _attendance(cls)

    attendance.leave()

    assert attendance.left_at is not None
    assert attendance.is_present is False
    cls.delete()
    teacher.delete()


@pytest.mark.django_db
def test_leave_is_idempotent():
    teacher = _teacher()
    cls = _class(teacher)
    attendance = _attendance(cls)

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
    student = _student(cls, roll="7")
    client.post(f"/{cls.code}/", {"roll_number": "7"})
    attendance = Attendance.objects.get(lab_class=cls, student=student)

    response = client.post(f"/class/{cls.code}/leave/")

    assert response.status_code == 302
    attendance.refresh_from_db()
    assert attendance.left_at is not None


@pytest.mark.django_db
def test_student_leave_does_not_touch_other_students(client):
    teacher = _teacher()
    cls = _class(teacher)
    mine_student = _student(cls, roll="2", name="Mine")
    theirs_student = _student(cls, roll="3", name="Theirs")
    client.post(f"/{cls.code}/", {"roll_number": "2"})
    mine = Attendance.objects.get(lab_class=cls, student=mine_student)
    theirs = Attendance.objects.create(
        student=theirs_student, lab_class=cls, name="Theirs", roll_number="3"
    )

    client.post(f"/class/{cls.code}/leave/")

    mine.refresh_from_db()
    theirs.refresh_from_db()
    assert mine.left_at is not None
    assert theirs.left_at is None


@pytest.mark.django_db
def test_student_leave_is_harmless_when_not_joined(client):
    teacher = _teacher()
    cls = _class(teacher)

    response = client.post(f"/class/{cls.code}/leave/")

    assert response.status_code == 302
    assert Attendance.objects.count() == 0


# ---------------------------------------------------------------------------
# Teacher roster API (live attendance)
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_roster_api_shows_present_only(client):
    teacher = _teacher()
    cls = _class(teacher)
    _attendance(cls, "Present", "4", "M4")
    left = _attendance(cls, "Left", "5", "M5")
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
