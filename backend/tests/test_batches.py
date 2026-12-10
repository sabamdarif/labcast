# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Test roster imports, email corrections, batch access, and attendance."""

import datetime

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from accounts.models import StudentAccount, User
from accounts.student_auth import SESSION_KEY, student_memberships
from attendance.models import Attendance
from classes.models import Batch, BatchStudent, ClassStatus, LabClass, StudentSetupCode
from classes.roster import parse_roster
from security.models import BannedRoll


def _csv(text: str, name: str = "roster.csv") -> SimpleUploadedFile:
    return SimpleUploadedFile(name, text.encode("utf-8"), content_type="text/csv")


def _teacher(name: str = "batch_teacher") -> User:
    return User.objects.create_user(name, password="pass", is_teacher=True)


def _batch(teacher: User, name: str = "2025-29") -> Batch:
    return Batch.objects.create(teacher=teacher, name=name)


def test_parses_roll_and_name():
    result = parse_roster(b"21CS014,Saba Khan\n21CS015,Ali Raza\n")
    assert result.ok
    assert result.rows == [
        {"roll_number": "21CS014", "name": "Saba Khan"},
        {"roll_number": "21CS015", "name": "Ali Raza"},
    ]


def test_header_row_is_skipped():
    result = parse_roster(b"roll,name\n21CS014,Saba Khan\n")
    assert result.rows == [{"roll_number": "21CS014", "name": "Saba Khan"}]


def test_whitespace_is_trimmed():
    result = parse_roster(b"  21CS014 ,  Saba Khan  \n")
    assert result.rows == [{"roll_number": "21CS014", "name": "Saba Khan"}]


def test_blank_lines_are_ignored():
    result = parse_roster(b"\n21CS014,Saba Khan\n\n\n")
    assert len(result.rows) == 1
    assert not result.warnings


def test_row_missing_name_is_skipped_with_a_warning():
    result = parse_roster(b"21CS014,Saba Khan\n21CS015,\n")
    assert len(result.rows) == 1
    assert any("skipped" in w for w in result.warnings)


def test_duplicate_rolls_keep_the_last_and_warn():
    result = parse_roster(b"21CS014,First\n21CS014,Second\n")
    assert result.rows == [{"roll_number": "21CS014", "name": "Second"}]
    assert any("Duplicate" in w for w in result.warnings)


def test_utf8_bom_from_excel_is_handled():
    result = parse_roster(b"\xef\xbb\xbfroll,name\n21CS014,Saba\n")
    assert result.rows == [{"roll_number": "21CS014", "name": "Saba"}]


def test_empty_file_is_an_error():
    result = parse_roster(b"")
    assert not result.ok
    assert "empty" in result.error.lower()


def test_file_with_no_usable_rows_is_an_error():
    result = parse_roster(b"not,a,valid,roster\n")
    assert result.ok or result.error
    bad = parse_roster(b",\n,,\n")
    assert not bad.ok


def test_oversized_file_is_rejected(settings):
    settings.ROSTER_MAX_BYTES = 10
    result = parse_roster(b"21CS014,Saba Khan\n")
    assert not result.ok
    assert "larger" in result.error


@pytest.mark.django_db
def test_create_batch_with_roster(client):
    teacher = _teacher()
    client.force_login(teacher)

    response = client.post(
        reverse("batch-list"),
        {"name": "2025-29", "roster": _csv("21CS014,Saba Khan\n21CS015,Ali Raza\n")},
        follow=True,
    )

    assert response.status_code == 200
    batch = Batch.objects.get(teacher=teacher)
    assert batch.name == "2025-29"
    assert batch.students.count() == 2


@pytest.mark.django_db
def test_create_batch_without_roster(client):
    teacher = _teacher()
    client.force_login(teacher)
    client.post(reverse("batch-list"), {"name": "2025-29"})
    assert Batch.objects.filter(teacher=teacher, name="2025-29").exists()


@pytest.mark.django_db
def test_duplicate_batch_name_is_rejected(client):
    teacher = _teacher()
    _batch(teacher, "2025-29")
    client.force_login(teacher)

    response = client.post(reverse("batch-list"), {"name": "2025-29"})

    assert response.status_code == 200
    assert "You already have a batch with that name." in response.content.decode()
    assert Batch.objects.filter(teacher=teacher).count() == 1


