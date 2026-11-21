# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Verify the teacher and student portal entry points."""

import pytest
from django.urls import reverse

from accounts.models import User
from attendance.models import Attendance
from classes.models import Batch, BatchStudent, ClassStatus, LabClass
from tests.conftest import private_join


@pytest.mark.django_db
def test_unified_landing_renders_both_student_and_teacher_forms(client):
    """The unified landing page at /accounts/login/ renders both role forms."""
    url = reverse("accounts:login")
    response = client.get(url)
    assert response.status_code == 200
    content = response.content.decode()

    assert "role-slider" in content
    assert 'data-role="student"' in content
    assert 'data-role="teacher"' in content

    assert 'name="code"' in content
    assert 'name="passcode"' in content
    assert 'name="roll_number"' in content

    assert 'name="login"' in content
    assert 'name="password"' in content


@pytest.mark.django_db
def test_unified_landing_role_query_param(client):
    """Role query parameter controls the default active role."""
    teacher_url = reverse("accounts:login") + "?role=teacher"
    resp = client.get(teacher_url)
    assert resp.status_code == 200
    assert resp.context["active_role"] == "teacher"

    student_url = reverse("accounts:login") + "?role=student"
    resp_student = client.get(student_url)
    assert resp_student.status_code == 200
    assert resp_student.context["active_role"] == "student"


@pytest.mark.django_db
def test_teacher_login_invalid_credentials_preserves_teacher_tab(client):
    """Invalid teacher login keeps the teacher tab active with error message."""
    url = reverse("accounts:login")
    response = client.post(url, {"login": "unknown@example.com", "password": "wrongpassword"})
    assert response.status_code == 200
    assert response.context["active_role"] == "teacher"
    content = response.content.decode()
    assert "form-error-banner" in content


@pytest.mark.django_db
def test_teacher_login_success_redirects_to_dashboard(client):
    """Valid teacher credentials successfully redirect to the dashboard."""
    teacher = User.objects.create_user("prof_smith", password="secretpassword", is_teacher=True)
    from allauth.account.models import EmailAddress

    teacher.email = "prof@example.com"
    teacher.save(update_fields=["email"])
    EmailAddress.objects.filter(user=teacher).delete()
    EmailAddress.objects.create(user=teacher, email=teacher.email, verified=True, primary=True)
    url = reverse("accounts:login")
    response = client.post(url, {"login": "prof@example.com", "password": "secretpassword"})
    assert response.status_code == 302
    assert response["Location"] == reverse("dashboard")
    teacher.delete()


@pytest.mark.django_db
def test_student_join_invalid_code_redirects_with_error(client):
    """Student submitting an invalid class code gets redirected back with error message."""
    url = reverse("classes:join-by-code")
    payload = {"code": "999999", "roll_number": "R1"}
    response = client.post(url, payload)
    assert response.status_code == 302
    assert "role=student" in response["Location"]

    follow_resp = client.get(response["Location"])
    assert follow_resp.status_code == 200
    assert follow_resp.context["active_role"] == "student"
    messages = [str(m) for m in follow_resp.context["messages"]]
    assert any("Unable to join" in m for m in messages)


@pytest.mark.django_db
def test_student_join_with_roll_on_roster_enters_class(client):
    """A roll on the batch roster joins immediately; the name comes from the roster."""
    teacher = User.objects.create_user("prof_adams", password="secretpassword", is_teacher=True)
    batch = Batch.objects.create(teacher=teacher, name="2025-29")
    cls = LabClass.objects.create(
        teacher=teacher, batch=batch, name="Operating Systems", status=ClassStatus.ACTIVE
    )
    BatchStudent.objects.create(batch=batch, roll_number="CS999", name="Charlie")

    response = private_join(client, cls, "CS999")

    assert response.status_code == 302
    assert f"/{cls.code}/" in response["Location"]

    attendance = Attendance.objects.filter(lab_class=cls).first()
    assert attendance is not None
    assert attendance.roll_number == "CS999"
    assert attendance.name == "Charlie"


@pytest.mark.django_db
def test_student_join_with_roll_not_on_roster_is_refused(client):
    teacher = User.objects.create_user("prof_jones", password="secretpassword", is_teacher=True)
    batch = Batch.objects.create(teacher=teacher, name="2025-29")
    cls = LabClass.objects.create(
        teacher=teacher, batch=batch, name="CS101 Lab", status=ClassStatus.ACTIVE
    )

    response = private_join(client, cls, "CS2026", follow=True)

    assert not Attendance.objects.filter(lab_class=cls).exists()
    messages = [str(m) for m in response.context["messages"]]
    assert any("Unable to join" in m for m in messages)


@pytest.mark.django_db
def test_get_join_redirects_to_landing_student_role(client):
    """Direct GET /join/ seamlessly redirects to unified landing with role=student."""
    response = client.get(reverse("classes:join-by-code"))
    assert response.status_code == 302
    assert "/accounts/login/" in response["Location"]
    assert "role=student" in response["Location"]


