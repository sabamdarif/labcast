# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Tests for the coding exams feature."""

import json

import pytest
from django.urls import reverse

from accounts.models import User
from classes.models import Batch, BatchStudent
from exams.models import (
    Exam,
    ExamInfraction,
    ExamParticipant,
    ExamQuestion,
    ExamStatus,
    ExamSubmission,
    InfractionType,
    ParticipantStatus,
    QuestionTestCase,
)
from security.models import BannedRoll
from tests.conftest import student_join


@pytest.fixture
def teacher():
    return User.objects.create_user("prof_exam", password="password123", is_teacher=True)


@pytest.fixture
def other_teacher():
    return User.objects.create_user("prof_other", password="password123", is_teacher=True)


@pytest.fixture
def batch(teacher):
    b = Batch.objects.create(teacher=teacher, name="2025-29")
    BatchStudent.objects.create(batch=b, roll_number="21BCS001", name="Alice Smith")
    BatchStudent.objects.create(batch=b, roll_number="21BCS002", name="Bob Jones")
    return b


@pytest.mark.django_db
def test_exam_creation_and_defaults(client, teacher, batch):
    client.force_login(teacher)
    url = reverse("exams:create", kwargs={"batch_pk": batch.pk})
    resp = client.post(
        url,
        {
            "title": "DSA Midterm Lab",
            "semester": 3,
            "languages": ["python", "cpp"],
        },
    )
    assert resp.status_code == 302

    exam = Exam.objects.filter(batch=batch).first()
    assert exam is not None
    assert exam.title == "DSA Midterm Lab"
    assert exam.status == ExamStatus.DRAFT
    assert exam.code is None
    assert exam.allowed_languages == ["python", "cpp"]
    assert exam.semester == 3


@pytest.mark.django_db
def test_exam_creation_without_title_uses_current_date(client, teacher, batch):
    client.force_login(teacher)
    url = reverse("exams:create", kwargs={"batch_pk": batch.pk})
    resp = client.post(
        url,
        {
            "title": "",
            "semester": 3,
            "languages": ["python"],
        },
    )
    assert resp.status_code == 302

    exam = Exam.objects.filter(batch=batch).first()
    assert exam is not None
    assert len(exam.title) > 0
    assert exam.created_at.strftime("%b %d") in exam.title
    assert exam.status == ExamStatus.DRAFT


@pytest.mark.django_db
def test_exam_builder_view_renders_valid_json(client, teacher, batch):
    client.force_login(teacher)
    exam = Exam.objects.create(
        teacher=teacher,
        batch=batch,
        title="Python Quiz",
        allowed_languages=["python", "c"],
    )
    url = reverse("exams:builder", kwargs={"pk": exam.pk})
    resp = client.get(url)
    assert resp.status_code == 200
    content = resp.content.decode("utf-8")
    assert "window.EXAM_DATA = {" in content
    assert 'id="exam-languages" type="application/json">["python", "c"]' in content
    assert 'id="exam-questions" type="application/json">[]' in content
    assert "{{allowed_languages_json" not in content
    assert "{{questions_json" not in content