@pytest.mark.django_db
def test_batch_dropdown_has_start_and_end_year_selectors(client):
    teacher = _teacher()
    client.force_login(teacher)

    response = client.get(reverse("dashboard"))
    assert response.status_code == 200
    content = response.content.decode()
    assert 'name="start_year"' in content
    assert 'name="end_year"' in content


@pytest.mark.django_db
def test_batch_list_url_redirects_to_dashboard(client):
    teacher = _teacher()
    client.force_login(teacher)

    response = client.get(reverse("batch-list"))
    assert response.status_code == 302
    assert response.url == reverse("dashboard")


@pytest.mark.django_db
def test_create_batch_on_dashboard(client):
    teacher = _teacher()
    client.force_login(teacher)

    response = client.post(
        reverse("dashboard"),
        {"start_year": "2025", "end_year": "2029"},
        follow=True,
    )
    assert response.status_code == 200
    assert Batch.objects.filter(teacher=teacher, name="2025-29").exists()


@pytest.mark.django_db
def test_create_batch_with_start_and_end_years(client):
    teacher = _teacher()
    client.force_login(teacher)

    response = client.post(
        reverse("batch-list"),
        {"start_year": "2025", "end_year": "2029"},
        follow=True,
    )
    assert response.status_code == 200
    assert Batch.objects.filter(teacher=teacher, name="2025-29").exists()


@pytest.mark.django_db
def test_duplicate_batch_with_year_dropdowns_is_rejected(client):
    teacher = _teacher()
    _batch(teacher, "2025-29")
    client.force_login(teacher)

    response = client.post(
        reverse("batch-list"),
        {"start_year": "2025", "end_year": "2029"},
    )
    assert response.status_code == 200
    assert "You already have a batch with that name." in response.content.decode()
    assert Batch.objects.filter(teacher=teacher).count() == 1


@pytest.mark.django_db
def test_roster_upload_is_idempotent(client):
    teacher = _teacher()
    batch = _batch(teacher)
    client.force_login(teacher)

    client.post(
        reverse("batch-roster-upload", kwargs={"pk": batch.pk}),
        {"roster": _csv("21CS014,Saba Khan\n")},
    )
    client.post(
        reverse("batch-roster-upload", kwargs={"pk": batch.pk}),
        {"roster": _csv("21CS014,Saba Khan Updated\n")},
    )

    assert batch.students.count() == 1
    student = batch.students.first()
    assert student is not None
    assert student.name == "Saba Khan Updated"


@pytest.mark.django_db
def test_other_teachers_batch_is_404(client):
    owner = _teacher("owner")
    intruder = _teacher("intruder")
    batch = _batch(owner)
    client.force_login(intruder)

    response = client.get(reverse("batch-detail", kwargs={"pk": batch.pk}))
    assert response.status_code == 404


@pytest.mark.django_db
def test_create_class_inside_batch(client):
    teacher = _teacher()
    batch = _batch(teacher)
    client.force_login(teacher)

    response = client.post(reverse("batch-detail", kwargs={"pk": batch.pk}))

    cls = LabClass.objects.get(batch=batch)
    assert cls.teacher == teacher
    assert cls.status == ClassStatus.ACTIVE
    assert cls.started_at is not None
    assert len(cls.code) == 6
    assert response.status_code == 302
    assert response["Location"] == reverse("classes:detail", kwargs={"code": cls.code})


@pytest.mark.django_db
def test_cannot_create_multiple_pending_or_active_classes(client):
    teacher = _teacher()
    batch = _batch(teacher)
    client.force_login(teacher)

    response = client.post(reverse("batch-detail", kwargs={"pk": batch.pk}))
    cls = LabClass.objects.get(batch=batch)
    assert cls.status == ClassStatus.ACTIVE
    assert response.status_code == 302

    response = client.post(reverse("batch-detail", kwargs={"pk": batch.pk}))
    assert response.status_code == 302
    assert response["Location"] == reverse("batch-detail", kwargs={"pk": batch.pk})
    assert LabClass.objects.filter(batch=batch).count() == 1


