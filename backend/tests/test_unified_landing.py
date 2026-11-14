# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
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
