# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Exercise student verification, historical practice, and teacher review."""

import hashlib
import re
from datetime import timedelta
from importlib import import_module
from smtplib import SMTPException
from types import SimpleNamespace
from uuid import uuid4

import pytest
from django.apps import apps
from django.contrib.auth.hashers import check_password, make_password
from django.core import mail
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import Client, RequestFactory
from django.urls import reverse
from django.utils import timezone

from accounts.models import StudentAccount, User
from accounts.student_auth import CODE_ATTEMPTS, _password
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


def save_review(teacher, url, action, **fields):
    review = teacher.get(url)
    return teacher.post(url, {
        "action": action, "token": review.context["token"],
        "answer": review.context["answer"].pk, **fields,
    })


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


def test_verified_roster_email_links_batches_and_resets_shared_password(classroom):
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
    account = StudentAccount.objects.get(email=email)
    assert check_password(NEW_PASSWORD, account.password)
    assert not check_password(PASSWORD, account.password)
    assert account.session_version == 2
    browser = Client()
    assert browser.post(
        reverse("students:login"),
        {
            "email": email,
            "password": NEW_PASSWORD,
        },
    )["Location"] == reverse("students:dashboard")


def test_activation_code_expiry_and_password_reset_revoke_student_sessions(classroom):
    _, batch, room = classroom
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
    roster.refresh_from_db()
    account_id = roster.account_id
    second = Client()
    assert second.get(setup).status_code == 200
    second.post(setup, {"action": "send", "email": roster.email})
    assert mail.outbox[-1].to == [roster.email]
    new_password = "qevu4829"
    new = {"code": read_code(), "password": new_password, "confirm_password": new_password}
    assert second.post(setup, new)["Location"] == reverse("students:login")
    assert second.post(setup, new).status_code == 200
    roster.refresh_from_db()
    assert roster.account_id == account_id
    assert roster.account is not None
    assert roster.account.session_version == 2
    assert check_password(new_password, roster.account.password)
    assert not StudentSetupCode.objects.filter(student=roster).exists()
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
    assert b"Marks: Not submitted" in history.content
    assert b"Open question" in history.content
    assert b"Open challenge" not in history.content
    assert b"Live results" not in history.content
    live_result = student.get(reverse("students:class-result", args=[room.code, "live"]))
    assert live_result.status_code == 200
    assert live_result.context["marks"] == "Not submitted"
    assert b"Private draft" not in live_result.content
    assert b"Shown challenge" in live_result.content
    practice = reverse("students:practice-submit", args=[room.code, shown.pk])
    assert f'href="{practice}"'.encode() in live_result.content
    dashboard = reverse("students:dashboard")
    assert b"Legacy class" in student.get(dashboard).content
    missed = student.get(dashboard, {"attendance": "missed"}).content
    assert b"Legacy class" not in missed
    assert b"Process Scheduling" in missed
    partial = student.get(
        dashboard, {"attendance": "missed"}, headers={"X-History-Partial": "1"},
    )
    assert partial.status_code == 200
    assert "heatmap" not in partial.context
    assert b"Process Scheduling" in partial.content
    assert b"Learning progress" not in partial.content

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

    submitted = timezone.now() - timedelta(days=2)
    ClassQuestionSubmission.objects.filter(pk=first["id"]).update(
        submitted_at=submitted, verdict="correct",
    )
    migration = import_module("classes.migrations.0008_submission_review")
    migration.preserve_feedback(apps, SimpleNamespace(connection=connection))
    assert ClassQuestionSubmission.objects.get(pk=first["id"]).legacy_feedback
    assert not ClassQuestionSubmission.objects.get(pk=second["id"]).legacy_feedback
    another_teacher = Client()
    another_teacher.force_login(User.objects.create_user("other-teacher", is_teacher=True))
    review = reverse("challenge-review", args=[first["id"]])
    assert another_teacher.post(review, {"action": "correct"}).status_code == 404
    queue = reverse("after-class-submissions")
    assert [row["marks"] for row in operator.get(queue).context["rows"]] == ["Pending"]
    assert operator.get(review).context["answer"].pk == second["id"]
    assert operator.get(f"{review}?question={shown.pk}&attempt={first['id']}").context["historical"]
    assert save_review(operator, review, "correct").status_code == 302
    reviewed = operator.get(queue, {"verdict": "reviewed"}).context["rows"]
    assert [row["marks"] for row in reviewed] == ["1 / 1"]
    heatmap = student.get(dashboard).context["heatmap"]
    assert heatmap["total"] == 1
    assert next(cell["day"] for cell in heatmap["days"] if cell["count"]) == timezone.localdate(
        submitted
    )
    result = reverse("students:class-result", args=[room.code, "after_class"])
    assert student.get(result).context["marks"] == "Pending"
    history_url = reverse("students:class-history", args=[room.code])
    history_page = student.get(history_url).content
    assert b"Marks: Pending" in history_page
    assert f'href="{result}"'.encode() in history_page
    assert b"After-class results" not in history_page
    assert b"Pending review" not in history_page
    assert save_review(operator, review, "publish").status_code == 302
    assert student.get(result).context["marks"] == "1 / 1"
    assert b"Marks: 1 / 1" in student.get(history_url).content
    student.post(practice, payload, content_type="application/json")
    assert student.get(result).context["marks"] == "1 / 1"
    stale = operator.get(review).context["token"]
    third = student.post(
        practice, {**payload, "request_id": str(uuid4())}, content_type="application/json",
    ).json()
    assert operator.post(review, {
        "action": "incorrect", "token": stale, "answer": second["id"],
    }).status_code == 409
    assert operator.post(review, {"action": "publish", "token": stale}).status_code == 409
    assert student.get(result).context["marks"] == "Pending"
    assert ClassQuestionSubmission.objects.get(pk=third["id"]).verdict == "pending"
    assert student.get(dashboard).context["heatmap"]["total"] == 1


