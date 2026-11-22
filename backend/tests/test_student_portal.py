# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Exercise student verification, historical practice, and teacher review."""

import re
from datetime import timedelta
from urllib.parse import urlparse
from uuid import uuid4

import pytest
from django.contrib.auth.hashers import check_password, make_password
from django.core import mail
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, RequestFactory
from django.urls import reverse
from django.utils import timezone

from accounts.models import StudentAccount, User
from accounts.student_auth import _password
from attendance.models import Attendance
from classes.models import (
    Batch,
    ClassQuestionSubmission,
    ClassStatus,
    ClassTestCase,
    LabClass,
    StudentSetupCode,
)
from exams.models import Exam, ExamDraft, ExamParticipant, ExamQuestion, ExamStatus
from security.models import BannedRoll

from .conftest import student_join

pytestmark = pytest.mark.django_db
PASSWORD = "A-student-passphrase-1092"
NEW_PASSWORD = "A-different-student-passphrase-563"


@pytest.fixture
def classroom():
    teacher = User.objects.create_user("student-portal-teacher", is_teacher=True)
    batch = Batch.objects.create(teacher=teacher, name="Systems")
    room = LabClass.objects.create(teacher=teacher, batch=batch, name="Process Scheduling")
    return teacher, batch, room


def read_code():
    code = re.search(r"code is ([0-9]{6})", str(mail.outbox[-1].body))
    assert code
    return code[1]


def test_one_batch_link_activates_two_roster_students_and_rejects_bad_codes(classroom):
    teacher, batch, _ = classroom
    operator = Client()
    operator.force_login(teacher)
    upload = reverse("batch-roster-upload", args=[batch.pk])
    content = b"roll,name,email\nR01,Ada,Ada@example.test\nR02,Grace,grace@example.test\n"
    operator.post(upload, {"roster": SimpleUploadedFile("roster.csv", content)})
    assert batch.students.get(roll_number="R01").email == "ada@example.test"
    generate = reverse("batch-setup-link", args=[batch.pk])
    operator.post(generate)
    batch.refresh_from_db()
    setup = reverse("students:setup", args=[batch.setup_token])

    for roll, address in (("R01", "ada@example.test"), ("R02", "grace@example.test")):
        browser = Client()
        assert browser.get(setup).status_code == 200
        sent = browser.post(setup, {"action": "send", "email": address})
        assert sent["Location"] == setup
        assert mail.outbox[-1].to == [address]
        code = read_code()
        payload = {"password": PASSWORD, "confirm_password": PASSWORD}
        other_code = "000001" if code == "000000" else "000000"
        assert browser.post(setup, {**payload, "code": other_code}).status_code == 200
        assert not StudentAccount.objects.filter(email=address).exists()
        activated = browser.post(setup, {**payload, "code": code})
        assert activated["Location"] == reverse("students:dashboard")
        assert browser.get(reverse("students:dashboard")).status_code == 200
        assert batch.students.get(roll_number=roll).account is not None
        assert not StudentSetupCode.objects.filter(student__roll_number=roll).exists()

    assert StudentAccount.objects.count() == 2
    assert User.objects.count() == 1
    operator.post(generate)
    assert Client().get(setup).status_code == 404


def test_verified_roster_email_links_batches_without_replacing_password(classroom):
    teacher, first, _ = classroom
    first.setup_token = "first-batch"
    first.save(update_fields=["setup_token"])
    second = Batch.objects.create(teacher=teacher, name="Networks", setup_token="second-batch")
    email = "ada@example.test"
    first_member = first.students.create(roll_number="R01", name="Ada", email=email)
    second_member = second.students.create(roll_number="A11", name="Ada", email=email)
    for batch, roster, password in (
        (first, first_member, PASSWORD),
        (second, second_member, NEW_PASSWORD),
    ):
        browser = Client()
        setup = reverse("students:setup", args=[batch.setup_token])
        browser.post(setup, {"action": "send", "email": roster.email})
        response = browser.post(
            setup,
            {
                "code": read_code(),
                "password": password,
                "confirm_password": password,
            },
        )
        assert response.status_code == 302
        roster.refresh_from_db()
    assert first_member.account_id == second_member.account_id
    assert StudentAccount.objects.count() == 1
    browser = Client()
    assert browser.post(
        reverse("students:login"),
        {
            "email": email,
            "password": PASSWORD,
        },
    )["Location"] == reverse("students:dashboard")