@pytest.mark.django_db
def test_author_question_and_test_cases(client, teacher, batch):
    client.force_login(teacher)
    exam = Exam.objects.create(
        teacher=teacher,
        batch=batch,
        title="Python Quiz",
        allowed_languages=["python"],
    )

    api_url = reverse("exams:api-question", kwargs={"pk": exam.pk})
    payload = {
        "title": "Reverse Array",
        "description_markdown": "Reverse array of numbers",
        "test_cases": [
            {
                "input_data": "1 2 3",
                "expected_output": "3 2 1",
                "is_hidden": False,
            },
            {
                "input_data": "5 4",
                "expected_output": "4 5",
                "is_hidden": True,
            },
        ],
    }

    resp = client.post(
        api_url,
        data=json.dumps(payload),
        content_type="application/json",
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    q_id = data["question"]["id"]

    q = ExamQuestion.objects.get(pk=q_id)
    assert q.title == "Reverse Array"
    assert q.test_cases.count() == 2
    assert q.test_cases.filter(is_hidden=True).count() == 1


@pytest.mark.django_db
def test_author_leetcode_style_question_with_parameters(client, teacher, batch):
    client.force_login(teacher)
    exam = Exam.objects.create(
        teacher=teacher,
        batch=batch,
        title="LeetCode TwoSum Exam",
        allowed_languages=["python", "cpp", "java", "c"],
    )

    api_url = reverse("exams:api-question", kwargs={"pk": exam.pk})
    payload = {
        "title": "1. Two Sum",
        "description_markdown": "Given array nums and target integer...",
        "function_name": "twoSum",
        "return_type": "list[int]",
        "takes_input": True,
        "parameters": [
            {"name": "nums", "type": "list[int]"},
            {"name": "target", "type": "int"},
        ],
        "starter_code": {
            "python": (
                "class Solution:\n"
                "    def twoSum(self, nums: list[int], target: int) -> list[int]:\n"
                "        pass\n"
            ),
            "cpp": (
                "class Solution {\n"
                "public:\n"
                "    vector<int> twoSum(vector<int>& nums, int target) {\n"
                "        \n"
                "    }\n"
                "};\n"
            ),
        },
        "test_cases": [
            {
                "input_params": {"nums": "[2,7,11,15]", "target": "9"},
                "expected_output": "[0,1]",
                "is_hidden": False,
            },
            {
                "input_params": {"nums": "[3,2,4]", "target": "6"},
                "expected_output": "[1,2]",
                "is_hidden": True,
            },
        ],
    }

    resp = client.post(api_url, data=json.dumps(payload), content_type="application/json")
    assert resp.status_code == 200
    res_data = resp.json()
    assert res_data["status"] == "ok"
    q_data = res_data["question"]
    assert q_data["function_name"] == "twoSum"
    assert q_data["return_type"] == "list[int]"
    assert q_data["takes_input"] is True
    assert len(q_data["parameters"]) == 2
    assert q_data["parameters"][0]["name"] == "nums"
    assert q_data["test_cases"][0]["input_params"] == {"nums": "[2,7,11,15]", "target": "9"}
    assert q_data["test_cases"][0]["expected_output"] == "[0,1]"


@pytest.mark.django_db
def test_author_question_without_inputs(client, teacher, batch):
    client.force_login(teacher)
    exam = Exam.objects.create(
        teacher=teacher,
        batch=batch,
        title="Basic Print Exam",
        allowed_languages=["python"],
    )

    api_url = reverse("exams:api-question", kwargs={"pk": exam.pk})
    payload = {
        "title": "Print Hello World",
        "description_markdown": "Output the string Hello World",
        "function_name": "printHelloWorld",
        "return_type": "void",
        "takes_input": False,
        "parameters": [],
        "starter_code": {
            "python": "class Solution:\n    def printHelloWorld(self) -> None:\n        pass\n"
        },
        "test_cases": [
            {
                "input_params": {},
                "expected_output": "Hello World",
                "is_hidden": False,
            }
        ],
    }

    resp = client.post(api_url, data=json.dumps(payload), content_type="application/json")
    assert resp.status_code == 200
    res_data = resp.json()
    q_data = res_data["question"]
    assert q_data["takes_input"] is False
    assert q_data["parameters"] == []
    assert q_data["test_cases"][0]["expected_output"] == "Hello World"


@pytest.mark.django_db
def test_publish_validation_and_start(client, teacher, batch):
    client.force_login(teacher)
    exam = Exam.objects.create(teacher=teacher, batch=batch, title="Algorithm Test")

    publish_url = reverse("exams:publish", kwargs={"pk": exam.pk})

    resp = client.post(publish_url)
    assert resp.status_code == 302
    exam.refresh_from_db()
    assert exam.status == ExamStatus.DRAFT

    q = ExamQuestion.objects.create(exam=exam, title="Q1", description_markdown="Test")
    resp = client.post(publish_url)
    exam.refresh_from_db()
    assert exam.status == ExamStatus.DRAFT

    QuestionTestCase.objects.create(question=q, order=1, expected_output="42")
    resp = client.post(publish_url)
    assert resp.status_code == 302
    exam.refresh_from_db()
    assert exam.status == ExamStatus.ACTIVE
    assert exam.started_at is not None
    assert exam.code is not None
    assert len(exam.code) == 6


@pytest.mark.django_db
def test_student_join_by_pin_unified(client, batch):
    exam = Exam.objects.create(
        teacher=batch.teacher,
        batch=batch,
        title="Live Exam",
        status=ExamStatus.ACTIVE,
    )

    resp = student_join(client, exam, "21BCS001")
    assert resp.status_code == 200

    p = ExamParticipant.objects.filter(exam=exam, roll_number="21BCS001").first()
    assert p is not None
    assert p.name == "Alice Smith"
    assert p.status == ParticipantStatus.IN_PROGRESS

    resp_invalid = student_join(client, exam, "UNKNOWN999")
    assert resp_invalid.status_code == 403

    BannedRoll.ban(batch, "21BCS002", reason="Disciplinary", created_by=batch.teacher)
    resp_banned = student_join(client, exam, "21BCS002")
    assert resp_banned.status_code == 403


@pytest.mark.django_db
def test_student_submit_and_finish_exam(client, batch):
    exam = Exam.objects.create(
        teacher=batch.teacher, batch=batch, title="Live Exam", status=ExamStatus.ACTIVE,
    )
    question = ExamQuestion.objects.create(exam=exam, title="Q1", description_markdown="Task")
    student_join(client, exam, "21BCS001")
    participant = exam.participants.get(roll_number="21BCS001")
    url = reverse("exams:submit-api", kwargs={"code": exam.code})
    payload = {
        "question_id": question.pk, "language": "python", "code": "print(10)",
    }
    draft = {**payload, "action": "draft", "code": "print(11)"}
    assert client.post(url, draft, content_type="application/json").status_code == 200
    assert participant.drafts.get().code == "print(11)"
    submit = {**payload, "action": "submit", "code": "print(42)", "browser_check": "no_cases"}
    assert client.post(url, submit, content_type="application/json").status_code == 200
    assert participant.submissions.get().code == "print(42)"
    client.post(reverse("exams:finish", kwargs={"code": exam.code}))
    participant.refresh_from_db()
    assert participant.status == ParticipantStatus.SUBMITTED


@pytest.mark.django_db
def test_teacher_monitoring_and_csv_export(client, teacher, batch):
    client.force_login(teacher)
    exam = Exam.objects.create(
        teacher=teacher,
        batch=batch,
        title="Graded Exam",
        status=ExamStatus.ACTIVE,
    )
    q1 = ExamQuestion.objects.create(exam=exam, order=1, title="Q1", description_markdown="Task")
    QuestionTestCase.objects.create(question=q1, order=1, expected_output="OK")

    student = batch.students.first()
    assert student is not None
    p = ExamParticipant.objects.create(
        exam=exam,
        student=student,
        roll_number=student.roll_number,
        name=student.name,
    )
    ExamSubmission.objects.create(
        participant=p,
        question=q1,
        language="python",
        code="print('OK')",
    )

    poll_url = reverse("exams:api-submissions", kwargs={"pk": exam.pk})
    resp_poll = client.get(poll_url)
    assert resp_poll.status_code == 200
    data = resp_poll.json()
    assert data["joined_count"] == 1
    assert data["participants"][0]["answered_count"] == 1
    assert data["participants"][0]["correct_count"] == 0

    monitor_url = reverse("exams:monitor", kwargs={"pk": exam.pk})
    resp_monitor = client.get(monitor_url)
    assert resp_monitor.status_code == 200
    monitor_html = resp_monitor.content.decode("utf-8")
    assert f"var examId = {exam.pk};" in monitor_html
    assert "{{exam.pk}" not in monitor_html
    assert "copyExamUrl()" in monitor_html

    export_url = reverse("exams:export", kwargs={"pk": exam.pk})
    resp_csv = client.get(export_url)
    assert resp_csv.status_code == 200
    assert resp_csv["Content-Type"] == "text/csv"
    content = resp_csv.content.decode("utf-8")
    assert "Roll Number,Student Name" in content
    assert "Flags" in content
    assert student.roll_number in content


@pytest.mark.django_db
def test_student_infraction_logging_and_throttling(client, teacher, batch):
    exam = Exam.objects.create(
        teacher=teacher,
        batch=batch,
        title="Anti-Cheat Test",
        status=ExamStatus.ACTIVE,
        code="998877",
    )
    student = batch.students.first()
    assert student is not None
    participant = ExamParticipant.objects.create(
        exam=exam,
        student=student,
        roll_number=student.roll_number,
        name=student.name,
    )

    url = reverse("exams:infraction-api", kwargs={"code": exam.code})

    resp = client.post(
        url,
        data=json.dumps({"event_type": "TAB_SWITCH", "detail": "Switched tab"}),
        content_type="application/json",
    )
    assert resp.status_code == 401

    student_join(client, exam, participant.roll_number)

    resp_invalid = client.post(
        url,
        data=json.dumps({"detail": "Missing type"}),
        content_type="application/json",
    )
    assert resp_invalid.status_code == 400

    resp_unknown = client.post(
        url,
        data=json.dumps({"event_type": "HACK_ATTEMPT", "detail": "Invalid"}),
        content_type="application/json",
    )
    assert resp_unknown.status_code == 400

    resp1 = client.post(
        url,
        data=json.dumps({"event_type": "RIGHT_CLICK_ATTEMPT", "detail": "Right-clicked"}),
        content_type="application/json",
    )
    assert resp1.status_code == 200
    assert resp1.json()["status"] == "ok"
    assert resp1.json()["infraction_count"] == 1
    assert participant.infractions.count() == 1

    resp2 = client.post(
        url,
        data=json.dumps({"event_type": "RIGHT_CLICK_ATTEMPT", "detail": "Right-clicked again"}),
        content_type="application/json",
    )
    assert resp2.status_code == 200
    assert resp2.json()["infraction_count"] == 1
    assert participant.infractions.count() == 1

    participant.mark_submitted()
    resp_sub = client.post(
        url,
        data=json.dumps({"event_type": "FULLSCREEN_EXIT", "detail": "Exited after submit"}),
        content_type="application/json",
    )
    assert resp_sub.status_code == 400


@pytest.mark.django_db
def test_teacher_infractions_api_and_monitor(client, teacher, other_teacher, batch):
    exam = Exam.objects.create(
        teacher=teacher,
        batch=batch,
        title="Proctored Test",
        status=ExamStatus.ACTIVE,
        code="123456",
    )
    student = batch.students.first()
    assert student is not None
    participant = ExamParticipant.objects.create(
        exam=exam,
        student=student,
        roll_number=student.roll_number,
        name=student.name,
    )
    ExamInfraction.objects.create(
        participant=participant,
        event_type="FULLSCREEN_EXIT",
        detail="Exited full screen mode",
    )
    ExamInfraction.objects.create(
        participant=participant,
        event_type="DEVTOOLS_ATTEMPT",
        detail="Attempted shortcut: F12",
    )

    client.force_login(teacher)

    poll_url = reverse("exams:api-submissions", kwargs={"pk": exam.pk})
    resp_poll = client.get(poll_url)
    assert resp_poll.status_code == 200
    data = resp_poll.json()
    assert data["participants"][0]["infraction_count"] == 2

    detail_url = reverse(
        "exams:api-student-infractions",
        kwargs={"pk": exam.pk, "participant_id": participant.pk},
    )
    resp_detail = client.get(detail_url)
    assert resp_detail.status_code == 200
    detail_data = resp_detail.json()
    assert detail_data["roll_number"] == student.roll_number
    assert detail_data["infraction_count"] == 2
    assert len(detail_data["infractions"]) == 2
    assert detail_data["infractions"][0]["event_type"] in ["FULLSCREEN_EXIT", "DEVTOOLS_ATTEMPT"]

    client.force_login(other_teacher)
    resp_forbidden = client.get(detail_url)
    assert resp_forbidden.status_code == 404


@pytest.mark.django_db
def test_workspace_view_exposes_infraction_status(client, teacher, batch):
    exam = Exam.objects.create(
        teacher=teacher,
        batch=batch,
        title="Exam Workspace Test",
        status=ExamStatus.ACTIVE,
        code="654321",
    )
    student = batch.students.first()
    assert student is not None
    participant = ExamParticipant.objects.create(
        exam=exam,
        student=student,
        roll_number=student.roll_number,
        name=student.name,
    )
    ExamInfraction.objects.create(
        participant=participant,
        event_type="TAB_SWITCH",
        detail="Tab switched",
    )

    student_join(client, exam, participant.roll_number)

    url = reverse("exams:workspace", kwargs={"code": exam.code})
    resp = client.get(url)
    assert resp.status_code == 200
    assert resp.context["has_infractions"] is True
    assert resp.context["infraction_count"] == 1
    content = resp.content.decode("utf-8")
    assert "exam-infraction-active" in content
    assert 'id="fullscreen-barrier-modal"' in content
    expected_barrier = (
        'id="fullscreen-barrier-modal" class="modal-overlay"\n'
        '  style="display: flex;'
    )
    assert expected_barrier in content

    participant.is_locked = True
    participant.lock_reason = "Test lock"
    participant.save(update_fields=["is_locked", "lock_reason"])
    resp_locked = client.get(url)
    content_locked = resp_locked.content.decode("utf-8")
    expected_locked_barrier = (
        'id="fullscreen-barrier-modal" class="modal-overlay"\n'
        '  style="display: none;'
    )
    assert expected_locked_barrier in content_locked


@pytest.mark.django_db
def test_exam_lockout_teacher_unlock_and_force_submit(client, teacher, batch):
    from django.test import Client

    exam = Exam.objects.create(
        teacher=teacher, batch=batch, title="Lockout Test", status=ExamStatus.ACTIVE,
    )
    student_join(client, exam, "21BCS001")
    participant = exam.participants.get(roll_number="21BCS001")
    event = reverse("exams:infraction-api", kwargs={"code": exam.code})
    response = client.post(event, {"event_type": "FULLSCREEN_EXIT"},
                           content_type="application/json")
    assert response.status_code == 200
    payload = response.json()
    assert payload["is_locked"] is True
    assert 1 <= payload["lock_remaining_seconds"] <= 60

    operator = Client()
    operator.force_login(teacher)
    kwargs = {"pk": exam.pk, "participant_id": participant.pk}
    assert operator.post(reverse("exams:api-unlock-student", kwargs=kwargs)).status_code == 200
    participant.refresh_from_db()
    assert not participant.is_locked
    assert participant.lock_expires_at is None

    assert operator.post(reverse("exams:api-lock-student", kwargs=kwargs)).status_code == 200
    participant.refresh_from_db()
    assert participant.is_locked
    assert participant.lock_expires_at is not None
    assert operator.post(reverse("exams:api-unlock-student", kwargs=kwargs)).status_code == 200
    participant.refresh_from_db()
    assert not participant.is_locked
    assert participant.lock_expires_at is None
    assert operator.post(reverse("exams:api-force-submit", kwargs=kwargs)).status_code == 200
    participant.refresh_from_db()
    assert participant.status == ParticipantStatus.SUBMITTED


@pytest.mark.django_db
def test_exam_end_auto_submits_unsubmitted_students(client, teacher, batch):
    exam = Exam.objects.create(
        teacher=teacher,
        batch=batch,
        title="End Auto-Submit Test",
        status=ExamStatus.ACTIVE,
        code="665544",
    )
    ExamQuestion.objects.create(exam=exam, order=1, title="Q1")
    students = list(batch.students.all()[:2])
    student1 = students[0]
    student2 = students[1]
    p1 = ExamParticipant.objects.create(
        exam=exam,
        student=student1,
        roll_number=student1.roll_number,
        name=student1.name,
    )
    p2_locked = ExamParticipant.objects.create(
        exam=exam,
        student=student2,
        roll_number=student2.roll_number,
        name=student2.name,
        is_locked=True,
        lock_reason=(
            "You attempted to open another application or window, or exit full screen mode."
        ),
    )

    client.force_login(teacher)
    end_url = reverse("exams:end", kwargs={"pk": exam.pk})
    resp = client.post(end_url)
    assert resp.status_code == 302

    p1.refresh_from_db()
    p2_locked.refresh_from_db()
    assert p1.status == ParticipantStatus.SUBMITTED
    assert p2_locked.status == ParticipantStatus.SUBMITTED
    assert not p1.submissions.exists()
    assert not p2_locked.submissions.exists()


@pytest.mark.django_db
def test_exam_workspace_ui_elements(client, teacher, batch):
    exam = Exam.objects.create(
        teacher=teacher,
        batch=batch,
        title="UI UX Test Exam",
        status=ExamStatus.ACTIVE,
        code="998877",
    )
    student = batch.students.first()
    assert student is not None
    participant = ExamParticipant.objects.create(
        exam=exam,
        student=student,
        roll_number=student.roll_number,
        name=student.name,
    )
    student_join(client, exam, participant.roll_number)
    url = reverse("exams:workspace", kwargs={"code": exam.code})
    resp = client.get(url)
    assert resp.status_code == 200
    content = resp.content.decode("utf-8")
    assert 'id="btn-run-code"' in content
    assert "Run Sample" in content
    assert 'id="btn-submit-code"' in content
    assert 'id="btn-collapse-video"' in content
    assert 'id="btn-collapse-editor"' in content
    assert 'id="gutter-restore-btn"' in content
    assert 'id="compiler-download-overlay"' in content
    assert "js/leetcode_drawer.js" in content
    assert "js/test_evaluator.js" in content


@pytest.mark.django_db
def test_student_logout_during_active_exam_records_flag(client, teacher, batch):
    exam = Exam.objects.create(
        teacher=teacher,
        batch=batch,
        title="Logout Flag Exam",
        status=ExamStatus.ACTIVE,
        code="556677",
    )
    student = batch.students.first()
    assert student is not None
    assert student_join(client, exam, student.roll_number).status_code == 200
    participant = ExamParticipant.objects.get(exam=exam, student=student)

    resp = client.post(reverse("students:logout"))
    assert resp.status_code == 302

    participant.refresh_from_db()
    assert participant.left_at is not None
    assert participant.is_locked is True
    assert participant.lock_expires_at is not None
    infraction = participant.infractions.get()
    assert infraction.event_type == InfractionType.LOGOUT

    client.force_login(teacher)
    submissions_resp = client.get(reverse("exams:api-submissions", kwargs={"pk": exam.pk}))
    assert submissions_resp.status_code == 200
    row = submissions_resp.json()["participants"][0]
    assert row["infraction_count"] == 1
    assert row["is_left"] is True

    infractions_resp = client.get(
        reverse(
            "exams:api-student-infractions",
            kwargs={"pk": exam.pk, "participant_id": participant.pk},
        )
    )
    assert infractions_resp.status_code == 200
    assert infractions_resp.json()["infractions"][0]["event_type"] == InfractionType.LOGOUT

    monitor_resp = client.get(reverse("exams:monitor", kwargs={"pk": exam.pk}))
    assert monitor_resp.status_code == 200
    assert "1 Flag" in monitor_resp.content.decode("utf-8")


@pytest.mark.django_db
def test_student_logout_after_submit_or_exam_end_does_not_flag(client, teacher, batch):
    exam = Exam.objects.create(
        teacher=teacher,
        batch=batch,
        title="Submitted Logout Exam",
        status=ExamStatus.ACTIVE,
        code="445566",
    )
    student1, student2 = list(batch.students.order_by("roll_number")[:2])

    assert student_join(client, exam, student1.roll_number).status_code == 200
    p1 = ExamParticipant.objects.get(exam=exam, student=student1)
    p1.mark_submitted()
    assert client.post(reverse("students:logout")).status_code == 302
    assert not p1.infractions.exists()

    assert student_join(client, exam, student2.roll_number).status_code == 200
    p2 = ExamParticipant.objects.get(exam=exam, student=student2)
    exam.end()
    assert client.post(reverse("students:logout")).status_code == 302
    assert not p2.infractions.exists()


@pytest.mark.django_db
def test_monitor_clean_flag_alignment_markup(client, teacher, batch):
    exam = Exam.objects.create(
        teacher=teacher,
        batch=batch,
        title="Monitor Clean Flag Exam",
        status=ExamStatus.ACTIVE,
        code="334455",
    )
    student = batch.students.first()
    assert student is not None
    ExamParticipant.objects.create(
        exam=exam,
        student=student,
        roll_number=student.roll_number,
        name=student.name,
    )
    client.force_login(teacher)
    resp = client.get(reverse("exams:monitor", kwargs={"pk": exam.pk}))
    assert resp.status_code == 200
    html = resp.content.decode("utf-8")
    assert '<span class="flag-clean text-xs text-muted">' in html
    assert "btn-lock-student" in html


@pytest.mark.django_db
def test_right_click_does_not_lock_and_allows_subsequent_violation(client, teacher, batch):
    exam = Exam.objects.create(
        teacher=teacher,
        batch=batch,
        title="Right Click Exemption Exam",
        status=ExamStatus.ACTIVE,
        code="223344",
    )
    student = batch.students.first()
    assert student is not None
    assert student_join(client, exam, student.roll_number).status_code == 200
    participant = ExamParticipant.objects.get(exam=exam, student=student)

    url = reverse("exams:infraction-api", kwargs={"code": exam.code})
    r1 = client.post(
        url,
        data=json.dumps({"event_type": "RIGHT_CLICK_ATTEMPT", "detail": "Right click"}),
        content_type="application/json",
    )
    assert r1.status_code == 200
    assert r1.json()["is_locked"] is False
    assert r1.json()["lock_remaining_seconds"] is None
    participant.refresh_from_db()
    assert not participant.is_locked
    assert participant.lock_expires_at is None

    r2 = client.post(
        url,
        data=json.dumps({"event_type": "TAB_SWITCH", "detail": "Switched tab"}),
        content_type="application/json",
    )
    assert r2.status_code == 200
    assert r2.json()["is_locked"] is True
    assert 1 <= r2.json()["lock_remaining_seconds"] <= 60
    participant.refresh_from_db()
    assert participant.is_locked
    assert participant.lock_expires_at is not None
    assert participant.infractions.count() == 2


@pytest.mark.django_db
def test_violation_lock_auto_submits_drafts_after_one_minute(
    client, teacher, batch, django_capture_on_commit_callbacks, monkeypatch,
):
    from datetime import timedelta
    from unittest.mock import MagicMock

    from django.utils import timezone

    from exams.models import ExamDraft
    from exams.tasks import finalize_expired_lock

    mock_queue = MagicMock()
    monkeypatch.setattr("django_rq.get_queue", lambda name: mock_queue)

    exam = Exam.objects.create(
        teacher=teacher,
        batch=batch,
        title="Auto Submit Timer Exam",
        status=ExamStatus.ACTIVE,
        code="112233",
    )
    q = ExamQuestion.objects.create(exam=exam, order=1, title="Sum")
    student = batch.students.first()
    assert student is not None
    assert student_join(client, exam, student.roll_number).status_code == 200
    participant = ExamParticipant.objects.get(exam=exam, student=student)
    ExamDraft.objects.create(
        participant=participant, question=q, language="python", code="print(42)",
    )

    url = reverse("exams:infraction-api", kwargs={"code": exam.code})
    with django_capture_on_commit_callbacks(execute=True):
        resp = client.post(
            url,
            data=json.dumps({"event_type": "FOCUS_LOST", "detail": "Window blurred"}),
            content_type="application/json",
        )
    assert resp.status_code == 200
    assert resp.json()["is_locked"] is True
    participant.refresh_from_db()
    assert participant.locked_at is not None
    assert participant.lock_expires_at is not None
    mock_queue.enqueue_in.assert_called_once_with(
        timedelta(seconds=60),
        finalize_expired_lock,
        participant.pk,
        participant.locked_at.isoformat(),
    )

    # Before 60s expires, job is a no-op
    finalize_expired_lock(participant.pk, participant.locked_at.isoformat())
    participant.refresh_from_db()
    assert participant.status == ParticipantStatus.IN_PROGRESS

    # Simulate 61s elapsed
    past_locked = timezone.now() - timedelta(seconds=61)
    ExamParticipant.objects.filter(pk=participant.pk).update(
        locked_at=past_locked,
        lock_expires_at=past_locked + timedelta(seconds=60),
    )
    finalize_expired_lock(participant.pk, past_locked.isoformat())
    participant.refresh_from_db()
    assert participant.status == ParticipantStatus.SUBMITTED
    sub = ExamSubmission.objects.get(participant=participant, question=q)
    assert sub.code == "print(42)"


@pytest.mark.django_db
def test_expired_lock_fallback_on_status_check_and_unlock_guards_stale_job(
    client, teacher, batch,
):
    from datetime import timedelta

    from django.test import Client
    from django.utils import timezone

    from exams.models import ExamDraft
    from exams.tasks import finalize_expired_lock

    exam = Exam.objects.create(
        teacher=teacher,
        batch=batch,
        title="Fallback & Unlock Guard Exam",
        status=ExamStatus.ACTIVE,
        code="778899",
    )
    q = ExamQuestion.objects.create(exam=exam, order=1, title="Echo")
    s1, s2 = list(batch.students.order_by("roll_number")[:2])

    # Student 1: lock expires -> session status endpoint finalizes drafts
    assert student_join(client, exam, s1.roll_number).status_code == 200
    p1 = ExamParticipant.objects.get(exam=exam, student=s1)
    ExamDraft.objects.create(participant=p1, question=q, language="python", code="print(1)")
    client.post(
        reverse("exams:infraction-api", kwargs={"code": exam.code}),
        data=json.dumps({"event_type": "DEVTOOLS_ATTEMPT", "detail": "F12"}),
        content_type="application/json",
    )
    p1.refresh_from_db()
    ExamParticipant.objects.filter(pk=p1.pk).update(
        lock_expires_at=timezone.now() - timedelta(seconds=1),
    )
    status_resp = client.get(reverse("exams:session-status-api", kwargs={"code": exam.code}))
    assert status_resp.status_code == 200
    assert status_resp.json()["status"] == ParticipantStatus.SUBMITTED
    assert ExamSubmission.objects.get(participant=p1, question=q).code == "print(1)"

    # Student 2: logout while locked does not extend deadline; unlock + re-lock ignores stale job
    c2 = Client()
    assert student_join(c2, exam, s2.roll_number).status_code == 200
    p2 = ExamParticipant.objects.get(exam=exam, student=s2)
    c2.post(
        reverse("exams:infraction-api", kwargs={"code": exam.code}),
        data=json.dumps({"event_type": "TAB_SWITCH", "detail": "Tab hidden"}),
        content_type="application/json",
    )
    p2.refresh_from_db()
    first_locked_at = p2.locked_at
    first_expires_at = p2.lock_expires_at
    assert first_locked_at is not None and first_expires_at is not None

    assert c2.post(reverse("students:logout")).status_code == 302
    p2.refresh_from_db()
    assert p2.lock_expires_at == first_expires_at

    teacher_client = Client()
    teacher_client.force_login(teacher)
    teacher_client.post(
        reverse("exams:api-unlock-student", kwargs={"pk": exam.pk, "participant_id": p2.pk}),
    )
    p2.refresh_from_db()
    assert not p2.is_locked
    assert p2.lock_expires_at is None

    # Re-lock later; stale job referencing first_locked_at must be a no-op
    p2.lock_session("Second violation")
    p2.refresh_from_db()
    finalize_expired_lock(p2.pk, first_locked_at.isoformat())
    p2.refresh_from_db()
    assert p2.status == ParticipantStatus.IN_PROGRESS