def test_class_queues_group_published_questions_without_mixing_origins(classroom):
    teacher, batch, room = classroom
    student = batch.students.create(roll_number="01", name="Ada")
    room.start()
    attendance = room.attendance.create(student=student, name="Ada", roll_number="01")
    shown = room.questions.create(title="Shown", published_at=timezone.now(), is_published=True)
    withdrawn = room.questions.create(title="Withdrawn", published_at=timezone.now(), order=2)
    room.questions.create(title="Draft", order=3)
    attempt = {
        "language": "python", "code": "print(1)", "student": student, "verdict": "correct",
    }
    live = shown.submissions.create(origin="live", attendance=attendance, **attempt)
    shown.submissions.create(origin="after_class", **attempt)
    withdrawn.submissions.create(origin="live", attendance=attendance, **attempt)
    room.end()
    operator = Client()
    operator.force_login(teacher)
    queue = reverse("live-class-submissions", args=[room.pk])
    assert [row["marks"] for row in operator.get(queue).context["rows"]] == ["2 / 2"]
    after_class = reverse("after-class-submissions")
    filters = {"batch": batch.pk, "class": room.pk, "verdict": "reviewed"}
    assert [row["marks"] for row in operator.get(after_class, filters).context["rows"]] == ["1 / 2"]
    assert not operator.get(after_class, {**filters, "class": room.pk + 1}).context["rows"]
    student_client = Client()
    student_join(student_client, room, student.roll_number)
    history = student_client.get(reverse("students:class-history", args=[room.code])).content
    live_url = reverse("students:class-result", args=[room.code, "live"])
    after_url = reverse("students:class-result", args=[room.code, "after_class"])
    assert f'href="{live_url}"'.encode() in history
    assert f'href="{after_url}"'.encode() in history
    assert b"Live" in history
    assert b"After class" in history
    assert b"Live results" not in history
    assert b"After-class results" not in history
    review = reverse("challenge-review", args=[live.pk])
    response = operator.get(review)
    assert [row["question"].title for row in response.context["rows"]] == ["Shown", "Withdrawn"]
    without_csrf = Client(enforce_csrf_checks=True)
    without_csrf.force_login(teacher)
    assert without_csrf.post(review, {
        "token": response.context["token"], "action": "publish",
    }).status_code == 403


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

    review = reverse("exams:student-review", args=[exam.pk, participant.pk])
    assert operator.get(review).status_code == 404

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
    operator.post(reverse("exams:end", args=[exam.pk]))
    assert save_review(operator, review, "correct").status_code == 302
    result = operator.get(reverse("exams:api-submissions", args=[exam.pk])).json()
    assert result["participants"][0]["answered_count"] == 1
    assert result["participants"][0]["correct_count"] == 1


