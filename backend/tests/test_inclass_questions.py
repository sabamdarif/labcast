# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Tests for live in-broadcast question authoring, delivery, and submission."""

import json

import pytest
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
from classes.views import SESSION_KEY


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
    session = client.session
    session[SESSION_KEY] = {
        "class": active_class.code,
        "attendance_id": attendance.pk,
    }
    session.save()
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

    # Update the existing question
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
    resp_update = client.post(
        url, data=json.dumps(update_payload), content_type="application/json"
    )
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

    # Publishing q2 unpublishes q1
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

    # Withdraw q2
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

    # No question published
    resp = client.get(status_url)
    assert resp.status_code == 200
    assert resp.json()["active_question_id"] is None

    # Publish question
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

    # None published
    resp = client.get(url)
    assert resp.status_code == 200
    assert resp.json()["active"] is False

    # Published question with hidden test case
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
    # Hidden test cases must not be exposed to students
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
        "passed": True,
        "test_results": [{"passed": True, "durationMs": 12}],
    }
    resp = client.post(submit_url, data=json.dumps(payload), content_type="application/json")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"
    assert resp.json()["passed"] is True

    sub = ClassQuestionSubmission.objects.get(attendance=attendance, question=q)
    assert sub.passed is True
    assert sub.language == "python"

    # Teacher results API verifies submitted data
    client.force_login(teacher)
    results_url = reverse(
        "classes:question-results-api",
        kwargs={"code": active_class.code, "pk": q.pk},
    )
    resp_res = client.get(results_url)
    assert resp_res.status_code == 200
    res_data = resp_res.json()
    assert res_data["submitted_count"] == 1
    assert res_data["passed_count"] == 1
    assert len(res_data["submissions"]) == 1
    assert res_data["submissions"][0]["roll_number"] == attendance.roll_number
    assert res_data["submissions"][0]["passed"] is True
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