def test_activation_code_expiry_and_password_reset_revoke_student_sessions(classroom):
    teacher, batch, room = classroom
    batch.setup_token = "test-batch"
    batch.save(update_fields=["setup_token"])
    roster = batch.students.create(roll_number="R01", name="Ada", email="ada@example.test")
    browser = Client()
    setup = reverse("students:setup", args=[batch.setup_token])
    browser.post(setup, {"action": "send", "email": roster.email})
    code = read_code()
    StudentSetupCode.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
    payload = {"password": PASSWORD, "confirm_password": PASSWORD}
    assert browser.post(setup, {**payload, "code": code}).status_code == 200
    assert not StudentAccount.objects.exists()
    browser.post(setup, {"action": "send", "email": roster.email})
    assert browser.post(setup, {**payload, "code": read_code()}).status_code == 302

    room.start()
    join_url = reverse("classes:join", args=[room.code])
    assert browser.get(join_url).status_code == 200
    reset_action = reverse("student-send-reset", args=[batch.pk, roster.pk])
    outsider = Client()
    outsider.force_login(User.objects.create_user("outsider", is_teacher=True))
    assert outsider.post(reset_action).status_code == 404
    teacher_client = Client()
    teacher_client.force_login(teacher)
    assert teacher_client.post(reset_action).status_code == 302
    reset_path = urlparse(str(mail.outbox[-1].body).splitlines()[-1]).path
    second = Client()
    assert second.get(reset_path).status_code == 200
    new_password = "qevu4829"
    new = {"password": new_password, "confirm_password": new_password}
    assert second.post(reset_path, new)["Location"] == reverse("students:login")
    assert second.post(reset_path, new).status_code == 410
    assert browser.get(join_url)["Location"].startswith(reverse("accounts:login"))
    assert (
        browser.post(
            reverse("students:login"),
            {
                "email": roster.email,
                "password": PASSWORD,
            },
            follow=True,
        ).status_code
        == 200
    )
    assert (
        browser.post(
            reverse("students:login"),
            {
                "email": roster.email,
                "password": new_password,
                "next": join_url,
            },
        )["Location"]
        == join_url
    )
    assert browser.get(join_url).status_code == 200


def test_room_access_rejects_old_passcodes_and_guest_sessions(classroom):
    _, batch, room = classroom
    roster = batch.students.create(roll_number="R01", name="Ada")
    room.start()
    attendance = Attendance.objects.create(
        student=roster,
        lab_class=room,
        name=roster.name,
        roll_number=roster.roll_number,
    )
    question = room.questions.create(title="First", is_published=True, published_at=timezone.now())
    browser = Client()
    session = browser.session
    session["labcast_student"] = {
        "class": room.code,
        "attendance_id": attendance.pk,
        "owner": "retired-owner",
    }
    session.save()
    assert browser.post(
        "/join/",
        {
            "passcode": "ABC123",
            "roll_number": roster.roll_number,
            "code": room.code,
        },
    )["Location"] == reverse("students:login")
    assert browser.get(f"/ABC123/{room.code}/").status_code == 404
    assert browser.get(reverse("classes:active-question-api", args=[room.code])).status_code == 403
    assert (
        browser.post(
            reverse("classes:question-submit-api", args=[room.code, question.pk]),
            {
                "language": "python",
                "code": "print(1)",
                "browser_check": "passed",
                "request_id": str(uuid4()),
            },
            content_type="application/json",
        ).status_code
        == 403
    )


