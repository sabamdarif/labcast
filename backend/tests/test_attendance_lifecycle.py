# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Tests for student attendance lifecycle, leave beacons, and away history tracking."""

from datetime import timedelta
from unittest.mock import patch

import pytest
from django.test import Client
from django.utils import timezone

from accounts.models import User
from attendance.models import Attendance
from classes.models import Batch, BatchStudent, LabClass
from classes.views import format_away_duration
from exams.models import Exam, ExamParticipant, ExamStatus, ParticipantStatus
from tests.conftest import student_join


def _teacher():
    return User.objects.create_user(
        username="life_teacher",
        password="pass",
        is_teacher=True,
    )


def _batch(teacher):
    return Batch.objects.create(name="Batch Lifecycle", teacher=teacher)


def _student(batch, roll="101", name="Alice"):
    return BatchStudent.objects.create(batch=batch, roll_number=roll, name=name)


def _class(teacher, batch):
    return LabClass.objects.create(name="Networking Lab", teacher=teacher, batch=batch)


@pytest.mark.django_db
def test_student_leave_beacon_and_rejoin(client: Client):
    teacher = _teacher()
    batch = _batch(teacher)
    cls = _class(teacher, batch)
    cls.start()
    student = _student(batch, "101", "Alice")

    # Join via JoinByCodeView
    res = student_join(client, cls, "101")
    assert res.status_code == 200
    attendance = Attendance.objects.get(lab_class=cls, student=student)
    assert attendance.left_at is None
    assert attendance.total_away_seconds == 0

    session = client.session
    join_token = session["labcast_student"]["join_token"]
    assert join_token

    # Send beacon with valid token
    beacon_res = client.post(
        f"/classes/{cls.code}/beacon/leave/",
        {"join_token": join_token},
    )
    assert beacon_res.status_code == 204
    attendance.refresh_from_db()
    assert attendance.left_at is not None

    # Simulate 30 seconds away
    past_leave = timezone.now() - timedelta(seconds=30)
    Attendance.objects.filter(pk=attendance.pk).update(left_at=past_leave)
    attendance.refresh_from_db()

    # Rejoin via ClassJoinView GET
    join_page = client.get(f"/{cls.code}/")
    assert join_page.status_code == 200
    attendance.refresh_from_db()
    assert attendance.left_at is None
    assert attendance.total_away_seconds >= 30
    assert attendance.leave_count == 1
    assert len(attendance.leave_history) == 1
    assert attendance.leave_history[0]["duration_seconds"] >= 30


@pytest.mark.django_db
def test_beacon_rejects_mismatched_token(client: Client):
    teacher = _teacher()
    batch = _batch(teacher)
    cls = _class(teacher, batch)
    cls.start()
    student = _student(batch, "102", "Bob")

    student_join(client, cls, "102")
    attendance = Attendance.objects.get(lab_class=cls, student=student)

    # Beacon with bad token does not mark left
    res = client.post(
        f"/classes/{cls.code}/beacon/leave/",
        {"join_token": "stale-or-wrong-token"},
    )
    assert res.status_code == 204
    attendance.refresh_from_db()
    assert attendance.left_at is None


@pytest.mark.django_db
def test_roster_left_and_rejoined_indicators(client: Client):
    teacher = _teacher()
    batch = _batch(teacher)
    cls = _class(teacher, batch)
    cls.start()

    s1 = _student(batch, "201", "Alice")
    s2 = _student(batch, "202", "Bob")
    s3 = _student(batch, "203", "Charlie")

    Attendance.objects.create(
        student=s1, lab_class=cls, name=s1.name, roll_number=s1.roll_number
    )
    Attendance.objects.create(
        student=s2,
        lab_class=cls,
        name=s2.name,
        roll_number=s2.roll_number,
        left_at=timezone.now() - timedelta(seconds=20),
    )
    Attendance.objects.create(
        student=s3,
        lab_class=cls,
        name=s3.name,
        roll_number=s3.roll_number,
        left_at=None,
        total_away_seconds=45,
        leave_count=1,
    )

    client.force_login(teacher)

    roster_res = client.get(f"/classes/{cls.code}/roster/")
    assert roster_res.status_code == 200
    data = roster_res.json()
    student_map = {s["roll_number"]: s for s in data["students"]}

    assert student_map["201"]["is_left"] is False
    assert student_map["201"]["is_rejoined"] is False

    assert student_map["202"]["is_left"] is True
    assert student_map["202"]["is_rejoined"] is False
    assert student_map["202"]["away_display"] != ""

    assert student_map["203"]["is_left"] is False
    assert student_map["203"]["is_rejoined"] is True
    assert student_map["203"]["away_display"] == "45s"

    detail_res = client.get(f"/classes/{cls.code}/")
    assert detail_res.status_code == 200
    content = detail_res.content.decode("utf-8")

    assert "student-name-cell" in content
    assert "badge-danger" in content
    assert "Left" in content
    assert "badge-warning" in content
    assert "Rejoined" in content


