# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Exercise database locks and transactional grading with PostgreSQL."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from django.db import close_old_connections, connection
from django.test import Client
from django.urls import reverse

from accounts.models import User
from classes.models import Batch, BatchStudent
from exams.models import Exam, ExamDraft, ExamQuestion, ExamStatus, GradeAttempt

from .conftest import private_join

pytestmark = [
    pytest.mark.django_db(transaction=True),
    pytest.mark.skipif(connection.vendor != "postgresql", reason="Requires PostgreSQL row locks"),
]


def test_concurrent_submission_retries_enqueue_one_database_job(settings):
    settings.GRADER_URL = "http://grader.local"
    settings.GRADER_KEY = "test"
    teacher = User.objects.create_user("teacher", is_teacher=True)
    batch = Batch.objects.create(teacher=teacher, name="2025-29")
    student = BatchStudent.objects.create(batch=batch, roll_number="R1", name="Student")
    exam = Exam.objects.create(teacher=teacher, batch=batch, status=ExamStatus.ACTIVE)
    question = ExamQuestion.objects.create(exam=exam, title="Sum", function_name="main")
    initial = Client()
    assert private_join(initial, exam, student.roll_number).status_code == 302
    url = reverse("exams:submit-api", args=[exam.code])
    payload = {
        "question_id": question.pk, "language": "python", "code": "print(10)",
        "request_id": str(uuid4()),
    }
    start = Barrier(2, timeout=15)

    def submit():
        try:
            client = Client()
            client.cookies.update(initial.cookies)
            start.wait()
            response = client.post(url, payload, content_type="application/json")
            return response.status_code, response.json()["id"]
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as executor:
        one = executor.submit(submit)
        two = executor.submit(submit)
        status, attempt_id = one.result(timeout=30)
        assert status == 202
        assert two.result(timeout=30) == (202, attempt_id)
    assert GradeAttempt.objects.count() == 1
    assert ExamDraft.objects.get().code == payload["code"]
    with connection.cursor() as cursor:
        cursor.execute("SELECT count(*) FROM procrastinate_jobs WHERE queue_name = 'grading'")
        assert cursor.fetchone() == (1,)