def test_exam_review_groups_answers_and_hides_unpublished_results(classroom):
    teacher, batch, _ = classroom
    ada = batch.students.create(roll_number="R01", name="Ada")
    grace = batch.students.create(roll_number="R02", name="Grace")
    fellow, student, operator = Client(), Client(), Client()
    operator.force_login(teacher)
    exam = Exam.objects.create(teacher=teacher, batch=batch, title="Exam review")
    exam.publish_and_start()
    student_join(student, exam, ada.roll_number)
    student_join(fellow, exam, grace.roll_number)
    participant = exam.participants.get(student=ada)
    first = exam.questions.create(title="First", order=1)
    first.test_cases.create(input_data="in1", expected_output="out1")
    first.test_cases.create(input_data="secret", expected_output="hidden", is_hidden=True)
    second = exam.questions.create(title="Second", order=2)
    blank = exam.questions.create(title="Blank", order=3)
    blank.test_cases.create(input_data="", expected_output="blank-out")
    for question, code in [(first, "print('first')\nprint(42)"), (second, "print('second')"),
                           (blank, "")]:
        participant.submissions.create(question=question, language="python", code=code)
    operator.post(reverse("exams:end", args=[exam.pk]))

    queue = reverse("exams:submission-list", args=[exam.pk])
    rows = operator.get(queue, {"verdict": "pending"}).context["rows"]
    assert [(row["student"].name, row["marks"]) for row in rows] == [("Ada", "Pending")]
    assert not operator.get(queue, {"verdict": "reviewed"}).context["rows"]
    review = rows[0]["url"]
    result = reverse("students:exam-result", args=[exam.code])
    assert fellow.get(result).context["marks"] == "Not submitted"
    assert b"print(&#x27;first&#x27;)" not in fellow.get(result).content
    assert student.get(review).status_code == 302
    assert student.post(result, {"action": "correct"}).status_code == 405
    assert b"print(&#x27;second&#x27;)" not in student.get(result).content
    blank_review = operator.get(f"{review}?question={blank.pk}")
    assert blank_review.context["answer"] is None
    assert blank_review.context["first_pending_question_id"] == first.pk
    assert blank_review.context["ended"] is True
    assert blank_review.context["cases_data"] == {
        "consoleCases": [{"stdin": "", "expected": "blank-out"}]
    }
    student_first = student.get(result)
    assert student_first.context["editor_data"]["runner"] is None
    assert student_first.context["cases_data"] == {
        "consoleCases": [{"stdin": "in1", "expected": "out1"}]
    }
    assert b"secret" not in student_first.content
    assert save_review(operator, review, "publish").status_code == 409
    invalid = save_review(operator, review, "comment", line=9, comment="Out of range")
    assert invalid.status_code == 400
    saved = save_review(operator, review, "comment", line=2, comment="<b>Use a name</b>")
    assert saved.status_code == 302
    assert save_review(operator, review, "correct").status_code == 302
    assert save_review(operator, f"{review}?question={second.pk}", "incorrect").status_code == 302
    assert operator.get(queue, {"verdict": "reviewed"}).context["rows"][0]["marks"] == "1 / 3"
    assert student.get(result).context["editor_data"]["comments"] == []
    assert student.get(result).context["selected_status"] == "Pending"
    dashboard = reverse("students:dashboard", query={"history": "exams"})
    assert student.get(dashboard).context["exam_rows"][0][1] == "Pending"
    assert save_review(operator, review, "publish").status_code == 302
    assert student.get(dashboard).context["exam_rows"][0][1] == "1 / 3"
    response = student.get(result)
    assert response.context["selected_status"] == "Correct"
    assert response.context["editor_data"]["comments"] == [{"line": 2, "text": "<b>Use a name</b>"}]
    assert b"<b>Use a name</b>" not in response.content
    assert save_review(operator, review, "comment", line=1, comment="Follow-up").status_code == 302
    assert student.get(result).context["editor_data"]["comments"] == []
    json_review = operator.get(review)
    json_comment = operator.post(
        review,
        {
            "action": "comment",
            "token": json_review.context["token"],
            "answer": json_review.context["answer"].pk,
            "line": 1,
            "comment": "Async note",
        },
        headers={"Accept": "application/json"},
    )
    assert json_comment.status_code == 200
    assert json_comment.json()["comments"][-1] == {"line": 1, "text": "Async note"}
    assert json_comment.json()["token"] != json_review.context["token"]
    edited = operator.post(
        review,
        {
            "action": "edit_comment",
            "token": json_comment.json()["token"],
            "answer": json_review.context["answer"].pk,
            "index": 2,
            "comment": "Edited note",
        },
        headers={"Accept": "application/json"},
    )
    assert edited.status_code == 200
    assert edited.json()["comments"][2] == {"line": 1, "text": "Edited note"}
    bad_edit = operator.post(
        review,
        {
            "action": "edit_comment",
            "token": edited.json()["token"],
            "answer": json_review.context["answer"].pk,
            "index": 99,
            "comment": "Missing",
        },
        headers={"Accept": "application/json"},
    )
    assert bad_edit.status_code == 400
    deleted = operator.post(
        review,
        {
            "action": "delete_comment",
            "token": edited.json()["token"],
            "answer": json_review.context["answer"].pk,
            "index": 2,
        },
        headers={"Accept": "application/json"},
    )
    assert deleted.status_code == 200
    assert len(deleted.json()["comments"]) == 2
    assert save_review(operator, review, "publish").status_code == 302
    assert len(student.get(result).context["editor_data"]["comments"]) == 2
    published_review = operator.get(review)
    json_incorrect = operator.post(
        review,
        {
            "action": "incorrect",
            "token": published_review.context["token"],
            "answer": published_review.context["answer"].pk,
        },
        headers={"Accept": "application/json"},
    )
    assert json_incorrect.status_code == 200
    assert json_incorrect.json() == {
        "verdict": "incorrect",
        "verdict_label": "Incorrect",
        "marks": "0 / 3",
        "token": json_incorrect.json()["token"],
        "published": False,
        "ready": True,
        "ended": True,
        "first_pending_question_id": None,
    }
    assert json_incorrect.json()["token"] != published_review.context["token"]
    assert operator.post(
        review,
        {
            "action": "correct",
            "token": published_review.context["token"],
            "answer": published_review.context["answer"].pk,
        },
        headers={"Accept": "application/json"},
    ).status_code == 409
    assert student.get(result).context["editor_data"]["comments"] == []
    assert student.get(dashboard).context["exam_rows"][0][1] == "Pending"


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
    assert resp_activated.status_code == 200
    assert mail.outbox[-1].to == [account.email]
    password_reset = browser.post(
        setup_url,
        {"code": read_code(), "password": NEW_PASSWORD, "confirm_password": NEW_PASSWORD},
        headers=ajax_headers,
    )
    assert password_reset.status_code == 200
    assert password_reset.json() == {"ok": True, "redirect": reverse("students:login")}
    account.refresh_from_db()
    assert check_password(NEW_PASSWORD, account.password)
    assert account.session_version == 2