@pytest.mark.django_db
def test_rejoin_deduplication_constraint():
    teacher = _teacher()
    batch = _batch(teacher)
    cls = _class(teacher, batch)
    student = _student(batch, "103", "Charlie")

    att1 = Attendance.objects.create(
        student=student,
        lab_class=cls,
        name=student.name,
        roll_number=student.roll_number,
    )
    assert att1.pk is not None

    # Attempting to create duplicate row violates unique constraint
    with pytest.raises(Exception):
        Attendance.objects.create(
            student=student,
            lab_class=cls,
            name=student.name,
            roll_number=student.roll_number,
        )


@pytest.mark.django_db
def test_class_stop_bulk_updates_and_deletes_room(client: Client):
    teacher = _teacher()
    batch = _batch(teacher)
    cls = _class(teacher, batch)
    cls.start()
    s1 = _student(batch, "104", "Dave")
    s2 = _student(batch, "105", "Eve")

    att1 = Attendance.objects.create(
        student=s1, lab_class=cls, name=s1.name, roll_number=s1.roll_number
    )
    att2 = Attendance.objects.create(
        student=s2, lab_class=cls, name=s2.name, roll_number=s2.roll_number
    )

    client.force_login(teacher)
    with patch("classes.views.delete_room") as mock_delete_room:
        res = client.post(f"/classes/{cls.code}/stop/")
        assert res.status_code == 302
        mock_delete_room.assert_called_once_with(str(cls.room_id))

    att1.refresh_from_db()
    att2.refresh_from_db()
    assert att1.left_at is not None
    assert att2.left_at is not None


@pytest.mark.django_db
def test_exam_beacon_and_rejoin_tracking(client: Client):
    teacher = _teacher()
    batch = _batch(teacher)
    student = _student(batch, "106", "Frank")
    exam = Exam.objects.create(
        teacher=teacher,
        batch=batch,
        title="Midterm",
        status=ExamStatus.ACTIVE,
    )

    participant, _ = ExamParticipant.objects.get_or_create(
        exam=exam,
        student=student,
        defaults={"name": student.name, "roll_number": student.roll_number},
    )

    student_join(client, exam, participant.roll_number)

    # Access workspace to initialize join_token
    res = client.get(f"/exam/{exam.code}/")
    assert res.status_code == 200

    session = client.session
    token = session["labcast_exam"]["join_token"]
    assert token

    # Send beacon
    beacon_res = client.post(
        f"/exam/{exam.code}/beacon/leave/",
        {"join_token": token},
    )
    assert beacon_res.status_code == 204
    participant.refresh_from_db()
    assert participant.left_at is not None

    # Simulate 40 seconds away
    past_leave = timezone.now() - timedelta(seconds=40)
    ExamParticipant.objects.filter(pk=participant.pk).update(left_at=past_leave)
    participant.refresh_from_db()

    # Rejoin workspace
    client.get(f"/exam/{exam.code}/")
    participant.refresh_from_db()
    assert participant.left_at is None
    assert participant.total_away_seconds >= 40
    assert participant.leave_count == 1
    assert len(participant.leave_history) == 1


@pytest.mark.django_db
def test_exam_export_csv_includes_away_time(client: Client):
    teacher = _teacher()
    batch = _batch(teacher)
    student = _student(batch, "107", "Grace")
    exam = Exam.objects.create(
        teacher=teacher,
        batch=batch,
        title="Final Exam",
        status=ExamStatus.ENDED,
    )

    ExamParticipant.objects.create(
        exam=exam,
        student=student,
        name=student.name,
        roll_number=student.roll_number,
        total_away_seconds=125,
        status=ParticipantStatus.SUBMITTED,
    )

    client.force_login(teacher)
    res = client.get(f"/dashboard/exams/{exam.pk}/export/")
    assert res.status_code == 200
    content = res.content.decode("utf-8")
    assert "Away Time" in content
    assert "2m 5s" in content


def test_format_away_duration():
    assert format_away_duration(0) == "0s"
    assert format_away_duration(45) == "45s"
    assert format_away_duration(60) == "1m"
    assert format_away_duration(75) == "1m 15s"
    assert format_away_duration(240) == "4m"
    assert format_away_duration(252) == "4m 12s"
    assert format_away_duration(3600) == "1h"
    assert format_away_duration(3605) == "1h 0m 5s"
    assert format_away_duration(3660) == "1h 1m"
    assert format_away_duration(3672) == "1h 1m 12s"
    # 709 minutes and 18 seconds (11h 49m 18s)
    assert format_away_duration(709 * 60 + 18) == "11h 49m 18s"

