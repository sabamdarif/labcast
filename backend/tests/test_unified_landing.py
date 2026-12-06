# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Verify the teacher and student portal entry points."""

import pytest
from django.contrib.auth.hashers import make_password
from django.urls import reverse

from accounts.models import StudentAccount, User
from attendance.models import Attendance
from classes.models import Batch, BatchStudent, ClassStatus, LabClass
from exams.models import Exam, ExamStatus
from tests.conftest import student_join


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

    assert 'name="email"' in content
    assert 'action="/students/login/"' in content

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
@pytest.mark.parametrize("path", ["/123456/", "/class/123456/", "/exam/123456/"])
def test_room_links_open_unified_student_login_with_return_target(client, path):
    target = path + "?from=shared&group=2"
    response = client.get(target, follow=True)
    assert response.redirect_chain == [(reverse("accounts:login", query={
        "role": "student", "next": target,
    }), 302)]
    assert response.context["active_role"] == "student"
    content = response.content.decode()
    assert "signin-required" in content
    assert "Please sign in to continue." in content
    assert f'name="next" value="{path}?from=shared&amp;group=2"' in content


@pytest.mark.django_db
@pytest.mark.parametrize("role", ["student", "teacher"])
def test_ordinary_portal_visit_has_no_signin_highlight(client, role):
    response = client.get(reverse("accounts:login"), {"role": role})
    assert b"signin-required" not in response.content
    assert b"Please sign in to continue." not in response.content


@pytest.mark.django_db
@pytest.mark.parametrize("room_kind", ["class", "exam"])
@pytest.mark.parametrize("ajax", [False, True])
def test_portal_student_login_preserves_room_link_after_bad_password(client, room_kind, ajax):
    teacher = User.objects.create_user("portal-return-teacher", is_teacher=True)
    batch = Batch.objects.create(teacher=teacher, name="Portal return")
    if room_kind == "class":
        room = LabClass.objects.create(teacher=teacher, batch=batch, name="Class")
        path = reverse("classes:join", args=[room.code])
    else:
        exam = Exam.objects.create(teacher=teacher, batch=batch, status=ExamStatus.ACTIVE)
        path = reverse("exams:workspace", args=[exam.code])
    account = StudentAccount.objects.create(
        email="portal-return@example.test", password=make_password("student-passphrase-2093"),
    )
    batch.students.create(roll_number="R01", name="Ada", email=account.email, account=account)
    headers = {"x-requested-with": "XMLHttpRequest"} if ajax else {}
    payload = {"email": account.email, "password": "wrong-password", "next": path}
    failed = client.post(reverse("students:login"), payload, headers=headers)
    if ajax:
        assert failed.status_code == 400
        assert "Incorrect password" in failed.json()["error"]
    else:
        assert failed.url == reverse("accounts:login", query={"role": "student", "next": path})
        retry = client.get(failed.url)
        assert b"Incorrect password" in retry.content
        assert f'name="next" value="{path}"' in retry.content.decode()
    payload["password"] = "student-passphrase-2093"
    success = client.post(reverse("students:login"), payload, headers=headers)
    if ajax:
        assert success.json() == {"ok": True, "redirect": path}
    else:
        assert success.url == path
    assert client.get(path).status_code == 200


@pytest.mark.django_db
@pytest.mark.parametrize("target", ["/123456/", "https://outside.example/", "//outside.example/"])
def test_old_student_login_url_uses_portal_and_rejects_external_targets(client, target):
    response = client.get(reverse("students:login"), {"next": target})
    query = {"role": "student"}
    if target == "/123456/":
        query["next"] = target
    assert response.url == reverse("accounts:login", query=query)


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
def test_student_join_code_requires_sign_in(client):
    response = client.post(reverse("classes:join-by-code"), {"code": "999999"})
    assert response.url == reverse("students:login")


