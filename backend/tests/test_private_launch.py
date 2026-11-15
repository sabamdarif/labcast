# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Exercise public admission and exam trust boundaries."""

import re
from datetime import timedelta
from unittest.mock import Mock
from urllib.parse import urlsplit
from uuid import uuid4

import pytest
from django.core import mail
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from accounts.invitations import digest
from accounts.models import TeacherInvitation, User
from broadcast.token import student_identity, student_token
from classes.guest import CLASS_SESSION, signaling_binding
from classes.models import Batch, BatchStudent, ClassStatus, LabClass
from exams.grading import grade
from exams.models import Exam, ExamQuestion, ExamStatus, GradeAttempt, GradeStatus, QuestionTestCase

from .conftest import private_join

pytestmark = pytest.mark.django_db


def test_password_signup_requires_invite_and_verification(client, settings):
    settings.ACCOUNT_RATE_LIMITS = False
    settings.MAILERS = {"default": {"BACKEND": "django.core.mail.backends.locmem.EmailBackend"}}
    email = "invited@example.com"
    signup = reverse("account_signup")
    password = "A-long-passphrase-124765"
    data = {"email": email, "password1": password, "password2": password}
    client.post(signup, data)
    assert not User.objects.filter(email=email).exists()

    token = "valid-teacher-credential"
    invite = TeacherInvitation.objects.create(
        email=email, digest=digest(token), expires_at=timezone.now() + timedelta(days=1),
    )
    accept = reverse("accounts:accept-invite", args=[token])
    assert client.get(accept).status_code == 200
    assert client.post(accept).url == signup
    client.post(signup, {**data, "email": "other@example.com"})
    assert not User.objects.filter(email="other@example.com").exists()
    client.post(signup, data)
    user = User.objects.get(email=email)
    assert not user.is_teacher
    assert len(mail.outbox) == 1
    verification_link = re.search(r"https?://[^\s]+/confirm-email/[^\s]+", str(mail.outbox[0].body))
    assert verification_link
    path = urlsplit(verification_link.group()).path
    assert client.get(path).status_code == 200
    user.refresh_from_db()
    assert not user.is_teacher
    assert client.post(path).status_code == 302
    user.refresh_from_db()
    invite.refresh_from_db()
    assert user.is_teacher
    assert invite.user_id == user.pk
    assert invite.redeemed_at
    assert Client().post(accept).status_code == 404


def test_guest_reset_revokes_session_and_old_livekit_token(client, monkeypatch):
    teacher = User.objects.create_user("teacher", is_teacher=True)
    batch = Batch.objects.create(teacher=teacher, name="2025-29")
    student = BatchStudent.objects.create(batch=batch, roll_number="R1", name="Student")
    room = LabClass.objects.create(teacher=teacher, batch=batch, status=ClassStatus.ACTIVE)
    post_res = client.post("/join/", {"code": room.code, "roll_number": student.roll_number})
    assert post_res.url.startswith("/accounts/login/?role=student")
    response = private_join(client, room, student.roll_number)
    assert response.url == f"/{room.code}/"
    second_res = private_join(Client(), room, student.roll_number)
    assert second_res.url.startswith("/accounts/login/?role=student")
    attendance = room.attendance.get()
    def token_for(browser):
        return student_token(
            str(room.room_id), student_identity(attendance), student.name,
            signaling_binding(browser.session[CLASS_SESSION]["owner"]),
        )

    token = token_for(client)
    authorize = reverse("broadcast:authorize")
    assert Client().get(authorize, {"access_token": token}).status_code == 403
    assert client.get(authorize, {"access_token": token}).status_code == 204

    monkeypatch.setattr("broadcast.token.remote_participant", lambda *_: True)
    operator = Client()
    operator.force_login(teacher)
    guest_access = reverse("classes:guest-access", args=["classes", room.pk])
    reset = operator.post(guest_access, {"student": student.pk})
    assert reset.status_code == 200
    assert reset.context["link"].endswith("#" + reset.context["passcode"])
    assert client.get(authorize, {"access_token": token}).status_code == 403
    second = Client()
    assert second.post(
        "/join/", {"passcode": reset.context["passcode"]}
    )["Location"] == f"/{room.code}/"
    assert second.get(authorize, {"access_token": token}).status_code == 403
    assert second.get(authorize, {"access_token": token_for(second)}).status_code == 204


