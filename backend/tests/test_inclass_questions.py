# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Tests for live in-broadcast question authoring, delivery, and submission."""

import json
from uuid import uuid4

import pytest
from django.test import Client
from django.urls import reverse

from accounts.models import User
from attendance.models import Attendance
from classes.models import (
    Batch,
    BatchStudent,
    ClassQuestion,
    ClassQuestionSubmission,
    ClassTestCase,
    LabClass,
)
from tests.conftest import student_join


@pytest.fixture
def teacher():
    return User.objects.create_user("prof_broadcast", password="password123", is_teacher=True)


@pytest.fixture
def other_teacher():
    return User.objects.create_user("prof_intruder", password="password123", is_teacher=True)


@pytest.fixture
def batch(teacher):
    b = Batch.objects.create(teacher=teacher, name="CS-2026")
    BatchStudent.objects.create(batch=b, roll_number="21BCS001", name="Alice Smith")
    BatchStudent.objects.create(batch=b, roll_number="21BCS002", name="Bob Jones")
    return b


@pytest.fixture
def active_class(teacher, batch):
    cls = LabClass.objects.create(name="Data Structures Lab", teacher=teacher, batch=batch)
    cls.start()
    return cls


@pytest.fixture
def student_client(client, active_class, batch):
    student = batch.students.get(roll_number="21BCS001")
    attendance = Attendance.objects.create(
        student=student,
        lab_class=active_class,
        name=student.name,
        roll_number=student.roll_number,
    )
    student_join(client, active_class, student.roll_number)
    return client, attendance


@pytest.mark.django_db
def test_author_class_question_and_test_cases(client, teacher, active_class):
    client.force_login(teacher)
    url = reverse("classes:questions-api", kwargs={"code": active_class.code})

    payload = {
        "title": "Two Sum",
        "description_markdown": "# Solve Two Sum\nReturn indices of two numbers.",
        "function_name": "two_sum",
        "return_type": "list[int]",
        "takes_input": True,
        "parameters": [
            {"name": "nums", "type": "list[int]"},
            {"name": "target", "type": "int"},
        ],
        "test_cases": [
            {
                "order": 1,
                "input_params": {"nums": "[2, 7, 11, 15]", "target": "9"},
                "expected_output": "[0, 1]",
                "is_hidden": False,
            },
            {
                "order": 2,
                "input_params": {"nums": "[3, 2, 4]", "target": "6"},
                "expected_output": "[1, 2]",
                "is_hidden": True,
            },
        ],
    }

    resp = client.post(url, data=json.dumps(payload), content_type="application/json")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert "question" in data
    assert data["question"]["title"] == "Two Sum"

    q = ClassQuestion.objects.get(pk=data["question"]["id"])
    assert q.lab_class == active_class
    assert q.function_name == "two_sum"
    assert q.return_type == "list[int]"
    assert q.parameters == [
        {"name": "nums", "type": "list[int]"},
        {"name": "target", "type": "int"},
    ]
    assert q.test_cases.count() == 2

    update_payload = {
        "id": q.pk,
        "title": "Two Sum Updated",
        "description_markdown": "Updated description",
        "function_name": "twoSum",
        "return_type": "list[int]",
        "takes_input": True,
        "parameters": [
            {"name": "numbers", "type": "list[int]"},
            {"name": "target", "type": "int"},
        ],
        "test_cases": [
            {
                "order": 1,
                "input_params": {"numbers": "[1, 2]", "target": "3"},
                "expected_output": "[0, 1]",
                "is_hidden": False,
            }
        ],
    }
    resp_update = client.post(url, data=json.dumps(update_payload), content_type="application/json")
    assert resp_update.status_code == 200
    q.refresh_from_db()
    assert q.title == "Two Sum Updated"
    assert q.function_name == "twoSum"
    assert q.test_cases.count() == 1


@pytest.mark.django_db
def test_class_question_permissions(client, other_teacher, active_class):
    client.force_login(other_teacher)
    url = reverse("classes:questions-api", kwargs={"code": active_class.code})

    resp = client.get(url)
    assert resp.status_code == 404

    resp_post = client.post(
        url,
        data=json.dumps({"title": "Sneaky Question"}),
        content_type="application/json",
    )
    assert resp_post.status_code == 404


