# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Exercise database locks and concurrent submissions with PostgreSQL."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from django.db import close_old_connections, connection
from django.test import Client
from django.urls import reverse

from accounts.models import User
from classes.models import Batch, BatchStudent
from exams.models import Exam, ExamDraft, ExamQuestion, ExamStatus, ExamSubmission

from .conftest import private_join

pytestmark = [
    pytest.mark.django_db(transaction=True),
    pytest.mark.skipif(connection.vendor != "postgresql", reason="Requires PostgreSQL row locks"),
]


def test_concurrent_submissions_commit_cleanly_with_postgresql():
    teacher = User.objects.create_user("teacher", is_teacher=True)
    batch = Batch.objects.create(teacher=teacher, name="2025-29")
    student = BatchStudent.objects.create(batch=batch, roll_number="R1", name="Student")
    exam = Exam.objects.create(teacher=teacher, batch=batch, status=ExamStatus.ACTIVE)
    question = ExamQuestion.objects.create(exam=exam, title="Sum", function_name="main")
    initial = Client()
    assert private_join(initial, exam, student.roll_number).status_code == 302
    url = reverse("exams:submit-api", args=[exam.code])
    payload = {
        "action": "submit",
        "question_id": question.pk,
        "language": "python",
        "code": "print(10)",
    }
    start = Barrier(2, timeout=15)

    def submit():
        try:
            client = Client()
            client.cookies.update(initial.cookies)
            start.wait()
            response = client.post(url, payload, content_type="application/json")
            return response.status_code, response.json()
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as executor:
        one = executor.submit(submit)
        two = executor.submit(submit)
        status_one, json_one = one.result(timeout=30)
        status_two, json_two = two.result(timeout=30)
        assert status_one == 200
        assert status_two == 200
        assert json_one == {"status": "submitted"}
        assert json_two == {"status": "submitted"}
    assert ExamDraft.objects.count() == 1
    assert ExamSubmission.objects.count() == 1
    assert ExamDraft.objects.get().code == payload["code"]
    assert ExamSubmission.objects.get().code == payload["code"]
