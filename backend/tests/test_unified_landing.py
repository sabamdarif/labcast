# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
import pytest
from django.urls import reverse

from accounts.models import User
from attendance.models import Attendance
from classes.models import ClassStatus, LabClass
from devices.models import AccessRequest, AccessRequestStatus, Device, DeviceRole, DeviceStatus


@pytest.mark.django_db
def test_unified_landing_renders_both_student_and_teacher_forms(client):
    """The unified landing page at /accounts/login/ renders both role forms."""
    url = reverse("accounts:login")
    response = client.get(url)
    assert response.status_code == 200
    content = response.content.decode()

    # Check Role Slider
    assert "role-slider" in content
    assert 'data-role="student"' in content
    assert 'data-role="teacher"' in content

    # Check Student fields (readjusted to LabCast: code, name, roll_number, machine_number)
    assert 'name="code"' in content
    assert 'name="name"' in content
    assert 'name="roll_number"' in content
    assert 'name="machine_number"' in content
    assert 'name="os"' in content

    # Check Teacher fields
    assert 'name="username"' in content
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
    response = client.post(url, {"username": "nonexistent", "password": "wrongpassword"})
    assert response.status_code == 200
    assert response.context["active_role"] == "teacher"
    content = response.content.decode()
    assert "Invalid username or password" in content


@pytest.mark.django_db
def test_teacher_login_success_redirects_to_dashboard(client):
    """Valid teacher credentials successfully redirect to the dashboard."""
    teacher = User.objects.create_user("prof_smith", password="secretpassword", is_teacher=True)
    url = reverse("accounts:login")
    response = client.post(url, {"username": "prof_smith", "password": "secretpassword"})
    assert response.status_code == 302
    assert response["Location"] == reverse("dashboard")
    teacher.delete()


@pytest.mark.django_db
def test_student_join_invalid_code_redirects_with_error(client):
    """Student submitting an invalid class code gets redirected back with error message."""
    url = reverse("classes:join-by-code")
    payload = {
        "code": "999999",
        "name": "Alice",
        "roll_number": "R1",
        "machine_number": "PC-01",
    }
    response = client.post(url, payload)
    assert response.status_code == 302
    assert "role=student" in response["Location"]

    # Following the redirect should show the flash message and preserve role=student
    follow_resp = client.get(response["Location"])
    assert follow_resp.status_code == 200
    assert follow_resp.context["active_role"] == "student"
    assert "not found" in follow_resp.content.decode()


@pytest.mark.django_db
def test_student_join_unapproved_device_submits_access_request(client):
    """Unapproved device submitting class code creates access request and redirects."""
    teacher = User.objects.create_user("prof_jones", password="secretpassword", is_teacher=True)
    cls = LabClass.objects.create(teacher=teacher, name="CS101 Lab", status=ClassStatus.ACTIVE)

    url = reverse("classes:join-by-code")
    response = client.post(
        url,
        {
            "code": cls.code,
            "name": "Bob Student",
            "roll_number": "CS2026",
            "machine_number": "PC-08",
            "os": "Linux",
        },
    )
    assert response.status_code == 302
    assert f"/class/{cls.code}/" in response["Location"]
    assert "labcast_pat" in response.cookies

    # Verify device and access request
    device = Device.objects.filter(name="Bob Student").first()
    assert device is not None
    assert device.roll_number == "CS2026"
    assert device.machine_number == "PC-08"
    assert device.status == DeviceStatus.PENDING

    req = AccessRequest.objects.filter(device=device, lab_class=cls).first()
    assert req is not None
    assert req.status == AccessRequestStatus.PENDING

    cls.delete()
    teacher.delete()


@pytest.mark.django_db
def test_student_join_approved_device_enters_class_immediately(client):
    """Approved lab device submitting from landing page enters attendance immediately."""
    teacher = User.objects.create_user("prof_adams", password="secretpassword", is_teacher=True)
    cls = LabClass.objects.create(
        teacher=teacher, name="Operating Systems", status=ClassStatus.ACTIVE
    )

    Device.objects.create(
        last_seen_ip="127.0.0.1",
        status=DeviceStatus.APPROVED,
        role=DeviceRole.STUDENT,
        is_known_lab=True,
    )

    url = reverse("classes:join-by-code")
    response = client.post(
        url,
        {
            "code": cls.code,
            "name": "Charlie",
            "roll_number": "CS999",
            "machine_number": "PC-02",
            "os": "Linux",
        },
    )
    assert response.status_code == 302
    assert f"/class/{cls.code}/" in response["Location"]

    # Verify Attendance was created immediately
    attendance = Attendance.objects.filter(lab_class=cls, name="Charlie").first()
    assert attendance is not None
    assert attendance.roll_number == "CS999"
    assert attendance.machine_number == "PC-02"

    cls.delete()
    teacher.delete()


@pytest.mark.django_db
def test_get_join_redirects_to_landing_student_role(client):
    """Direct GET /join/ seamlessly redirects to unified landing with role=student."""
    response = client.get(reverse("classes:join-by-code"))
    assert response.status_code == 302
    assert "/accounts/login/" in response["Location"]
    assert "role=student" in response["Location"]
