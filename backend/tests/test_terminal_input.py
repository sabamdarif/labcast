# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Check workspace isolation and static policies for workers and opaque runners."""

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from classes.models import Batch, LabClass
from config.staticfiles import runtime_headers
from exams.models import Exam, ParticipantStatus
from security.models import BannedRoll

from .conftest import student_join


@pytest.mark.django_db
def test_classroom_and_practice_enable_shared_memory(client):
    teacher = User.objects.create_user("terminal-teacher", is_teacher=True)
    batch = Batch.objects.create(teacher=teacher, name="Terminal")
    batch.students.create(roll_number="R01", name="Ada")
    room = LabClass.objects.create(teacher=teacher, batch=batch)
    authorize = reverse("classes:authorize-terminal")
    query = {"class": room.code}
    origin = {"HTTP_ORIGIN": "https://testserver"}
    assert client.get(authorize, query, **origin).status_code == 403
    pending = student_join(client, room, "R01")
    assert "Cross-Origin-Embedder-Policy" not in pending
    assert client.get(authorize, query, **origin).status_code == 403
    room.start()
    joined = client.get(reverse("classes:join", args=[room.code]))
    assert joined.status_code == 200
    assert joined["Cross-Origin-Opener-Policy"] == "same-origin"
    assert joined["Cross-Origin-Embedder-Policy"] == "require-corp"
    assert f'/wisp/?class={room.code}'.encode() in joined.content
    assert client.get(authorize, query).status_code == 403
    assert client.get(authorize, query, HTTP_ORIGIN="https://another.test").status_code == 403
    response = client.get(authorize, query, **origin)
    assert response.status_code == 204
    assert response["X-LabCast-Student"].isdecimal()
    assert "no-store" in response["Cache-Control"]

    question = room.questions.create(title="Read input", published_at=timezone.now())
    room.end()
    practice = client.get(reverse("students:practice-submit", args=[room.code, question.pk]))
    assert practice.status_code == 200
    assert practice["Cross-Origin-Opener-Policy"] == "same-origin"
    assert practice["Cross-Origin-Embedder-Policy"] == "require-corp"
    assert f'/wisp/?class={room.code}&amp;question={question.pk}'.encode() in practice.content
    assert client.get(authorize, query, **origin).status_code == 403
    assert client.get(authorize, {**query, "question": question.pk}, **origin).status_code == 204
    private = room.questions.create(title="Private")
    assert client.get(authorize, {**query, "question": private.pk}, **origin).status_code == 403
    dashboard = client.get(reverse("students:dashboard"))
    assert "Cross-Origin-Embedder-Policy" not in dashboard


@pytest.mark.django_db
def test_exam_terminal_relay_requires_an_active_participant(client):
    teacher = User.objects.create_user("exam-terminal-teacher", is_teacher=True)
    batch = Batch.objects.create(teacher=teacher, name="Exam terminal")
    student = batch.students.create(roll_number="R01", name="Ada")
    exam = Exam.objects.create(teacher=teacher, batch=batch, code="512309")
    path = reverse("classes:authorize-terminal")
    query = {"exam": exam.code}
    origin = {"HTTP_ORIGIN": "https://testserver"}

    assert client.get(path, query, **origin).status_code == 403
    student_join(client, exam, student.roll_number)
    assert client.get(path, query, **origin).status_code == 403
    exam.publish_and_start()
    assert client.get(path, query, **origin).status_code == 403

    workspace = client.get(reverse("exams:workspace", args=[exam.code]))
    assert f'data-network-path="/wisp/?exam={exam.code}"'.encode() in workspace.content
    assert client.get(path, query).status_code == 403
    assert client.get(path, {**query, "class": exam.code}, **origin).status_code == 403
    response = client.get(path, query, **origin)
    student.refresh_from_db()
    assert response.status_code == 204
    assert response["X-LabCast-Student"] == str(student.account_id)

    exam.participants.update(is_locked=True)
    assert client.get(path, query, **origin).status_code == 403
    exam.participants.update(is_locked=False, left_at=timezone.now())
    assert client.get(path, query, **origin).status_code == 403
    exam.participants.update(left_at=None)
    BannedRoll.objects.create(batch=batch, roll_number=student.roll_number)
    assert client.get(path, query, **origin).status_code == 403
    batch.bans.all().delete()

    exam.participants.update(status=ParticipantStatus.SUBMITTED)
    assert client.get(path, query, **origin).status_code == 403
    exam.participants.update(status=ParticipantStatus.IN_PROGRESS)
    exam.end()
    assert client.get(path, query, **origin).status_code == 403


def test_worker_static_response_enables_shared_memory(client):
    response = client.get("/static/js/workers/code_runner.js")
    assert response.status_code == 200
    assert response["Cross-Origin-Embedder-Policy"] == "require-corp"
    assert "Cross-Origin-Resource-Policy" not in response


def test_sandbox_static_response_allows_opaque_origin(client):
    response = client.get("/static/js/workers/exam_sandbox.html")
    assert response.status_code == 200
    assert response["Cross-Origin-Embedder-Policy"] == "require-corp"
    assert response["Cross-Origin-Resource-Policy"] == "cross-origin"


@pytest.mark.parametrize("url", [
    "/static/js/workers/exam_sandbox.html",
    "/static/js/workers/exam_sandbox.012345abcdef.html",
    "/static/runtime/012345abcdef/js/workers/exam_sandbox.html",
])
def test_versioned_sandbox_headers_allow_opaque_origin(url):
    headers: dict[str, str] = {}
    runtime_headers(headers, "", url)
    assert headers["Cross-Origin-Embedder-Policy"] == "require-corp"
    assert headers["Cross-Origin-Resource-Policy"] == "cross-origin"