def test_missed_class_practice_and_confirmed_submission_date(classroom):
    teacher, batch, room = classroom
    ada = batch.students.create(roll_number="R01", name="Ada")
    grace = batch.students.create(roll_number="R02", name="Grace")
    room.start()
    operator = Client()
    operator.force_login(teacher)
    shown = room.questions.create(title="Shown challenge", description_markdown="Write code.")
    ClassTestCase.objects.create(question=shown, expected_output="VISIBLE")
    ClassTestCase.objects.create(question=shown, expected_output="HIDDEN", is_hidden=True)
    publish = operator.post(reverse("classes:question-publish-api", args=[room.code, shown.pk]))
    assert [row["expected_output"] for row in publish.json()["question"]["test_cases"]] == [
        "VISIBLE"
    ]
    room.questions.create(title="Private draft")
    operator.post(reverse("classes:question-withdraw-api", args=[room.code, shown.pk]))
    Attendance.objects.create(
        student=grace,
        lab_class=room,
        roll_number=grace.roll_number,
        name=grace.name,
    )
    room.end()
    LabClass.objects.create(
        teacher=teacher,
        batch=batch,
        name="Legacy class",
        status=ClassStatus.ENDED,
    )

    student = Client()
    history = student_join(student, room, ada.roll_number, follow=True)
    assert history.context["attendance"] == "Missed"
    assert history.context["unanswered"] == 1
    assert b"Private draft" not in history.content
    assert b"Shown challenge" in history.content
    dashboard = reverse("students:dashboard")
    assert b"Legacy class" in student.get(dashboard).content
    missed = student.get(dashboard, {"attendance": "missed"}).content
    assert b"Legacy class" not in missed
    assert b"Process Scheduling" in missed

    practice = reverse("students:practice-submit", args=[room.code, shown.pk])
    workspace = student.get(practice)
    assert b"VISIBLE" in workspace.content
    assert b"HIDDEN" not in workspace.content
    assert b"js/livekit-client" not in workspace.content
    payload = {
        "language": "python",
        "code": "print('VISIBLE')",
        "browser_check": "passed",
        "request_id": str(uuid4()),
    }
    first = student.post(practice, payload, content_type="application/json").json()
    assert (
        student.post(practice, payload, content_type="application/json").json()["id"] == first["id"]
    )
    assert first["verdict"] == "pending"
    second = student.post(
        practice,
        {**payload, "request_id": str(uuid4())},
        content_type="application/json",
    ).json()
    assert first["id"] != second["id"]
    assert student.get(dashboard).context["heatmap"]["total"] == 0
    assert not room.attendance.filter(student=ada).exists()

    first_attempt = ClassQuestionSubmission.objects.get(pk=first["id"])
    submitted = timezone.now() - timedelta(days=2)
    ClassQuestionSubmission.objects.filter(pk=first_attempt.pk).update(submitted_at=submitted)
    another_teacher = Client()
    another_teacher.force_login(User.objects.create_user("other-teacher", is_teacher=True))
    review = reverse("challenge-review", args=[first["id"]])
    assert another_teacher.post(review, {"verdict": "correct"}).status_code == 404
    assert b"Shown challenge" in operator.get(reverse("after-class-submissions")).content
    assert operator.post(review, {"verdict": "correct"}).status_code == 302
    operator.post(reverse("challenge-review", args=[second["id"]]), {"verdict": "correct"})
    heatmap = student.get(dashboard).context["heatmap"]
    assert heatmap["total"] == 1
    assert next(cell["day"] for cell in heatmap["days"] if cell["count"]) == timezone.localdate(
        submitted
    )
    assert operator.post(review, {"verdict": "incorrect"}).status_code == 302
    assert student.get(dashboard).context["heatmap"]["total"] == 1


