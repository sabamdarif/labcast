# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""
Class lifecycle and the student join flow.

Students are identified by the Django session, not a device: they enter the
class code plus a roll number that must exist on the class's batch roster.
"""

import pytest
from django.test import Client

from accounts.models import User
from attendance.models import Attendance
from classes.models import Batch, BatchStudent, ClassStatus, LabClass
from security.models import BannedRoll


def _teacher(name: str = "class_teacher") -> User:
    return User.objects.create_user(name, password="pass", is_teacher=True)


def _batch(teacher: User, name: str = "2025-29") -> Batch:
    return Batch.objects.create(teacher=teacher, name=name)


def _class(teacher: User, batch: Batch | None = None, name: str = "Networking 101") -> LabClass:
    batch = batch or _batch(teacher)
    return LabClass.objects.create(name=name, teacher=teacher, batch=batch)


def _student(batch: Batch, roll: str = "21CS014", name: str = "Saba Khan") -> BatchStudent:
    return BatchStudent.objects.create(batch=batch, roll_number=roll, name=name)


def _login_as_teacher(client, teacher: User) -> None:
    client.login(username=teacher.username, password="pass")


# ---------------------------------------------------------------------------
# Detail
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_detail_requires_teacher(client):
    teacher = _teacher()
    cls = _class(teacher)
    response = client.get(f"/classes/{cls.code}/")
    assert response.status_code == 302


@pytest.mark.django_db
def test_detail_shows_roster_and_counts(client):
    teacher = _teacher()
    batch = _batch(teacher)
    cls = _class(teacher, batch)
    student = _student(batch)
    Attendance.objects.create(
        student=student, lab_class=cls, name=student.name, roll_number=student.roll_number
    )
    _login_as_teacher(client, teacher)

    response = client.get(f"/classes/{cls.code}/")

    assert response.status_code == 200
    assert response.context["joined_count"] == 1
    assert response.context["total_students"] == 1


@pytest.mark.django_db
def test_detail_404_for_other_teachers_class(client):
    owner = _teacher("owner")
    intruder = _teacher("intruder")
    cls = _class(owner)
    _login_as_teacher(client, intruder)

    response = client.get(f"/classes/{cls.code}/")
    assert response.status_code == 404


# ---------------------------------------------------------------------------
# Lifecycle
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_start_class_via_view(client):
    teacher = _teacher()
    cls = _class(teacher)
    _login_as_teacher(client, teacher)

    response = client.post(f"/classes/{cls.code}/start/")

    assert response.status_code == 302
    cls.refresh_from_db()
    assert cls.status == ClassStatus.ACTIVE


@pytest.mark.django_db
def test_stop_class_ends_active_attendance(client):
    teacher = _teacher()
    batch = _batch(teacher)
    cls = _class(teacher, batch)
    cls.start()
    student = _student(batch)
    attendance = Attendance.objects.create(
        student=student, lab_class=cls, name=student.name, roll_number=student.roll_number
    )
    _login_as_teacher(client, teacher)

    response = client.post(f"/classes/{cls.code}/stop/")

    assert response.status_code == 302
    cls.refresh_from_db()
    attendance.refresh_from_db()
    assert cls.status == ClassStatus.ENDED
    assert attendance.left_at is not None


@pytest.mark.django_db
def test_one_active_class_at_a_time(client):
    teacher = _teacher()
    batch = _batch(teacher)
    first = _class(teacher, batch, name="First")
    second = _class(teacher, batch, name="Second")
    first.start()
    _login_as_teacher(client, teacher)

    client.post(f"/classes/{second.code}/start/")

    second.refresh_from_db()
    assert second.status == ClassStatus.PENDING


@pytest.mark.django_db
def test_delete_class(client):
    teacher = _teacher()
    cls = _class(teacher)
    _login_as_teacher(client, teacher)

    client.post(f"/classes/{cls.code}/delete/")

    assert not LabClass.objects.filter(pk=cls.pk).exists()


@pytest.mark.django_db
def test_delete_class_with_next_redirects_to_next(client):
    teacher = _teacher()
    cls = _class(teacher)
    _login_as_teacher(client, teacher)

    response = client.post(f"/classes/{cls.code}/delete/", {"next": "/dashboard/"})
    assert response.status_code == 302
    assert response.url == "/dashboard/"
    assert not LabClass.objects.filter(pk=cls.pk).exists()


@pytest.mark.django_db
def test_delete_refuses_active_class(client):
    teacher = _teacher()
    cls = _class(teacher)
    cls.start()
    _login_as_teacher(client, teacher)

    client.post(f"/classes/{cls.code}/delete/")

    assert LabClass.objects.filter(pk=cls.pk).exists()


@pytest.mark.django_db
def test_dashboard_shows_delete_button_for_non_active_classes(client):
    teacher = _teacher()
    batch = _batch(teacher)
    pending_cls = _class(teacher, batch, name="Pending Class")
    active_cls = _class(teacher, batch, name="Active Class")
    active_cls.start()
    ended_cls = _class(teacher, batch, name="Ended Class")
    ended_cls.start()
    ended_cls.end()

    _login_as_teacher(client, teacher)
    response = client.get("/dashboard/")
    assert response.status_code == 200
    content = response.content.decode()

    assert f'/classes/{pending_cls.code}/delete/' in content
    assert f'/classes/{ended_cls.code}/delete/' in content
    assert f'/classes/{active_cls.code}/delete/' not in content


# ---------------------------------------------------------------------------
# Student join states
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_join_pending_class_shows_not_started(client):
    teacher = _teacher()
    cls = _class(teacher)
    response = client.get(f"/{cls.code}/")
    assert response.status_code == 200
    assert response.context["state"] == "pending"


@pytest.mark.django_db
def test_join_ended_class_shows_ended(client):
    teacher = _teacher()
    cls = _class(teacher)
    cls.start()
    cls.end()
    response = client.get(f"/{cls.code}/")
    assert response.context["state"] == "ended"


@pytest.mark.django_db
def test_join_active_class_asks_for_roll_number(client):
    teacher = _teacher()
    cls = _class(teacher)
    cls.start()
    response = client.get(f"/{cls.code}/")
    assert response.status_code == 302
    assert response["Location"] == f"/accounts/login/?role=student&code={cls.code}"


@pytest.mark.django_db
def test_join_with_valid_roll_creates_attendance_and_session(client):
    teacher = _teacher()
    batch = _batch(teacher)
    cls = _class(teacher, batch)
    cls.start()
    student = _student(batch, roll="21CS014")

    response = client.post(f"/{cls.code}/", {"roll_number": "21CS014"}, follow=True)

    assert response.status_code == 200
    attendance = Attendance.objects.get(lab_class=cls, student=student)
    assert attendance.name == "Saba Khan"  # read from the roster, never typed
    assert attendance.left_at is None
    assert client.session["labcast_student"]["attendance_id"] == attendance.pk


@pytest.mark.django_db
def test_join_with_unknown_roll_is_refused(client):
    teacher = _teacher()
    batch = _batch(teacher)
    cls = _class(teacher, batch)
    cls.start()
    _student(batch, roll="21CS014")

    response = client.post(f"/{cls.code}/", {"roll_number": "99XX999"}, follow=True)

    assert not Attendance.objects.filter(lab_class=cls).exists()
    messages = [str(m) for m in response.context["messages"]]
    assert any("not on the list" in m for m in messages)


@pytest.mark.django_db
def test_join_with_roll_from_another_batch_is_refused(client):
    teacher = _teacher()
    mine = _batch(teacher, "2025-29")
    other = _batch(teacher, "2024-27")
    cls = _class(teacher, mine)
    cls.start()
    _student(other, roll="21CS014")  # exists, but on a different cohort

    client.post(f"/{cls.code}/", {"roll_number": "21CS014"}, follow=True)

    assert not Attendance.objects.filter(lab_class=cls).exists()


@pytest.mark.django_db
def test_banned_roll_is_refused(client):
    teacher = _teacher()
    batch = _batch(teacher)
    cls = _class(teacher, batch)
    cls.start()
    _student(batch, roll="21CS014")
    BannedRoll.ban(batch, "21CS014", reason="test", created_by=teacher)

    response = client.post(f"/{cls.code}/", {"roll_number": "21CS014"}, follow=True)

    assert not Attendance.objects.filter(lab_class=cls).exists()
    messages = [str(m) for m in response.context["messages"]]
    assert any("banned" in m for m in messages)


@pytest.mark.django_db
def test_joined_state_renders_broadcast(client):
    teacher = _teacher()
    batch = _batch(teacher)
    cls = _class(teacher, batch)
    cls.start()
    _student(batch, roll="21CS014")

    client.post(f"/{cls.code}/", {"roll_number": "21CS014"})
    response = client.get(f"/{cls.code}/")

    assert response.context["state"] == "joined"
    assert response.context["student"].roll_number == "21CS014"
    assert "LIVEKIT_TOKEN" in response.content.decode() or response.context["livekit_token"]


@pytest.mark.django_db
def test_leave_ends_attendance_and_clears_session(client):
    teacher = _teacher()
    batch = _batch(teacher)
    cls = _class(teacher, batch)
    cls.start()
    student = _student(batch, roll="21CS014")
    client.post(f"/{cls.code}/", {"roll_number": "21CS014"})

    client.post(f"/class/{cls.code}/leave/")

    attendance = Attendance.objects.get(lab_class=cls, student=student)
    assert attendance.left_at is not None
    assert "labcast_student" not in client.session


@pytest.mark.django_db
def test_join_by_code_from_landing_page(client):
    teacher = _teacher()
    batch = _batch(teacher)
    cls = _class(teacher, batch)
    cls.start()
    _student(batch, roll="21CS014")

    response = client.post(
        "/join/", {"code": cls.code, "roll_number": "21CS014"}, follow=True
    )

    assert Attendance.objects.filter(lab_class=cls).count() == 1
    assert response.status_code == 200


@pytest.mark.django_db
def test_join_by_code_rejects_wrong_code(client):
    response = client.post("/join/", {"code": "000000", "roll_number": "21CS014"}, follow=True)
    messages = [str(m) for m in response.context["messages"]]
    assert any("No class found" in m for m in messages)


# ---------------------------------------------------------------------------
# Teacher actions
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_kick_ends_attendance(client):
    teacher = _teacher()
    batch = _batch(teacher)
    cls = _class(teacher, batch)
    cls.start()
    student = _student(batch)
    attendance = Attendance.objects.create(
        student=student, lab_class=cls, name=student.name, roll_number=student.roll_number
    )
    _login_as_teacher(client, teacher)

    client.post(f"/classes/{cls.code}/joined/{attendance.pk}/kick/")

    attendance.refresh_from_db()
    assert attendance.left_at is not None


@pytest.mark.django_db
def test_kick_json_response(client):
    teacher = _teacher()
    batch = _batch(teacher)
    cls = _class(teacher, batch)
    cls.start()
    student = _student(batch)
    attendance = Attendance.objects.create(
        student=student, lab_class=cls, name=student.name, roll_number=student.roll_number
    )
    _login_as_teacher(client, teacher)

    resp = client.post(
        f"/classes/{cls.code}/joined/{attendance.pk}/kick/",
        HTTP_X_REQUESTED_WITH="XMLHttpRequest",
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["action"] == "kick"
    assert data["roll_number"] == student.roll_number
    attendance.refresh_from_db()
    assert attendance.left_at is not None


@pytest.mark.django_db
def test_ban_from_class_bans_the_roll_and_ends_attendance(client):
    teacher = _teacher()
    batch = _batch(teacher)
    cls = _class(teacher, batch)
    cls.start()
    student = _student(batch)
    attendance = Attendance.objects.create(
        student=student, lab_class=cls, name=student.name, roll_number=student.roll_number
    )
    _login_as_teacher(client, teacher)

    client.post(f"/classes/{cls.code}/joined/{attendance.pk}/ban/")

    attendance.refresh_from_db()
    assert attendance.left_at is not None
    assert BannedRoll.is_banned(batch, "21CS014")


@pytest.mark.django_db
def test_ban_json_response(client):
    teacher = _teacher()
    batch = _batch(teacher)
    cls = _class(teacher, batch)
    cls.start()
    student = _student(batch)
    attendance = Attendance.objects.create(
        student=student, lab_class=cls, name=student.name, roll_number=student.roll_number
    )
    _login_as_teacher(client, teacher)

    resp = client.post(
        f"/classes/{cls.code}/joined/{attendance.pk}/ban/",
        HTTP_X_REQUESTED_WITH="XMLHttpRequest",
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["action"] == "ban"
    assert data["roll_number"] == student.roll_number
    attendance.refresh_from_db()
    assert attendance.left_at is not None
    assert BannedRoll.is_banned(batch, student.roll_number)


@pytest.mark.django_db
def test_status_api_reports_student_status(client):
    teacher = _teacher()
    batch = _batch(teacher)
    cls = _class(teacher, batch)
    cls.start()
    student = _student(batch)
    attendance = Attendance.objects.create(
        student=student, lab_class=cls, name=student.name, roll_number=student.roll_number
    )

    # Anonymous call does not report student_status
    resp = client.get(f"/classes/{cls.code}/status/")
    assert resp.status_code == 200
    assert "student_status" not in resp.json()

    # Active student session
    session = client.session
    session["labcast_student"] = {"class": cls.code, "attendance_id": attendance.pk}
    session.save()

    resp = client.get(f"/classes/{cls.code}/status/")
    assert resp.json().get("student_status") == "active"

    # Marked left / kicked
    attendance.leave()
    resp = client.get(f"/classes/{cls.code}/status/")
    assert resp.json().get("student_status") == "kicked"

    # Banned
    BannedRoll.ban(batch, student.roll_number, reason="test", created_by=teacher)
    resp = client.get(f"/classes/{cls.code}/status/")
    assert resp.json().get("student_status") == "banned"


@pytest.mark.django_db
def test_unban_student_during_class(client):
    teacher = _teacher()
    batch = _batch(teacher)
    cls = _class(teacher, batch)
    cls.start()
    student = _student(batch)
    attendance = Attendance.objects.create(
        student=student, lab_class=cls, name=student.name, roll_number=student.roll_number
    )
    _login_as_teacher(client, teacher)

    # Ban
    client.post(f"/classes/{cls.code}/joined/{attendance.pk}/ban/")
    assert BannedRoll.is_banned(batch, student.roll_number)
    attendance.refresh_from_db()
    assert attendance.left_at is not None

    # Unban via AJAX
    resp = client.post(
        f"/classes/{cls.code}/joined/{attendance.pk}/unban/",
        HTTP_X_REQUESTED_WITH="XMLHttpRequest",
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"
    assert resp.json()["action"] == "unban"
    assert not BannedRoll.is_banned(batch, student.roll_number)

    # Attendance left_at is restored so student is active again
    attendance.refresh_from_db()
    assert attendance.left_at is None

    # Roster API reports is_banned = False and present count = 1
    roster_resp = client.get(f"/classes/{cls.code}/roster/")
    assert roster_resp.status_code == 200
    roster_data = roster_resp.json()
    assert len(roster_data["students"]) == 1
    assert roster_data["students"][0]["is_banned"] is False
    assert roster_data["count"] == 1

    # Student session can access the class directly without re-entering roll
    student_client = Client()
    s = student_client.session
    s["labcast_student"] = {"class": cls.code, "attendance_id": attendance.pk}
    s.save()
    join_resp = student_client.get(f"/{cls.code}/")
    assert join_resp.status_code == 200
    assert join_resp.context["state"] == "joined"

    status_resp = student_client.get(f"/classes/{cls.code}/status/")
    assert status_resp.json().get("student_status") == "active"


@pytest.mark.django_db
def test_banned_student_shows_in_roster_with_is_banned(client):
    teacher = _teacher()
    batch = _batch(teacher)
    cls = _class(teacher, batch)
    cls.start()
    student = _student(batch)
    attendance = Attendance.objects.create(
        student=student, lab_class=cls, name=student.name, roll_number=student.roll_number
    )
    _login_as_teacher(client, teacher)

    # Ban student
    client.post(f"/classes/{cls.code}/joined/{attendance.pk}/ban/")

    # Roster API should return the student with is_banned = True
    resp = client.get(f"/classes/{cls.code}/roster/")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["students"]) == 1
    assert data["students"][0]["roll_number"] == student.roll_number
    assert data["students"][0]["is_banned"] is True

    # Active present count excludes banned
    assert data["count"] == 0

    # Class detail view context also has is_banned on the roster row
    detail_resp = client.get(f"/classes/{cls.code}/")
    assert detail_resp.status_code == 200
    roster = detail_resp.context["roster"]
    assert len(roster) == 1
    assert getattr(roster[0], "is_banned", False) is True


@pytest.mark.django_db
def test_ended_class_attendance_record_shows_banned_mark(client):
    teacher = _teacher()
    batch = _batch(teacher)
    cls = _class(teacher, batch)
    cls.start()
    student = _student(batch)
    Attendance.objects.create(
        student=student, lab_class=cls, name=student.name, roll_number=student.roll_number
    )
    BannedRoll.ban(batch, student.roll_number, reason="cheating", created_by=teacher)
    cls.end()

    _login_as_teacher(client, teacher)
    resp = client.get(f"/classes/{cls.code}/")
    assert resp.status_code == 200
    rows = resp.context["attendance_rows"]
    assert len(rows) == 1
    assert rows[0]["roll_number"] == student.roll_number
    assert rows[0]["banned"] is True
    assert b"badge-blocked" in resp.content
    assert b"Banned" in resp.content


@pytest.mark.django_db
def test_roster_api_requires_teacher(client):
    teacher = _teacher()
    cls = _class(teacher)
    response = client.get(f"/classes/{cls.code}/roster/")
    assert response.status_code == 302


@pytest.mark.django_db
def test_roster_api_lists_joined_students(client):
    teacher = _teacher()
    batch = _batch(teacher)
    cls = _class(teacher, batch)
    student = _student(batch)
    Attendance.objects.create(
        student=student, lab_class=cls, name=student.name, roll_number=student.roll_number
    )
    _login_as_teacher(client, teacher)

    response = client.get(f"/classes/{cls.code}/roster/")

    data = response.json()
    assert data["count"] == 1
    assert data["students"][0]["roll_number"] == "21CS014"
    assert "ip" not in data["students"][0]