@pytest.fixture
def reset_student(classroom):
    _, batch, _ = classroom
    batch.setup_token = "reset-batch"
    batch.save(update_fields=["setup_token"])
    account = StudentAccount.objects.create(
        email="reset@example.test", password=make_password(PASSWORD),
    )
    student = batch.students.create(
        roll_number="R10", name="Ada", email=account.email, account=account,
    )
    return batch, student, account


@pytest.mark.parametrize("method", ["edit", "csv"])
def test_corrected_student_email_can_verify_again_without_losing_history(reset_student, method):
    batch, student, old_account = reset_student
    room = LabClass.objects.create(
        teacher=batch.teacher, batch=batch, name="Completed class", status=ClassStatus.ENDED,
    )
    attendance = Attendance.objects.create(
        lab_class=room, student=student, roll_number=student.roll_number, name=student.name,
    )
    setup = reverse("students:setup", args=[batch.setup_token])
    browser = Client()
    browser.post(setup, {"action": "send", "email": student.email})
    previous_code = read_code()
    teacher = Client()
    teacher.force_login(batch.teacher)
    new_email = "corrected@example.test"
    if method == "edit":
        changed = teacher.post(reverse("batch-student-edit", args=[batch.pk, student.pk]), {
            "roll_number": student.roll_number, "name": student.name, "email": new_email,
        })
    else:
        content = f"roll,name,email\n{student.roll_number},{student.name},{new_email}\n".encode()
        changed = teacher.post(reverse("batch-roster-upload", args=[batch.pk]), {
            "roster": SimpleUploadedFile("roster.csv", content),
        })
    assert changed.status_code == 302
    assert new_email.encode() in teacher.get(reverse("batch-detail", args=[batch.pk])).content
    payload = {"password": NEW_PASSWORD, "confirm_password": NEW_PASSWORD}
    headers = {"accept": "application/json"}
    rejected = browser.post(setup, {**payload, "code": previous_code}, headers=headers)
    assert rejected.status_code == 400
    assert browser.post(
        setup, {"action": "send", "email": new_email}, headers=headers,
    ).status_code == 200
    assert mail.outbox[-1].to == [new_email]
    activated = browser.post(setup, {**payload, "code": read_code()}, headers=headers)
    assert activated.json() == {"ok": True, "redirect": reverse("students:dashboard")}
    student.refresh_from_db()
    assert student.account is not None
    assert student.account.email == new_email
    assert student.account_id != old_account.pk
    assert check_password(NEW_PASSWORD, student.account.password)
    old_account.refresh_from_db()
    assert old_account.email == "reset@example.test"
    assert check_password(PASSWORD, old_account.password)
    attendance.refresh_from_db()
    assert attendance.student_id == student.pk
    history = browser.get(reverse("students:class-history", args=[room.code]))
    assert history.status_code == 200
    assert b"Completed class" in history.content