@pytest.mark.django_db
def test_create_class_starts_existing_pending_class(client):
    teacher = _teacher()
    batch = _batch(teacher)
    pending = LabClass.objects.create(
        teacher=teacher,
        batch=batch,
        name="Pending Class",
        status=ClassStatus.PENDING,
    )
    client.force_login(teacher)

    response = client.post(reverse("batch-detail", kwargs={"pk": batch.pk}))
    assert response.status_code == 302
    assert response["Location"] == reverse("classes:detail", kwargs={"code": pending.code})
    pending.refresh_from_db()
    assert pending.status == ClassStatus.ACTIVE


@pytest.mark.django_db
def test_cannot_create_class_when_pending_in_other_batch(client):
    teacher = _teacher()
    batch1 = _batch(teacher, name="Batch 1")
    batch2 = _batch(teacher, name="Batch 2")
    LabClass.objects.create(
        teacher=teacher,
        batch=batch1,
        name="Batch 1 Class",
        status=ClassStatus.PENDING,
    )
    client.force_login(teacher)

    response = client.post(reverse("batch-detail", kwargs={"pk": batch2.pk}))
    assert response.status_code == 302
    assert response["Location"] == reverse("batch-detail", kwargs={"pk": batch2.pk})
    assert LabClass.objects.filter(batch=batch2).count() == 0


@pytest.mark.django_db
def test_ban_and_unban_a_roll(client):
    teacher = _teacher()
    batch = _batch(teacher)
    client.force_login(teacher)

    client.post(reverse("batch-ban", kwargs={"pk": batch.pk}), {"roll_number": "21CS014"})
    assert BannedRoll.is_banned(batch, "21CS014")

    client.post(reverse("batch-unban", kwargs={"pk": batch.pk, "roll_number": "21CS014"}))
    assert not BannedRoll.is_banned(batch, "21CS014")