def test_legacy_invitation_preserves_id_and_requires_a_new_password(client, settings):
    settings.ACCOUNT_RATE_LIMITS = False
    settings.MAILERS = {"default": {"BACKEND": "django.core.mail.backends.locmem.EmailBackend"}}
    old = User.objects.create_user("legacy", password="temporary-old-password", is_teacher=True)
    batch = Batch.objects.create(teacher=old, name="2025-29")
    email = "legacy@example.com"
    token = "legacy-credential"
    invitation = TeacherInvitation.objects.create(
        email=email, digest=digest(token), expires_at=timezone.now() + timedelta(days=1),
        user=old,
    )
    response = client.post(reverse("accounts:accept-invite", args=[token]))
    assert response.url == reverse("account_reset_password")
    old.refresh_from_db()
    invitation.refresh_from_db()
    assert old.email == email
    assert not old.has_usable_password()
    assert batch.teacher_id == old.pk == invitation.user_id
    assert invitation.redeemed_at
    client.post(response.url, {"email": email})
    assert mail.outbox[0].to == [email]


def test_exam_payload_escapes_script_and_omits_hidden_cases(client):
    teacher = User.objects.create_user("teacher", is_teacher=True)
    batch = Batch.objects.create(teacher=teacher, name="2025-29")
    student = BatchStudent.objects.create(batch=batch, roll_number="R1", name="Student")
    exam = Exam.objects.create(teacher=teacher, batch=batch, status=ExamStatus.ACTIVE)
    question = ExamQuestion.objects.create(
        exam=exam, title="Sum",
        description_markdown="</script><script>throw Error('stored payload')</script>",
    )
    QuestionTestCase.objects.create(question=question, expected_output="visible-output")
    QuestionTestCase.objects.create(
        question=question, expected_output="secret-hidden-output", is_hidden=True,
    )
    page = private_join(client, exam, student.roll_number, follow=True)
    assert page.status_code == 200
    assert b"visible-output" in page.content
    assert b"secret-hidden-output" not in page.content
    assert b"</script><script>throw" not in page.content
    assert b"\\u003C/script\\u003E" in page.content
    policy = page.headers["Content-Security-Policy"]
    assert "'unsafe-inline'" not in policy.split("script-src ", 1)[1].split(";", 1)[0]
    nonce = re.search(r"'nonce-([^']+)'", policy)
    assert nonce
    assert f'nonce="{nonce[1]}"'.encode() in page.content
    assert page.headers["X-Frame-Options"] == "DENY"

    operator = Client()
    operator.force_login(teacher)
    question_api = reverse("exams:api-question", args=[exam.pk])
    assert operator.delete(
        question_api, {"id": question.pk}, content_type="application/json"
    ).status_code == 409
    assert exam.questions.filter(pk=question.pk).exists()


def test_question_save_retry_keeps_identity_and_rejects_stale_revision(client):
    teacher = User.objects.create_user("teacher", is_teacher=True)
    batch = Batch.objects.create(teacher=teacher, name="2025-29")
    exam = Exam.objects.create(teacher=teacher, batch=batch)
    client.force_login(teacher)
    url = reverse("exams:api-question", args=[exam.pk])
    data = {"title": "Draft", "client_key": str(uuid4())}
    first = client.post(url, data, content_type="application/json").json()["question"]
    retry = client.post(url, data, content_type="application/json").json()["question"]
    assert first["id"] == retry["id"]
    assert exam.questions.count() == 1
    other_tab = {"id": first["id"], "revision": first["revision"], "title": "Other edit"}
    assert client.post(url, other_tab, content_type="application/json").status_code == 409


def test_grader_only_commits_latest_verdict_and_redacts_hidden_output(
    client, settings, monkeypatch,
):
    settings.GRADER_URL = "http://grader.local"
    settings.GRADER_KEY = "test"
    teacher = User.objects.create_user("teacher", is_teacher=True)
    batch = Batch.objects.create(teacher=teacher, name="2025-29")
    student = BatchStudent.objects.create(batch=batch, roll_number="R1", name="Student")
    exam = Exam.objects.create(teacher=teacher, batch=batch, status=ExamStatus.ACTIVE)
    question = ExamQuestion.objects.create(exam=exam, title="Sum", function_name="main")
    QuestionTestCase.objects.create(question=question, expected_output="secret", is_hidden=True)
    private_join(client, exam, student.roll_number)
    participant = exam.participants.get()
    older, current = [
        GradeAttempt.objects.create(
            participant=participant, question=question, request_id=uuid4(),
            language="python", code=source,
        )
        for source in ("print('first')", "print('latest')")
    ]
    response = Mock()
    response.json.return_value = {
        "passed": True,
        "results": [{"passed": False, "actual_output": "secret", "error": "secret"}],
    }
    post = Mock(return_value=response)
    monkeypatch.setattr("exams.grading.requests.post", post)
    grade(current.pk)
    grade(older.pk)
    grade(current.pk)
    current.refresh_from_db()
    assert current.status == GradeStatus.GRADED
    submission = participant.submissions.get()
    assert submission.verified and not submission.passed
    assert submission.code == current.code
    assert submission.test_results == [{"passed": False, "is_hidden": True}]
    url = reverse("exams:session-status-api", args=[exam.code])
    assert b"secret" not in client.get(url, {"attempt": current.pk}).content
    assert post.call_count == 2