def test_student_email_correction_requires_owning_teacher(reset_student):
    batch, student, account = reset_student
    outsider = Client()
    outsider.force_login(User.objects.create_user("outsider", is_teacher=True))
    response = outsider.post(reverse("batch-student-edit", args=[batch.pk, student.pk]), {
        "roll_number": student.roll_number, "name": student.name, "email": "different@example.test",
    })
    assert response.status_code == 404
    student.refresh_from_db()
    assert student.email == account.email
    assert student.account_id == account.pk


@pytest.mark.parametrize("failure", [
    "wrong_code", "expired_code", "exhausted_attempts", "other_browser", "weak_password",
])
def test_setup_reset_requires_valid_email_proof_and_password(reset_student, failure):
    batch, student, account = reset_student
    setup = reverse("students:setup", args=[batch.setup_token])
    browser = Client()
    browser.post(setup, {"action": "send", "email": student.email})
    payload = {"code": read_code(), "password": NEW_PASSWORD, "confirm_password": NEW_PASSWORD}
    if failure == "wrong_code":
        payload["code"] = "000001" if payload["code"] == "000000" else "000000"
    elif failure == "expired_code":
        StudentSetupCode.objects.filter(student=student).update(
            expires_at=timezone.now() - timedelta(seconds=1),
        )
    elif failure == "exhausted_attempts":
        StudentSetupCode.objects.filter(student=student).update(attempts=CODE_ATTEMPTS)
    elif failure == "other_browser":
        browser = Client()
    else:
        payload.update(password="password", confirm_password="password")
    response = browser.post(setup, payload, headers={"accept": "application/json"})
    assert response.status_code == 400
    account.refresh_from_db()
    assert check_password(PASSWORD, account.password)
    assert account.session_version == 1
    assert StudentSetupCode.objects.filter(student=student).exists()


@pytest.mark.parametrize("change", ["inactive", "banned", "email", "setup_link"])
def test_setup_reset_rechecks_roster_and_link_after_sending_code(reset_student, change):
    batch, student, account = reset_student
    setup = reverse("students:setup", args=[batch.setup_token])
    browser = Client()
    browser.post(setup, {"action": "send", "email": student.email})
    payload = {"code": read_code(), "password": NEW_PASSWORD, "confirm_password": NEW_PASSWORD}
    if change == "inactive":
        student.is_enrolled = False
        student.save(update_fields=["is_enrolled"])
    elif change == "banned":
        BannedRoll.ban(batch, student.roll_number, created_by=batch.teacher)
    elif change == "email":
        student.email = "changed@example.test"
        student.save(update_fields=["email"])
    else:
        batch.setup_token = "replaced-link"
        batch.save(update_fields=["setup_token"])
    response = browser.post(setup, payload, headers={"accept": "application/json"})
    assert response.status_code == (404 if change == "setup_link" else 400)
    account.refresh_from_db()
    assert check_password(PASSWORD, account.password)
    assert account.session_version == 1