@pytest.mark.django_db
def test_unban_roll_ajax(client):
    teacher = _teacher()
    batch = _batch(teacher)
    client.force_login(teacher)

    client.post(reverse("batch-ban", kwargs={"pk": batch.pk}), {"roll_number": "21CS014"})
    assert BannedRoll.is_banned(batch, "21CS014")

    resp = client.post(
        reverse("batch-unban", kwargs={"pk": batch.pk, "roll_number": "21CS014"}),
        HTTP_X_REQUESTED_WITH="XMLHttpRequest",
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["roll_number"] == "21CS014"
    assert data["bans_count"] == 0
    assert not BannedRoll.is_banned(batch, "21CS014")


@pytest.mark.django_db
def test_class_delete_ajax_and_active_guard(client):
    teacher = _teacher()
    batch = _batch(teacher)
    client.force_login(teacher)

    pending_cls = LabClass.objects.create(teacher=teacher, batch=batch, name="OS Lab")
    resp = client.post(
        reverse("classes:delete", kwargs={"code": pending_cls.code}),
        HTTP_X_REQUESTED_WITH="XMLHttpRequest",
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"
    assert not LabClass.objects.filter(pk=pending_cls.pk).exists()

    active_cls = LabClass.objects.create(teacher=teacher, batch=batch, name="Networks Lab")
    active_cls.start()
    resp_active = client.post(
        reverse("classes:delete", kwargs={"code": active_cls.code}),
        HTTP_X_REQUESTED_WITH="XMLHttpRequest",
    )
    assert resp_active.status_code == 400
    assert LabClass.objects.filter(pk=active_cls.pk).exists()


@pytest.mark.django_db
def test_ban_is_scoped_to_its_batch():
    teacher = _teacher()
    mine = _batch(teacher, "2025-29")
    other = _batch(teacher, "2024-27")
    BannedRoll.ban(mine, "21CS014", reason="test")
    assert BannedRoll.is_banned(mine, "21CS014")
    assert not BannedRoll.is_banned(other, "21CS014")


@pytest.mark.django_db
def test_ended_class_shows_present_and_absent(client):
    teacher = _teacher()
    batch = _batch(teacher)
    cls = LabClass.objects.create(teacher=teacher, batch=batch, name="Lab 1")
    present = BatchStudent.objects.create(batch=batch, roll_number="21CS014", name="Saba")
    BatchStudent.objects.create(batch=batch, roll_number="21CS015", name="Ali")
    cls.start()
    Attendance.objects.create(
        student=present, lab_class=cls, name=present.name, roll_number=present.roll_number
    )
    cls.end()

    client.force_login(teacher)
    response = client.get(reverse("classes:detail", kwargs={"code": cls.code}))

    assert response.context["attendance_count"] == 1
    assert response.context["absent_count"] == 1
    rows = {r["roll_number"]: r["present"] for r in response.context["attendance_rows"]}
    assert rows == {"21CS014": True, "21CS015": False}


@pytest.mark.django_db
def test_edit_student_name_and_roll(client):
    teacher = _teacher()
    batch = _batch(teacher)
    student = BatchStudent.objects.create(batch=batch, roll_number="101", name="Old Name")
    client.force_login(teacher)

    response = client.post(
        reverse("batch-student-edit", kwargs={"pk": batch.pk, "student_id": student.pk}),
        {"roll_number": "101-A", "name": "New Name", "email": "new@example.com"},
    )
    assert response.status_code == 302
    assert response.url == reverse("batch-detail", kwargs={"pk": batch.pk}) + "#roster"
    student.refresh_from_db()
    assert student.roll_number == "101-A"
    assert student.name == "New Name"
    assert student.email == "new@example.com"


@pytest.mark.django_db
def test_edit_student_duplicate_roll_rejected(client):
    teacher = _teacher()
    batch = _batch(teacher)
    BatchStudent.objects.create(batch=batch, roll_number="101", name="Student One")
    student2 = BatchStudent.objects.create(batch=batch, roll_number="102", name="Student Two")
    client.force_login(teacher)

    response = client.post(
        reverse("batch-student-edit", kwargs={"pk": batch.pk, "student_id": student2.pk}),
        {"roll_number": "101", "name": "Student Two Renamed"},
    )
    assert response.status_code == 302
    assert response.url == reverse("batch-detail", args=[batch.pk]) + "#roster"
    student2.refresh_from_db()
    assert student2.roll_number == "102"
    assert student2.name == "Student Two"


@pytest.mark.django_db
@pytest.mark.parametrize("header", [
    {"x-requested-with": "XMLHttpRequest"}, {"accept": "application/json"},
])
def test_ajax_student_edit_returns_updated_escaped_roster_row(client, header):
    teacher = _teacher()
    batch = _batch(teacher)
    student = batch.students.create(roll_number="101", name="Old Name")
    client.force_login(teacher)
    response = client.post(reverse("batch-student-edit", args=[batch.pk, student.pk]), {
        "roll_number": "101-A", "name": 'Ada <script>alert("test")</script>',
        "email": "Ada@Example.com",
    }, headers=header)
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "verify the new email" in data["message"]
    assert f'data-student-id="{student.pk}"' in data["row_html"]
    assert 'id="roster-row-101-A"' in data["row_html"]
    assert 'data-arg1="101-A"' in data["row_html"]
    assert "ada@example.com" in data["row_html"]
    assert "Awaiting setup" in data["row_html"]
    assert '<script>alert("test")</script>' not in data["row_html"]
    assert "&lt;script&gt;" in data["row_html"]
    student.refresh_from_db()
    assert student.roll_number == "101-A"
    assert student.email == "ada@example.com"


@pytest.mark.django_db
@pytest.mark.parametrize(("changes", "error"), [
    ({"roll_number": ""}, "required"),
    ({"name": ""}, "required"),
    ({"roll_number": "r" * 51}, "too long"),
    ({"name": "n" * 201}, "too long"),
    ({"roll_number": "102"}, "already exists"),
    ({"email": "e" * 255}, "254 characters"),
    ({"email": "not-an-email"}, "valid email"),
    ({"email": "other@example.com"}, "already assigned"),
])
def test_ajax_student_edit_validation_preserves_roster_account(client, changes, error):
    teacher = _teacher()
    batch = _batch(teacher)
    account = StudentAccount.objects.create(email="ada@example.com", password="hash")
    student = batch.students.create(
        roll_number="101", name="Ada", email=account.email, account=account,
    )
    batch.students.create(roll_number="102", name="Other", email="other@example.com")
    client.force_login(teacher)
    response = client.post(reverse("batch-student-edit", args=[batch.pk, student.pk]), {
        "roll_number": "101", "name": "Ada", "email": account.email, **changes,
    }, headers={"accept": "application/json"})
    assert response.status_code == 400
    assert response.json()["status"] == "error"
    assert error in response.json()["message"]
    student.refresh_from_db()
    assert student.roll_number == "101"
    assert student.name == "Ada"
    assert student.email == account.email
    assert student.account_id == account.pk


@pytest.mark.django_db
@pytest.mark.parametrize("activated", [False, True])
@pytest.mark.parametrize("method", ["edit", "csv"])
def test_update_student_duplicate_email_rejected(client, activated, method):
    teacher = _teacher()
    batch = _batch(teacher)
    BatchStudent.objects.create(
        batch=batch, roll_number="101", name="Student One", email="one@example.com",
    )
    account = StudentAccount.objects.create(email="two@example.com", password="hash") if (
        activated
    ) else None
    student2 = BatchStudent.objects.create(
        batch=batch, roll_number="102", name="Student Two", email="two@example.com",
        account=account,
    )
    client.force_login(teacher)

    if method == "edit":
        response = client.post(
            reverse("batch-student-edit", kwargs={"pk": batch.pk, "student_id": student2.pk}),
            {"roll_number": "102", "name": "Student Two", "email": "one@example.com"},
        )
    else:
        response = client.post(reverse("batch-roster-upload", args=[batch.pk]), {
            "roster": _csv("roll,name,email\n102,Student Two,one@example.com\n"),
        })
    assert response.status_code == 302
    student2.refresh_from_db()
    assert student2.email == "two@example.com"
    assert student2.account_id == (account.pk if account else None)


@pytest.mark.django_db
@pytest.mark.parametrize("method", ["edit", "csv"])
def test_correct_activated_student_email_requires_setup_and_keeps_other_batches(client, method):
    teacher = _teacher()
    batch = _batch(teacher)
    account = StudentAccount.objects.create(email="active@example.com", password="hash")
    student = BatchStudent.objects.create(
        batch=batch, roll_number="101", name="Student", email="active@example.com", account=account,
    )
    other_batch = _batch(_teacher("another_teacher"))
    other_student = other_batch.students.create(
        roll_number="201", name="Student", email=account.email, account=account,
    )
    room = LabClass.objects.create(teacher=teacher, batch=batch, name="Past class")
    attendance = Attendance.objects.create(
        lab_class=room, student=student, roll_number=student.roll_number, name=student.name,
    )
    StudentSetupCode.objects.create(
        student=student, digest="pending-code", expires_at=timezone.now(),
    )
    browser = Client()
    session = browser.session
    session[SESSION_KEY] = {"id": account.pk, "version": account.session_version}
    session.save()
    assert student_memberships(browser.get(reverse("students:dashboard")).wsgi_request).filter(
        pk=student.pk,
    ).exists()
    client.force_login(teacher)

    if method == "edit":
        response = client.post(
            reverse("batch-student-edit", kwargs={"pk": batch.pk, "student_id": student.pk}),
            {"roll_number": "101", "name": "Student", "email": "Different@Example.com"},
        )
    else:
        response = client.post(reverse("batch-roster-upload", args=[batch.pk]), {
            "roster": _csv("roll,name,email\n101,Student,Different@Example.com\n"),
        })
    assert response.status_code == 302
    student.refresh_from_db()
    assert student.email == "different@example.com"
    assert student.account_id is None
    assert student.is_enrolled
    assert not StudentSetupCode.objects.filter(student=student).exists()
    account.refresh_from_db()
    assert account.email == "active@example.com"
    assert account.password == "hash"
    assert account.session_version == 1
    other_student.refresh_from_db()
    assert other_student.email == account.email
    assert other_student.account_id == account.pk
    attendance.refresh_from_db()
    assert attendance.student_id == student.pk
    memberships = student_memberships(browser.get(reverse("students:dashboard")).wsgi_request)
    assert not memberships.filter(pk=student.pk).exists()
    assert memberships.filter(pk=other_student.pk).exists()


@pytest.mark.django_db
@pytest.mark.parametrize("method", ["edit", "csv", "csv_without_email"])
def test_unchanged_roster_email_keeps_activated_account(client, method):
    teacher = _teacher()
    batch = _batch(teacher)
    account = StudentAccount.objects.create(email="active@example.com", password="hash")
    student = batch.students.create(
        roll_number="101", name="Student", email=account.email, account=account,
    )
    client.force_login(teacher)
    if method == "edit":
        client.post(reverse("batch-student-edit", args=[batch.pk, student.pk]), {
            "roll_number": "101-A", "name": "New name", "email": "Active@Example.com",
        })
    else:
        content = "roll,name\n101,New name\n" if method == "csv_without_email" else (
            "roll,name,email\n101,New name,Active@Example.com\n"
        )
        client.post(reverse("batch-roster-upload", args=[batch.pk]), {"roster": _csv(content)})
    student.refresh_from_db()
    assert student.email == account.email
    assert student.account_id == account.pk
    assert student.name == "New name"


@pytest.mark.django_db
def test_batch_detail_shows_edit_button_and_modal(client):
    teacher = _teacher()
    batch = _batch(teacher)
    BatchStudent.objects.create(
        batch=batch, roll_number="101", name="Aarav Sharma", email="aarav@example.com",
    )
    client.force_login(teacher)

    response = client.get(reverse("batch-detail", kwargs={"pk": batch.pk}))
    assert response.status_code == 200
    content = response.content.decode()
    assert "openEditStudentModal" in content
    assert 'id="edit-student-modal"' in content
    assert 'id="edit-student-email"' in content
    assert 'data-arg3="aarav@example.com"' in content


@pytest.mark.django_db
def test_batch_academic_progression_caps_at_current_year():
    teacher = _teacher("prog_teacher")
    batch = Batch.objects.create(teacher=teacher, name="2025-29")
    assert batch.start_year == 2025
    assert batch.end_year == 2029
    assert batch.duration_years == 4

    target = datetime.datetime(2026, 11, 1, 12, 0, tzinfo=datetime.UTC)
    structure = batch.get_academic_structure(target_date=target)

    assert structure["current_year"] == 2
    assert structure["current_semester"] == 3
    assert len(structure["years"]) == 2
    y1 = structure["years"][0]
    assert y1["year_number"] == 1
    assert y1["session_label"] == "2025-26"
    assert [s["number"] for s in y1["semesters"]] == [1, 2]

    y2 = structure["years"][1]
    assert y2["year_number"] == 2
    assert y2["session_label"] == "2026-27"
    assert [s["number"] for s in y2["semesters"]] == [3, 4]
    assert y2["is_current"] is True


@pytest.mark.django_db
def test_batch_academic_progression_even_semester():
    teacher = _teacher("even_teacher")
    batch = Batch.objects.create(teacher=teacher, name="2025-29")

    target = datetime.datetime(2026, 3, 15, 12, 0, tzinfo=datetime.UTC)
    structure = batch.get_academic_structure(target_date=target)

    assert structure["current_year"] == 1
    assert structure["current_semester"] == 2
    assert len(structure["years"]) == 1
    assert batch.academic_status_display(target_date=target) == "Year 1, Semester 2"


@pytest.mark.django_db
def test_batch_detail_post_creates_class_with_subject_and_semester(client):
    teacher = _teacher("detail_post_teacher")
    batch = Batch.objects.create(teacher=teacher, name="2025-29")
    client.force_login(teacher)

    response = client.post(
        reverse("batch-detail", kwargs={"pk": batch.pk}),
        {"subject": "Operating Systems Lab", "semester": "3"},
    )
    assert response.status_code == 302
    cls = LabClass.objects.filter(batch=batch).latest("created_at")
    assert cls.name == "Operating Systems Lab"
    assert cls.subject == "Operating Systems Lab"
    assert cls.semester == 3
    assert cls.academic_year == 2
    assert cls.display_name == "Operating Systems Lab"


@pytest.mark.django_db
def test_batch_detail_post_default_semester(client):
    teacher = _teacher("detail_default_teacher")
    batch = Batch.objects.create(teacher=teacher, name="2025-29")
    client.force_login(teacher)

    response = client.post(reverse("batch-detail", kwargs={"pk": batch.pk}), {})
    assert response.status_code == 302
    cls = LabClass.objects.filter(batch=batch).latest("created_at")
    assert cls.semester is not None
    assert cls.academic_year is not None


@pytest.mark.django_db
def test_batch_setup_link_ui_rendering(client):
    teacher = _teacher("setup_ui_teacher")
    batch = Batch.objects.create(
        teacher=teacher, name="2025-29", setup_token="test-setup-token-123"
    )
    client.force_login(teacher)

    response = client.get(reverse("batch-detail", kwargs={"pk": batch.pk}))
    assert response.status_code == 200
    content = response.content.decode()

    assert "Share one link with this batch" not in content
    assert "Batch setup link" not in content
    assert "Replace setup link" not in content
    assert "Rows are added or updated by roll number" not in content
    assert "Generate New Link" in content
    assert "Copy Link" in content
    assert 'id="btn-copy-setup-url"' in content
    assert 'class="pin-banner-copy-btn"' in content
    assert 'data-action="copySetupUrl"' in content


@pytest.mark.django_db
def test_roster_upload_surfaces_errors_and_warnings(client):
    from django.core.files.uploadedfile import SimpleUploadedFile

    teacher = _teacher("roster_feedback_teacher")
    batch = _batch(teacher)
    client.force_login(teacher)

    bad = SimpleUploadedFile(
        "bad.csv", b"roll_number,name,email\nX01,Bob,not-an-email\n", "text/csv",
    )
    resp = client.post(
        reverse("batch-roster-upload", kwargs={"pk": batch.pk}), {"roster": bad}, follow=True,
    )
    assert resp.status_code == 200
    assert "invalid email address" in resp.content.decode().lower()

    warn = SimpleUploadedFile(
        "warn.csv", b"roll_number,name\nX01,Bob\nX02,\n", "text/csv",
    )
    resp_ok = client.post(
        reverse("batch-roster-upload", kwargs={"pk": batch.pk}), {"roster": warn}, follow=True,
    )
    assert resp_ok.status_code == 200
    html = resp_ok.content.decode()
    assert "Imported 1 student." in html
    assert "1 row(s) skipped" in html


@pytest.mark.django_db
def test_ban_and_unban_roll_with_slashes(client):
    teacher = _teacher("slash_ban_teacher")
    batch = _batch(teacher)
    BatchStudent.objects.create(batch=batch, roll_number="21/CS/01", name="Slash Student")
    client.force_login(teacher)

    resp_ban = client.post(
        reverse("batch-ban", kwargs={"pk": batch.pk}), {"roll_number": "21/CS/01"}, follow=True,
    )
    assert resp_ban.status_code == 200
    assert BannedRoll.is_banned(batch, "21/CS/01")

    resp_unban = client.post(
        reverse("batch-unban-post", kwargs={"pk": batch.pk}),
        {"roll_number": "21/CS/01"},
        HTTP_X_REQUESTED_WITH="XMLHttpRequest",
    )
    assert resp_unban.status_code == 200
    assert resp_unban.json()["roll_number"] == "21/CS/01"
    assert not BannedRoll.is_banned(batch, "21/CS/01")

    BannedRoll.ban(batch, "21/CS/01")
    resp_path = client.post(
        reverse("batch-unban", kwargs={"pk": batch.pk, "roll_number": "21/CS/01"}),
    )
    assert resp_path.status_code == 302
    assert not BannedRoll.is_banned(batch, "21/CS/01")


@pytest.mark.django_db
def test_batch_detail_post_records_enrolled_roster_snapshot(client):
    teacher = _teacher("snapshot_teacher")
    batch = Batch.objects.create(teacher=teacher, name="2025-29")
    enrolled = BatchStudent.objects.create(batch=batch, roll_number="S01", name="Enrolled")
    BatchStudent.objects.create(
        batch=batch, roll_number="S02", name="Dropped", is_enrolled=False,
    )
    client.force_login(teacher)

    response = client.post(
        reverse("batch-detail", kwargs={"pk": batch.pk}), {"subject": "Snapshot Lab"},
    )
    assert response.status_code == 302
    cls = LabClass.objects.filter(batch=batch).latest("created_at")
    assert cls.status == ClassStatus.ACTIVE
    assert cls.roster_recorded is True
    assert list(cls.enrolled_students.values_list("pk", flat=True)) == [enrolled.pk]