@pytest.mark.django_db
def test_typed_practice_publishes_the_selected_language(student_client, teacher, active_class):
    student, _ = student_client
    teacher_client = Client()
    teacher_client.force_login(teacher)
    code = active_class.code
    save_url = reverse("classes:practice-definition", args=[code])
    publish_url = reverse("classes:publish-practice-definition", args=[code])
    key = str(uuid4())

    def save(revision, **patch):
        return teacher_client.post(
            save_url, {"key": key, "revision": revision, "patch": patch},
            content_type="application/json",
        )

    draft = save(0, title="Return false", description_markdown="Return false.",
                 mode="tested", allowed_languages=["python"]).json()
    question_id = draft["id"]

    def publish(revision):
        return teacher_client.post(
            publish_url, {"questions": [[question_id, revision]], "languages": ["python"]},
            content_type="application/json",
        )

    assert publish(draft["revision"]).status_code == 422
    legacy_url = reverse("classes:question-publish-api", args=[code, question_id])
    assert teacher_client.post(legacy_url).status_code == 409
    config = {
        "style": "function", "class_name": "", "call_name": "solve", "constructor": [],
        "arguments": [], "outputs": [{"id": "value", "name": "", "type": "bool"}],
        "cases": [{"value": "false"}], "starter": None,
    }
    updated = save(draft["revision"], language=["python", config]).json()
    assert publish(draft["revision"]).status_code == 409
    assert publish(updated["revision"]).status_code == 200
    assert save(updated["revision"], title="Edited").status_code == 409

    state = student.get(reverse("classes:active-question-api", args=[code])).json()
    question = state["question"]
    assert question["allowed_languages"] == ["python"]
    assert question["definition"]["languages"]["python"]["cases"] == [{"value": False}]
    submit_url = reverse("classes:question-submit-api", args=[code, question_id])
    attempt = {"code": "def solve(): return False", "language": "java",
               "browser_check": "passed", "request_id": str(uuid4())}
    assert student.post(submit_url, attempt, content_type="application/json").status_code == 400
    attempt["language"] = "python"
    assert student.post(submit_url, attempt, content_type="application/json").status_code == 200


@pytest.mark.django_db
def test_delete_class_question(client, teacher, active_class):
    client.force_login(teacher)
    q = ClassQuestion.objects.create(
        lab_class=active_class,
        title="To Be Deleted",
        description_markdown="test",
    )
    ClassTestCase.objects.create(
        question=q,
        expected_output="ok",
    )

    url = reverse("classes:questions-api", kwargs={"code": active_class.code})
    resp = client.delete(
        url,
        data=json.dumps({"id": q.pk}),
        content_type="application/json",
    )
    assert resp.status_code == 200
    assert not ClassQuestion.objects.filter(pk=q.pk).exists()
    assert not ClassTestCase.objects.filter(question_id=q.pk).exists()


@pytest.mark.django_db
def test_publish_and_withdraw_class_question(client, teacher, active_class):
    client.force_login(teacher)
    q1 = ClassQuestion.objects.create(
        lab_class=active_class,
        title="Question 1",
        description_markdown="first",
    )
    q2 = ClassQuestion.objects.create(
        lab_class=active_class,
        title="Question 2",
        description_markdown="second",
    )

    publish_url1 = reverse(
        "classes:question-publish-api",
        kwargs={"code": active_class.code, "pk": q1.pk},
    )
    resp = client.post(publish_url1)
    assert resp.status_code == 200
    q1.refresh_from_db()
    assert q1.is_published is True

    publish_url2 = reverse(
        "classes:question-publish-api",
        kwargs={"code": active_class.code, "pk": q2.pk},
    )
    resp2 = client.post(publish_url2)
    assert resp2.status_code == 200
    q1.refresh_from_db()
    q2.refresh_from_db()
    assert q1.is_published is False
    assert q2.is_published is True

    withdraw_url = reverse(
        "classes:question-withdraw-api",
        kwargs={"code": active_class.code, "pk": q2.pk},
    )
    resp_with = client.post(withdraw_url)
    assert resp_with.status_code == 200
    q2.refresh_from_db()
    assert q2.is_published is False


@pytest.mark.django_db
def test_status_api_reports_active_question(client, teacher, active_class):
    status_url = reverse("classes:status-api", kwargs={"code": active_class.code})

    resp = client.get(status_url)
    assert resp.status_code == 200
    assert resp.json()["active_question_id"] is None

    q = ClassQuestion.objects.create(
        lab_class=active_class,
        title="Live Challenge",
        is_published=True,
    )
    resp = client.get(status_url)
    assert resp.status_code == 200
    assert resp.json()["active_question_id"] == q.pk


@pytest.mark.django_db
def test_student_active_question_api(student_client, active_class):
    client, _ = student_client
    url = reverse("classes:active-question-api", kwargs={"code": active_class.code})

    resp = client.get(url)
    assert resp.status_code == 200
    assert resp.json()["active"] is False

    q = ClassQuestion.objects.create(
        lab_class=active_class,
        title="Array Sum",
        is_published=True,
    )
    ClassTestCase.objects.create(
        question=q,
        expected_output="10",
        is_hidden=False,
    )
    ClassTestCase.objects.create(
        question=q,
        expected_output="20",
        is_hidden=True,
    )

    resp = client.get(url)
    assert resp.status_code == 200
    data = resp.json()
    assert data["active"] is True
    assert data["question"]["title"] == "Array Sum"
    assert len(data["question"]["test_cases"]) == 1
    assert data["question"]["test_cases"][0]["expected_output"] == "10"