def test_setup_reset_resend_invalidates_previous_code(reset_student, monkeypatch):
    batch, student, account = reset_student
    codes = iter([123456, 654321])
    monkeypatch.setattr("accounts.student_auth.secrets.randbelow", lambda _: next(codes))
    browser = Client()
    setup = reverse("students:setup", args=[batch.setup_token])
    browser.post(setup, {"action": "send", "email": student.email})
    previous_code = read_code()
    browser.post(setup, {"action": "send", "email": student.email})
    payload = {"password": NEW_PASSWORD, "confirm_password": NEW_PASSWORD}
    headers = {"accept": "application/json"}
    rejected = browser.post(setup, {**payload, "code": previous_code}, headers=headers)
    assert rejected.status_code == 400
    account.refresh_from_db()
    assert check_password(PASSWORD, account.password)
    assert browser.post(setup, {**payload, "code": read_code()}, headers=headers).status_code == 200
    account.refresh_from_db()
    assert check_password(NEW_PASSWORD, account.password)


def test_setup_reset_failed_delivery_does_not_change_password(reset_student, monkeypatch):
    batch, student, account = reset_student

    def failed_delivery(*args, **kwargs):
        raise SMTPException("Delivery unavailable")

    monkeypatch.setattr("accounts.student_auth.send_mail", failed_delivery)
    browser = Client()
    response = browser.post(
        reverse("students:setup", args=[batch.setup_token]),
        {"action": "send", "email": student.email},
        headers={"accept": "application/json"},
    )
    assert response.status_code == 400
    assert "Email delivery is unavailable" in response.json()["error"]
    assert "student_setup" not in browser.session
    assert not StudentSetupCode.objects.filter(student=student).exists()
    account.refresh_from_db()
    assert check_password(PASSWORD, account.password)
    assert account.session_version == 1


def test_setup_reset_invalidates_previously_issued_reset_link(reset_student):
    batch, student, account = reset_student
    token = "previously-issued-token"
    account.reset_digest = hashlib.sha256(token.encode()).hexdigest()
    account.reset_expires_at = timezone.now() + timedelta(hours=1)
    account.save(update_fields=["reset_digest", "reset_expires_at"])
    browser = Client()
    legacy_link = reverse("students:reset", args=[account.pk, token])
    assert browser.get(legacy_link).status_code == 200
    setup = reverse("students:setup", args=[batch.setup_token])
    browser.post(setup, {"action": "send", "email": student.email})
    browser.post(setup, {
        "code": read_code(), "password": NEW_PASSWORD, "confirm_password": NEW_PASSWORD,
    })
    assert browser.get(legacy_link).status_code == 410
    account.refresh_from_db()
    assert account.reset_digest == ""
    assert account.reset_expires_at is None


def test_student_dashboard_ui_layout_and_active_session_card(reset_student):
    batch, student, account = reset_student
    room = LabClass.objects.create(
        teacher=batch.teacher, batch=batch, name="OS Kernel Lab", status=ClassStatus.ACTIVE,
    )
    browser = Client()
    session = browser.session
    session["student_account"] = {"id": account.pk, "version": account.session_version}
    session.save()

    response = browser.get(reverse("students:dashboard"))
    assert response.status_code == 200
    content = response.content.decode()

    assert ">My dashboard</a>" not in content
    assert f"{student.name} · {batch.name}" in content
    assert "live-banner" in content
    assert "Live now" in content
    assert "OS Kernel Lab" in content
    assert f"#{room.code}" in content
    assert f'href="{reverse("classes:join", args=[room.code])}"' in content
    assert "Join Class" in content
    assert f"OS Kernel Lab · {batch.name}" not in content
    assert 'class="form-input room-code-field"' in content
    assert f">{account.email}</span>" in content
    assert f"Roll: {student.roll_number}" in content
    assert "Log Out" in content
    assert "fa-right-from-bracket" in content


def test_student_cannot_join_class_from_another_batch(reset_student):
    batch, student, account = reset_student
    teacher = batch.teacher
    other_batch = Batch.objects.create(teacher=teacher, name="Other Batch 2026")
    other_room = LabClass.objects.create(
        teacher=teacher, batch=other_batch, name="Compiler Lab", status=ClassStatus.ACTIVE,
    )
    browser = Client()
    session = browser.session
    session["student_account"] = {"id": account.pk, "version": account.session_version}
    session.save()

    dashboard = browser.get(reverse("students:dashboard"))
    assert dashboard.status_code == 200
    assert "Compiler Lab" not in dashboard.content.decode()

    response = browser.get(reverse("classes:join", args=[other_room.code]))
    assert response.status_code == 403
    assert b"This class is unavailable to your account." in response.content

    post_resp = browser.post(
        reverse("classes:join-by-code"), {"code": other_room.code}, follow=True,
    )
    assert post_resp.status_code == 403
    assert b"This class is unavailable to your account." in post_resp.content