@pytest.mark.django_db
def test_teacher_passcode_join_with_roster(client):
    """Student joins using class PIN + teacher passcode + roll number."""
    teacher = User.objects.create_user("prof_passcode", password="secretpassword", is_teacher=True)
    assert len(teacher.private_code) >= 6
    batch = Batch.objects.create(teacher=teacher, name="2026-30")
    cls = LabClass.objects.create(
        teacher=teacher, batch=batch, name="Networks Lab", status=ClassStatus.ACTIVE
    )
    BatchStudent.objects.create(batch=batch, roll_number="NET101", name="Alice Smith")

    url = reverse("classes:join-by-code")
    resp_bad_pass = client.post(
        url,
        {"code": cls.code, "passcode": "WRONG1", "roll_number": "NET101"},
        follow=True,
    )
    assert not Attendance.objects.filter(lab_class=cls).exists()
    assert any("Invalid private passcode" in str(m) for m in resp_bad_pass.context["messages"])

    resp_bad_roll = client.post(
        url,
        {"code": cls.code, "passcode": teacher.private_code, "roll_number": "UNKNOWN999"},
        follow=True,
    )
    assert not Attendance.objects.filter(lab_class=cls).exists()
    assert any("not on the roster" in str(m) for m in resp_bad_roll.context["messages"])

    resp_ok = client.post(
        url,
        {"code": cls.code, "passcode": teacher.private_code, "roll_number": "net101"},
    )
    assert resp_ok.status_code == 302
    assert f"/{cls.code}/" in resp_ok["Location"]
    attendance = Attendance.objects.filter(lab_class=cls).first()
    assert attendance is not None
    assert attendance.roll_number == "NET101"
    assert attendance.name == "Alice Smith"


@pytest.mark.django_db
def test_direct_join_link_and_regenerate_passcode(client):
    """Direct link /<passcode>/<code>/ redirects to login with prefilled values."""
    teacher = User.objects.create_user("prof_direct", password="secretpassword", is_teacher=True)
    batch = Batch.objects.create(teacher=teacher, name="2026-30")
    cls = LabClass.objects.create(
        teacher=teacher, batch=batch, name="Cloud Lab", status=ClassStatus.ACTIVE
    )

    direct_url = f"/{teacher.private_code}/{cls.code}/"
    resp = client.get(direct_url)
    assert resp.status_code == 302
    assert f"code={cls.code}" in resp["Location"]
    assert f"passcode={teacher.private_code}" in resp["Location"]
    assert "role=student" in resp["Location"]

    client.force_login(teacher)
    dash_resp = client.get(reverse("dashboard"))
    assert dash_resp.status_code == 200
    assert teacher.private_code in dash_resp.content.decode()

    old_code = teacher.private_code
    regen_resp = client.post(reverse("regenerate-passcode"))
    assert regen_resp.status_code == 302
    teacher.refresh_from_db()
    assert teacher.private_code != old_code


@pytest.mark.django_db
def test_teacher_signup_page_renders_with_form(client):
    """The teacher signup page renders successfully with email and password fields."""
    url = reverse("accounts:signup")
    response = client.get(url)
    assert response.status_code == 200
    content = response.content.decode()
    assert 'name="email"' in content
    assert 'name="password1"' in content
    assert 'name="password2"' in content
    assert "Sign Up as Teacher" in content


@pytest.mark.django_db
def test_login_page_links_to_signup(client):
    """The login page contains links for teachers to create an account."""
    url = reverse("accounts:login")
    response = client.get(url)
    assert response.status_code == 200
    content = response.content.decode()
    assert reverse("accounts:signup") in content


@pytest.mark.django_db
def test_google_adapter_allows_signup_and_activates_teacher(rf):
    """GoogleAdapter allows open registration and activates new users as teachers."""
    from allauth.socialaccount.models import SocialAccount, SocialLogin
    from django.contrib.sessions.middleware import SessionMiddleware
    from django.http import HttpResponse

    from accounts.invitations import GoogleAdapter

    adapter = GoogleAdapter()
    request = rf.get("/accounts/auth/google/login/")
    middleware = SessionMiddleware(lambda _req: HttpResponse())
    middleware.process_request(request)
    request.session.save()

    user = User(username="google_prof", email="google_prof@example.com")
    from allauth.account.models import EmailAddress

    sociallogin = SocialLogin(
        user=user, account=SocialAccount(provider="google", uid="g123"),
        email_addresses=[EmailAddress(email=user.email, verified=True, primary=True)],
    )

    assert adapter.is_open_for_signup(request, sociallogin) is True

    saved = adapter.save_user(request, sociallogin)
    assert saved.is_teacher is True
    assert bool(saved.private_code) is True