@pytest.mark.django_db
def test_student_submit_api(student_client, teacher, active_class):
    client, attendance = student_client
    q = ClassQuestion.objects.create(
        lab_class=active_class,
        title="Palindrome Check",
        is_published=True,
    )

    submit_url = reverse(
        "classes:question-submit-api",
        kwargs={"code": active_class.code, "pk": q.pk},
    )

    payload = {
        "language": "python",
        "code": "def solve(s): return s == s[::-1]",
        "browser_check": "passed",
        "request_id": str(uuid4()),
        "test_results": [{"passed": True, "durationMs": 12}],
    }
    resp = client.post(submit_url, data=json.dumps(payload), content_type="application/json")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"
    assert resp.json()["verdict"] == "pending"

    sub = ClassQuestionSubmission.objects.get(attendance=attendance, question=q)
    assert sub.browser_check == "passed"
    assert sub.language == "python"

    client.force_login(teacher)
    results_url = reverse(
        "classes:question-results-api",
        kwargs={"code": active_class.code, "pk": q.pk},
    )
    resp_res = client.get(results_url)
    assert resp_res.status_code == 200
    res_data = resp_res.json()
    assert res_data["submitted_count"] == 1
    assert res_data["correct_count"] == 0
    assert len(res_data["submissions"]) == 1
    assert res_data["submissions"][0]["roll_number"] == attendance.roll_number
    assert res_data["submissions"][0]["browser_check"] == "All passed"
    assert res_data["submissions"][0]["code"] == "def solve(s): return s == s[::-1]"
    assert len(res_data["submissions"][0]["test_results"]) == 1


@pytest.mark.django_db
def test_student_join_view_includes_active_question(student_client, active_class):
    client, _ = student_client
    q = ClassQuestion.objects.create(
        lab_class=active_class,
        title="Two Numbers",
        description_markdown="Add two numbers",
        is_published=True,
    )
    ClassTestCase.objects.create(
        question=q,
        expected_output="42",
        is_hidden=False,
    )

    url = reverse("classes:join", kwargs={"code": active_class.code})
    resp = client.get(url)
    assert resp.status_code == 200
    assert "INITIAL_ACTIVE_QUESTION" in resp.content.decode("utf-8")
    assert "Two Numbers" in resp.content.decode("utf-8")


@pytest.mark.django_db
def test_committed_challenge_metadata_and_large_fallback(
    client, teacher, active_class, django_capture_on_commit_callbacks, monkeypatch,
):
    from unittest.mock import MagicMock

    transport = MagicMock()
    monkeypatch.setattr("classes.challenges.Redis", MagicMock())
    monkeypatch.setattr("classes.challenges.update_room_metadata", transport)
    client.force_login(teacher)
    question = active_class.questions.create(title="Live")
    question.test_cases.create(expected_output="visible")
    question.test_cases.create(expected_output="secret", is_hidden=True)
    large = active_class.questions.create(title="Large", description_markdown="🧪" * 6000)
    publish = "classes:question-publish-api"
    withdraw = "classes:question-withdraw-api"

    with django_capture_on_commit_callbacks(execute=True):
        response = client.post(reverse(publish, args=[active_class.code, question.pk]))
        assert response.status_code == 200
        transport.assert_not_called()
    room_id, payload = transport.call_args.args
    assert room_id == str(active_class.room_id)
    assert "secret" not in payload
    assert json.loads(payload)["question"]["title"] == "Live"
    assert json.loads(payload)["revision"] == 1

    with django_capture_on_commit_callbacks(execute=True):
        client.post(reverse(publish, args=[active_class.code, large.pk]))
    assert json.loads(transport.call_args.args[1]) == {"revision": 2, "question_id": large.pk}

    with django_capture_on_commit_callbacks(execute=True):
        client.post(reverse(withdraw, args=[active_class.code, large.pk]))
    assert json.loads(transport.call_args.args[1]) == {
        "revision": 3, "question_id": None, "question": None,
    }


@pytest.mark.django_db
def test_room_event_channels_require_membership(client, teacher, other_teacher, active_class):
    teacher_url = reverse("class-monitor-events", args=[active_class.code])
    student_url = reverse("class-events", args=[active_class.code])
    assert client.get(student_url).status_code == 403
    client.force_login(other_teacher)
    assert client.get(teacher_url).status_code == 404
    client.force_login(teacher)
    assert client.get(teacher_url)["X-LabCast-Event-Channels"].endswith(":teacher")
    client.logout()
    student_join(client, active_class, "21BCS001")
    response = client.get(student_url)
    assert response.status_code == 204
    assert ":teacher" not in response["X-LabCast-Event-Channels"]


@pytest.mark.django_db(transaction=True)
def test_publish_reports_retry_after_media_failure(client, teacher, active_class, monkeypatch):
    from unittest.mock import Mock

    sender = Mock(side_effect=TimeoutError)
    retry = Mock()
    monkeypatch.setattr("classes.challenges.sync_challenge", sender)
    monkeypatch.setattr("exams.tasks.retry_challenge.delay", retry)
    client.force_login(teacher)
    question = active_class.questions.create(title="Still saved")
    response = client.post(reverse("classes:question-publish-api", args=[
        active_class.code, question.pk,
    ]))
    assert response.json()["delivery_pending"] is True
    question.refresh_from_db()
    assert question.is_published
    retry.assert_called_once_with(active_class.pk)
