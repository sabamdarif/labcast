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
    ParticipantStatus,
    QuestionTestCase,
)
from security.models import BannedRoll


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
    # Title should follow the "%b %d, %H:%M" format just like classes
    assert exam.created_at.strftime("%b %d") in exam.title
    assert exam.status == ExamStatus.DRAFT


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

    # Cannot publish without questions
    resp = client.post(publish_url)
    assert resp.status_code == 302
    exam.refresh_from_db()
    assert exam.status == ExamStatus.DRAFT

    # Add question without test cases
    q = ExamQuestion.objects.create(exam=exam, title="Q1", description_markdown="Test")
    resp = client.post(publish_url)
    exam.refresh_from_db()
    assert exam.status == ExamStatus.DRAFT

    # Add test case and publish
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

    join_url = reverse("classes:join-by-code")

    # Valid roll joins exam
    resp = client.post(
        join_url,
        {"code": exam.code, "roll_number": "21BCS001"},
    )
    assert resp.status_code == 302
    assert resp.url == reverse("exams:workspace", kwargs={"code": exam.code})

    p = ExamParticipant.objects.filter(exam=exam, roll_number="21BCS001").first()
    assert p is not None
    assert p.name == "Alice Smith"
    assert p.status == ParticipantStatus.IN_PROGRESS

    # Invalid roll rejected
    resp_invalid = client.post(
        join_url,
        {"code": exam.code, "roll_number": "UNKNOWN999"},
    )
    assert resp_invalid.status_code == 302
    assert "role=student" in resp_invalid.url

    # Banned roll rejected
    BannedRoll.ban(batch, "21BCS002", reason="Disciplinary", created_by=batch.teacher)
    resp_banned = client.post(
        join_url,
        {"code": exam.code, "roll_number": "21BCS002"},
    )
    assert resp_banned.status_code == 302
    assert "role=student" in resp_banned.url