def test_exam_checks_follow_exact_draft_and_teacher_marks_final_answer(classroom):
    teacher, batch, _ = classroom
    roster = batch.students.create(roll_number="R01", name="Ada")
    exam = Exam.objects.create(
        teacher=teacher, batch=batch, title="Midterm", status=ExamStatus.ACTIVE
    )
    question = ExamQuestion.objects.create(exam=exam, title="Print 1")
    student, operator = Client(), Client()
    operator.force_login(teacher)
    assert student_join(student, exam, roster.roll_number).status_code == 200
    participant = ExamParticipant.objects.get(exam=exam)
    endpoint = reverse("exams:submit-api", args=[exam.code])
    source = {"language": "python", "question_id": question.pk, "code": "print(0)"}
    assert (
        student.post(
            endpoint, {**source, "action": "draft"}, content_type="application/json"
        ).status_code
        == 200
    )
    finish = reverse("exams:finish", args=[exam.code])
    student.post(finish)
    assert not participant.submissions.exists()

    check = {**source, "action": "check", "browser_check": "failed"}
    assert student.post(endpoint, check, content_type="application/json").status_code == 200
    student.post(
        endpoint, {**source, "action": "draft", "code": "print(1)"}, content_type="application/json"
    )
    assert participant.drafts.get().browser_check == "unchecked"
    assert student.post(endpoint, check, content_type="application/json").status_code == 409
    assert (
        student.post(
            endpoint,
            {**check, "code": "print(1)", "browser_check": "passed"},
            content_type="application/json",
        ).status_code
        == 200
    )
    student.post(finish)
    answer = participant.submissions.get()
    assert answer.code == "print(1)"
    assert answer.browser_check == "passed"
    assert answer.verdict == "pending"

    review = reverse("exams:review-submission", args=[exam.pk, answer.pk])
    assert operator.post(review, {"verdict": "correct"}).json()["verdict"] == "Correct"
    result = operator.get(reverse("exams:api-submissions", args=[exam.pk])).json()
    assert result["participants"][0]["answered_count"] == 1
    assert result["participants"][0]["correct_count"] == 1

    other = batch.students.create(roll_number="R02", name="Grace")
    other_participant = exam.participants.create(
        student=other,
        name=other.name,
        roll_number=other.roll_number,
    )
    ExamDraft.objects.create(
        participant=other_participant,
        question=question,
        language="python",
        code="print(2)",
    )
    operator.post(reverse("exams:api-force-submit", args=[exam.pk, other_participant.pk]))
    assert other_participant.submissions.get().browser_check == "unchecked"


@pytest.mark.parametrize("password", ["qevu4829", "paru2112093"])
def test_setup_send_code_ajax_and_email_retention(classroom, password):
    _, batch, _ = classroom
    batch.setup_token = "ajax-test-batch"
    batch.save(update_fields=["setup_token"])
    batch.students.create(roll_number="R99", name="Ada", email="ada@example.test")
    browser = Client()
    setup = reverse("students:setup", args=[batch.setup_token])

    initial = browser.get(setup)
    assert initial.status_code == 200

    response = browser.post(
        setup,
        {"action": "send", "email": "ada@example.test"},
        headers={"x-requested-with": "XMLHttpRequest", "accept": "application/json"},
    )
    assert response.status_code == 200
    assert response.json() == {"ok": True}
    assert mail.outbox[-1].to == ["ada@example.test"]

    reloaded = browser.get(setup)
    assert reloaded.status_code == 200
    assert 'value="ada@example.test"' in reloaded.content.decode()
    assert reloaded.content.count(b'minlength="8"') == 2
    assert b"Use at least 8 characters." in reloaded.content

    ajax_headers = {"x-requested-with": "XMLHttpRequest", "accept": "application/json"}
    bad_code = browser.post(
        setup,
        {"code": "000000", "password": PASSWORD, "confirm_password": PASSWORD},
        headers=ajax_headers,
    )
    assert bad_code.status_code == 400
    assert bad_code.json()["ok"] is False
    assert "code is invalid or expired" in bad_code.json()["error"]

    short_pw = browser.post(
        setup,
        {"code": read_code(), "password": "qevu482", "confirm_password": "qevu482"},
        headers=ajax_headers,
    )
    assert short_pw.status_code == 400
    assert short_pw.json()["ok"] is False
    assert "at least 8" in short_pw.json()["error"]

    activate = browser.post(
        setup,
        {"code": read_code(), "password": password, "confirm_password": password},
        headers=ajax_headers,
    )
    assert activate.status_code == 200
    assert activate.json() == {"ok": True, "redirect": reverse("students:dashboard")}
    assert browser.get(reverse("students:dashboard")).status_code == 200
    account = StudentAccount.objects.get(email="ada@example.test")
    assert check_password(password, account.password)


@pytest.mark.parametrize(
    ("password", "confirmation", "error"),
    [
        ("password", "password", "too common"),
        ("12345678", "12345678", "entirely numeric"),
        ("x" * 129, "x" * 129, "at most 128"),
        ("qevu4829", "different", "must match"),
    ],
)
def test_student_password_rejects_weak_or_invalid_input(password, confirmation, error):
    request = RequestFactory().post(
        "/",
        {"password": password, "confirm_password": confirmation},
    )
    with pytest.raises(ValidationError, match=error):
        _password(request)