@pytest.mark.django_db
def test_student_join_with_roll_on_roster_enters_class(client):
    """A roll on the batch roster joins immediately; the name comes from the roster."""
    teacher = User.objects.create_user("prof_adams", password="secretpassword", is_teacher=True)
    batch = Batch.objects.create(teacher=teacher, name="2025-29")
    cls = LabClass.objects.create(
        teacher=teacher, batch=batch, name="Operating Systems", status=ClassStatus.ACTIVE
    )
    BatchStudent.objects.create(batch=batch, roll_number="CS999", name="Charlie")

    response = student_join(client, cls, "CS999")

    assert response.status_code == 200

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

    response = student_join(client, cls, "CS2026", follow=True)

    assert not Attendance.objects.filter(lab_class=cls).exists()
    assert response.status_code == 403


@pytest.mark.django_db
def test_get_join_redirects_to_student_dashboard(client):
    response = client.get(reverse("classes:join-by-code"))
    assert response.url == reverse("students:dashboard")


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


@pytest.mark.django_db
def test_teacher_login_student_email_cross_detection(client):
    StudentAccount.objects.create(email="student@example.test", password="some-password-12345")
    url = reverse("accounts:login")
    response = client.post(
        url,
        {"login": "student@example.test", "password": "anypassword12345"},
        headers={"x-requested-with": "XMLHttpRequest", "accept": "application/json"},
    )
    assert response.status_code == 400
    assert "registered as a student account" in response.json()["error"]


@pytest.mark.django_db
def test_teacher_login_ajax_response(client):
    url = reverse("accounts:login")
    response = client.post(
        url,
        {"login": "unknown_prof@example.test", "password": "anypassword12345"},
        headers={"x-requested-with": "XMLHttpRequest", "accept": "application/json"},
    )
    assert response.status_code == 400
    assert "No teacher account found" in response.json()["error"]


@pytest.mark.django_db
def test_student_login_from_portal_fallback_redirects_to_portal(client):
    url = reverse("students:login")
    response = client.post(
        url,
        {"email": "unknown@example.test", "password": "badpassword", "source": "portal"},
    )
    assert response.status_code == 302
    assert response.url == reverse("accounts:login") + "?role=student"


def _assert_global_footer_and_about_dialog(html):
    assert 'class="site-footer"' in html
    assert "LabCast &bull; Real-Time Classroom Screen Broadcast" in html
    assert 'href="https://github.com/sabamdarif/labcast/issues/new"' in html
    assert 'id="about-us-btn"' in html
    assert 'id="about-dialog"' in html
    for token in (
        "Mohammad Arif",
        "Main Developer",
        "https://github.com/sabamdarif",
        "https://www.linkedin.com/in/sabamdarif",
        "Faizan Fatmi",
        "Contributor",
        "https://github.com/faizanfatmi",
        "https://www.linkedin.com/in/faizan-fatmi/",
        "MD Rayyan Akhtar",
        "https://github.com/coder-ray-8055",
        "https://www.linkedin.com/in/md-rayyan-akhtar-7869863b2/",
        "Kinshuk Banerjee",
        "Assisted by",
        "https://www.linkedin.com/in/profkinshukbanerjee/",
    ):
        assert token in html


@pytest.mark.django_db
def test_global_footer_renders_on_portal_and_app_pages(client):
    for url in (reverse("accounts:login"), reverse("accounts:signup")):
        resp = client.get(url)
        assert resp.status_code == 200
        _assert_global_footer_and_about_dialog(resp.content.decode())

    teacher = User.objects.create_user(
        "footer_teacher", email="footer_teacher@example.com", password="secretpassword",
        is_teacher=True,
    )
    client.force_login(teacher)
    dash_resp = client.get(reverse("dashboard"))
    assert dash_resp.status_code == 200
    _assert_global_footer_and_about_dialog(dash_resp.content.decode())

    client.logout()
    student = StudentAccount.objects.create(
        email="footer_student@example.test",
        password=make_password("student-passphrase-2093"),
    )
    batch = Batch.objects.create(teacher=teacher, name="Footer Batch")
    batch.students.create(
        roll_number="F01", name="Footer Student", email=student.email, account=student
    )
    login_resp = client.post(
        reverse("students:login"),
        {"email": student.email, "password": "student-passphrase-2093"},
    )
    assert login_resp.status_code == 302
    student_resp = client.get(reverse("students:dashboard"))
    assert student_resp.status_code == 200
    _assert_global_footer_and_about_dialog(student_resp.content.decode())