@pytest.mark.django_db
def test_student_submit_and_finish_exam(client, batch):
    exam = Exam.objects.create(
        teacher=batch.teacher,
        batch=batch,
        title="Live Exam",
        status=ExamStatus.ACTIVE,
    )
    q1 = ExamQuestion.objects.create(exam=exam, order=1, title="Q1", description_markdown="Task 1")
    q2 = ExamQuestion.objects.create(exam=exam, order=2, title="Q2", description_markdown="Task 2")
    QuestionTestCase.objects.create(question=q1, order=1, expected_output="10")
    QuestionTestCase.objects.create(question=q2, order=1, expected_output="20")

    # Join exam
    client.post(
        reverse("classes:join-by-code"),
        {"code": exam.code, "roll_number": "21BCS001"},
    )

    p = ExamParticipant.objects.get(exam=exam, roll_number="21BCS001")

    # Submit solution for Q1 (passed)
    submit_url = reverse("exams:submit-api", kwargs={"code": exam.code})
    resp = client.post(
        submit_url,
        data=json.dumps(
            {
                "question_id": q1.pk,
                "language": "python",
                "code": "print(10)",
                "passed": True,
                "test_results": [{"passed": True}],
            }
        ),
        content_type="application/json",
    )
    assert resp.status_code == 200
    assert resp.json()["passed"] is True

    # Attempt to finish exam when only Q1 solved (Q2 unsolved)
    finish_url = reverse("exams:finish", kwargs={"code": exam.code})
    resp_finish_early = client.post(finish_url)
    assert resp_finish_early.status_code == 302
    p.refresh_from_db()
    assert p.status == ParticipantStatus.IN_PROGRESS

    # Submit solution for Q2 (passed)
    client.post(
        submit_url,
        data=json.dumps(
            {
                "question_id": q2.pk,
                "language": "python",
                "code": "print(20)",
                "passed": True,
                "test_results": [{"passed": True}],
            }
        ),
        content_type="application/json",
    )

    # Finish exam successfully
    resp_finish = client.post(finish_url)
    assert resp_finish.status_code == 302
    p.refresh_from_db()
    assert p.status == ParticipantStatus.SUBMITTED
    assert p.submitted_at is not None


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
        passed=True,
    )

    # Poll submissions API
    poll_url = reverse("exams:api-submissions", kwargs={"pk": exam.pk})
    resp_poll = client.get(poll_url)
    assert resp_poll.status_code == 200
    data = resp_poll.json()
    assert data["joined_count"] == 1
    assert data["participants"][0]["solved_count"] == 1

    # Student detail API
    detail_url = reverse(
        "exams:api-student-detail",
        kwargs={"pk": exam.pk, "participant_id": p.pk},
    )
    resp_detail = client.get(detail_url)
    assert resp_detail.status_code == 200
    detail_data = resp_detail.json()
    assert detail_data["roll_number"] == student.roll_number
    assert detail_data["questions"][0]["code"] == "print('OK')"

    # CSV Export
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

    # Unauthorized without session
    resp = client.post(
        url,
        data=json.dumps({"event_type": "TAB_SWITCH", "detail": "Switched tab"}),
        content_type="application/json",
    )
    assert resp.status_code == 401

    # Authorize session
    session = client.session
    session["labcast_exam"] = {"exam": exam.code, "participant_id": participant.pk}
    session.save()

    # Missing event_type
    resp_invalid = client.post(
        url,
        data=json.dumps({"detail": "Missing type"}),
        content_type="application/json",
    )
    assert resp_invalid.status_code == 400

    # Unrecognized event_type
    resp_unknown = client.post(
        url,
        data=json.dumps({"event_type": "HACK_ATTEMPT", "detail": "Invalid"}),
        content_type="application/json",
    )
    assert resp_unknown.status_code == 400

    # Valid infraction
    resp1 = client.post(
        url,
        data=json.dumps({"event_type": "RIGHT_CLICK_ATTEMPT", "detail": "Right-clicked"}),
        content_type="application/json",
    )
    assert resp1.status_code == 200
    assert resp1.json()["status"] == "ok"
    assert resp1.json()["infraction_count"] == 1
    assert participant.infractions.count() == 1

    # Duplicate infraction submitted immediately is throttled
    resp2 = client.post(
        url,
        data=json.dumps({"event_type": "RIGHT_CLICK_ATTEMPT", "detail": "Right-clicked again"}),
        content_type="application/json",
    )
    assert resp2.status_code == 200
    assert resp2.json()["infraction_count"] == 1
    assert participant.infractions.count() == 1

    # Cannot log after submission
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

    # Submissions API reflects infraction count
    poll_url = reverse("exams:api-submissions", kwargs={"pk": exam.pk})
    resp_poll = client.get(poll_url)
    assert resp_poll.status_code == 200
    data = resp_poll.json()
    assert data["participants"][0]["infraction_count"] == 2

    # Infractions detail API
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

    # Other teacher cannot view infractions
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

    session = client.session
    session["labcast_exam"] = {"exam": exam.code, "participant_id": participant.pk}
    session.save()

    url = reverse("exams:workspace", kwargs={"code": exam.code})
    resp = client.get(url)
    assert resp.status_code == 200
    assert resp.context["has_infractions"] is True
    assert resp.context["infraction_count"] == 1
    assert "exam-infraction-active" in resp.content.decode("utf-8")