def test_student_login_specific_error_cases(classroom):
    teacher, batch, _ = classroom
    login_url = reverse("students:login")
    ajax_headers = {"x-requested-with": "XMLHttpRequest", "accept": "application/json"}
    browser = Client()

    resp_nonexistent = browser.post(
        login_url,
        {"email": "nobody@example.test", "password": PASSWORD},
        headers=ajax_headers,
    )
    assert resp_nonexistent.status_code == 400
    assert "No student account found" in resp_nonexistent.json()["error"]

    teacher.email = "instructor@example.test"
    teacher.save(update_fields=["email"])
    resp_teacher = browser.post(
        login_url,
        {"email": "instructor@example.test", "password": PASSWORD},
        headers=ajax_headers,
    )
    assert resp_teacher.status_code == 400
    assert "registered as a teacher account" in resp_teacher.json()["error"]

    batch.students.create(roll_number="R77", name="Unactivated", email="unactivated@example.test")
    resp_unactivated = browser.post(
        login_url,
        {"email": "unactivated@example.test", "password": PASSWORD},
        headers=ajax_headers,
    )
    assert resp_unactivated.status_code == 400
    assert "not been activated" in resp_unactivated.json()["error"]

    account = StudentAccount.objects.create(
        email="enrolled@example.test",
        password=make_password(PASSWORD),
    )
    student = batch.students.create(
        roll_number="R88",
        name="Enrolled",
        email="enrolled@example.test",
        account=account,
    )

    resp_wrong_pw = browser.post(
        login_url,
        {"email": "enrolled@example.test", "password": "wrong-password-12345"},
        headers=ajax_headers,
    )
    assert resp_wrong_pw.status_code == 400
    assert "Incorrect password" in resp_wrong_pw.json()["error"]

    BannedRoll.ban(batch, student.roll_number, reason="Test ban", created_by=teacher)
    resp_banned = browser.post(
        login_url,
        {"email": "enrolled@example.test", "password": PASSWORD},
        headers=ajax_headers,
    )
    assert resp_banned.status_code == 400
    assert "banned by your teacher" in resp_banned.json()["error"]


def test_student_setup_error_handling(classroom):
    teacher, batch, _ = classroom
    batch.setup_token = "setup-error-test"
    batch.save(update_fields=["setup_token"])
    setup_url = reverse("students:setup", args=[batch.setup_token])
    ajax_headers = {"x-requested-with": "XMLHttpRequest", "accept": "application/json"}
    browser = Client()

    teacher.email = "teacher@example.test"
    teacher.save(update_fields=["email"])
    resp_teacher = browser.post(
        setup_url,
        {"action": "send", "email": "teacher@example.test"},
        headers=ajax_headers,
    )
    assert resp_teacher.status_code == 400
    assert "registered as a teacher account" in resp_teacher.json()["error"]

    resp_not_registered = browser.post(
        setup_url,
        {"action": "send", "email": "unlisted@example.test"},
        headers=ajax_headers,
    )
    assert resp_not_registered.status_code == 400
    assert "not registered on the batch roster" in resp_not_registered.json()["error"]

    inactive = batch.students.create(
        roll_number="R90", name="Inactive", email="inactive@example.test", is_enrolled=False,
    )
    resp_inactive = browser.post(
        setup_url,
        {"action": "send", "email": inactive.email},
        headers=ajax_headers,
    )
    assert resp_inactive.status_code == 400
    assert "inactive" in resp_inactive.json()["error"]

    banned = batch.students.create(
        roll_number="R91", name="Banned", email="banned@example.test", is_enrolled=True,
    )
    BannedRoll.ban(batch, banned.roll_number, reason="Cheating", created_by=teacher)
    resp_banned = browser.post(
        setup_url,
        {"action": "send", "email": banned.email},
        headers=ajax_headers,
    )
    assert resp_banned.status_code == 400
    assert "banned by your teacher" in resp_banned.json()["error"]

    account = StudentAccount.objects.create(
        email="activated@example.test", password=make_password(PASSWORD),
    )
    active = batch.students.create(
        roll_number="R92", name="Active", email="activated@example.test",
        is_enrolled=True, account=account,
    )
    resp_activated = browser.post(
        setup_url,
        {"action": "send", "email": active.email},
        headers=ajax_headers,
    )
    assert resp_activated.status_code == 400
    assert "already activated" in resp_activated.json()["error"]

