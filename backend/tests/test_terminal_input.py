# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Check browser isolation on student workspaces and their code workers."""

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from classes.models import Batch, LabClass

from .conftest import student_join


@pytest.mark.django_db
def test_classroom_and_practice_enable_shared_memory(client):
    teacher = User.objects.create_user("terminal-teacher", is_teacher=True)
    batch = Batch.objects.create(teacher=teacher, name="Terminal")
    batch.students.create(roll_number="R01", name="Ada")
    room = LabClass.objects.create(teacher=teacher, batch=batch)
    pending = student_join(client, room, "R01")
    assert "Cross-Origin-Embedder-Policy" not in pending
    room.start()
    joined = client.get(reverse("classes:join", args=[room.code]))
    assert joined.status_code == 200
    assert joined["Cross-Origin-Opener-Policy"] == "same-origin"
    assert joined["Cross-Origin-Embedder-Policy"] == "require-corp"

    question = room.questions.create(title="Read input", published_at=timezone.now())
    room.end()
    practice = client.get(reverse("students:practice-submit", args=[room.code, question.pk]))
    assert practice.status_code == 200
    assert practice["Cross-Origin-Opener-Policy"] == "same-origin"
    assert practice["Cross-Origin-Embedder-Policy"] == "require-corp"
    dashboard = client.get(reverse("students:dashboard"))
    assert "Cross-Origin-Embedder-Policy" not in dashboard


def test_worker_static_response_enables_shared_memory(client):
    response = client.get("/static/js/workers/code_runner.js")
    assert response.status_code == 200
    assert response["Cross-Origin-Embedder-Policy"] == "require-corp"