@pytest.mark.django_db
def test_exam_lockout_teacher_unlock_and_auto_submit(client, teacher, batch):
    exam = Exam.objects.create(
        teacher=teacher,
        batch=batch,
        title="Lockout and Unblock Test",
        status=ExamStatus.ACTIVE,
        code="778899",
    )
    q1 = ExamQuestion.objects.create(exam=exam, order=1, title="Q1")
    q2 = ExamQuestion.objects.create(exam=exam, order=2, title="Q2")

    student = batch.students.first()
    assert student is not None
    participant = ExamParticipant.objects.create(
        exam=exam,
        student=student,
        roll_number=student.roll_number,
        name=student.name,
    )

    session = client.session
    session["labcast_exam"] = {"exam": exam.code, "participant_id": participant.pk}
    session.save()

    infraction_url = reverse("exams:infraction-api", kwargs={"code": exam.code})
    drafts_payload = {
        str(q1.pk): {"code": "print('hello')", "language": "python"},
    }

    # Student exits fullscreen: triggers lockout and draft sync
    resp = client.post(
        infraction_url,
        data=json.dumps(
            {
                "event_type": "FULLSCREEN_EXIT",
                "detail": "Exited full screen",
                "drafts": drafts_payload,
            }
        ),
        content_type="application/json",
    )
    assert resp.status_code == 200
    participant.refresh_from_db()
    assert participant.is_locked is True
    assert participant.lock_reason == "Exited full screen"

    # Draft code for Q1 was synced
    sub1 = ExamSubmission.objects.get(participant=participant, question=q1)
    assert sub1.code == "print('hello')"

    # Locked student cannot submit questions
    submit_url = reverse("exams:submit-api", kwargs={"code": exam.code})
    resp_submit = client.post(
        submit_url,
        data=json.dumps({"question_id": q1.pk, "code": "print('new')", "language": "python"}),
        content_type="application/json",
    )
    assert resp_submit.status_code == 403

    # Student session status API returns locked status
    status_url = reverse("exams:session-status-api", kwargs={"code": exam.code})
    resp_status = client.get(status_url)
    assert resp_status.status_code == 200
    assert resp_status.json()["is_locked"] is True

    # Teacher unlocks student
    client.force_login(teacher)
    unlock_url = reverse(
        "exams:api-unlock-student",
        kwargs={"pk": exam.pk, "participant_id": participant.pk},
    )
    resp_unlock = client.post(unlock_url)
    assert resp_unlock.status_code == 200
    participant.refresh_from_db()
    assert participant.is_locked is False

    # Student is now unlocked
    client.logout()
    session = client.session
    session["labcast_exam"] = {"exam": exam.code, "participant_id": participant.pk}
    session.save()
    resp_status2 = client.get(status_url)
    assert resp_status2.json()["is_locked"] is False

    # Re-lock via TAB_SWITCH and teacher force-submits
    client.post(
        infraction_url,
        data=json.dumps(
            {
                "event_type": "TAB_SWITCH",
                "detail": "Switched tab",
            }
        ),
        content_type="application/json",
    )
    participant.refresh_from_db()
    assert participant.is_locked is True

    # Teacher force-submits student
    client.force_login(teacher)
    force_submit_url = reverse(
        "exams:api-force-submit",
        kwargs={"pk": exam.pk, "participant_id": participant.pk},
    )
    resp_force = client.post(force_submit_url)
    assert resp_force.status_code == 200
    participant.refresh_from_db()
    assert participant.status == ParticipantStatus.SUBMITTED

    # Q1 retains written code, Q2 has blank submission
    assert ExamSubmission.objects.get(participant=participant, question=q1).code == "print('hello')"
    sub2 = ExamSubmission.objects.get(participant=participant, question=q2)
    assert sub2.code == ""


@pytest.mark.django_db
def test_exam_end_auto_submits_unsubmitted_students(client, teacher, batch):
    exam = Exam.objects.create(
        teacher=teacher,
        batch=batch,
        title="End Auto-Submit Test",
        status=ExamStatus.ACTIVE,
        code="665544",
    )
    q1 = ExamQuestion.objects.create(exam=exam, order=1, title="Q1")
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
    assert ExamSubmission.objects.filter(participant=p1, question=q1).exists()
    assert ExamSubmission.objects.filter(participant=p2_locked, question=q1).exists()
