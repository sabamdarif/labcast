# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
import pytest
from django.urls import reverse

from accounts.models import User
from classes.models import ClassStatus, LabClass
from devices.models import Device, DeviceStatus

# ---------------------------------------------------------------------------
# accounts.User
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_teacher_user_flags():
    t = User.objects.create_user("teacher1", password="x", is_teacher=True)
    assert t.is_teacher
    assert not t.is_superuser
    assert str(t) == "teacher1 (teacher)"
    t.delete()


@pytest.mark.django_db
def test_admin_user_flags():
    a = User.objects.create_superuser("admin1", password="x")
    assert a.is_superuser
    assert not a.is_teacher
    assert str(a) == "admin1 (admin)"
    a.delete()


# ---------------------------------------------------------------------------
# devices.Device
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_device_defaults_to_pending():
    d = Device.objects.create(last_seen_ip="192.168.1.100", hostname="pc-lab-01")
    assert d.status == DeviceStatus.PENDING
    assert not d.is_authorized
    d.delete()


@pytest.mark.django_db
def test_device_is_authorized_when_approved():
    d = Device.objects.create(last_seen_ip="192.168.1.101")
    d.status = DeviceStatus.APPROVED
    d.save()
    assert d.is_authorized
    d.delete()


@pytest.mark.django_db
def test_device_known_lab_default_false():
    d = Device.objects.create(last_seen_ip="192.168.1.102")
    assert d.is_known_lab is False
    d.delete()


# ---------------------------------------------------------------------------
# classes.LabClass — code + lifecycle
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_labclass_code_is_six_digits():
    teacher = User.objects.create_user("tteacher", password="x", is_teacher=True)
    cls = LabClass.objects.create(name="CS101", teacher=teacher)
    assert len(cls.code) == 6
    assert cls.code.isdigit()
    cls.delete()
    teacher.delete()


@pytest.mark.django_db
def test_labclass_codes_are_unique():
    teacher = User.objects.create_user("tteacher2", password="x", is_teacher=True)
    a = LabClass.objects.create(name="A", teacher=teacher)
    b = LabClass.objects.create(name="B", teacher=teacher)
    assert a.code != b.code
    a.delete()
    b.delete()
    teacher.delete()


@pytest.mark.django_db
def test_labclass_lifecycle():
    teacher = User.objects.create_user("tteacher3", password="x", is_teacher=True)
    cls = LabClass.objects.create(name="CS101", teacher=teacher)

    assert cls.status == ClassStatus.PENDING
    assert cls.started_at is None

    cls.start()
    assert cls.status == ClassStatus.ACTIVE
    assert cls.started_at is not None

    cls.end()
    assert cls.status == ClassStatus.ENDED
    assert cls.ended_at is not None

    cls.delete()
    teacher.delete()


@pytest.mark.django_db
def test_labclass_start_idempotent():
    teacher = User.objects.create_user("tteacher4", password="x", is_teacher=True)
    cls = LabClass.objects.create(name="CS102", teacher=teacher)
    cls.start()
    first_started = cls.started_at
    cls.start()  # should not change anything
    assert cls.started_at == first_started
    cls.delete()
    teacher.delete()


# ---------------------------------------------------------------------------
# Auth views
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_login_page_accessible(client):
    url = reverse("accounts:login")
    response = client.get(url)
    assert response.status_code == 200


@pytest.mark.django_db
def test_root_redirects_unauthenticated_to_login(client):
    response = client.get("/")
    assert response.status_code == 302
    assert "/accounts/login/" in response["Location"]


@pytest.mark.django_db
def test_dashboard_redirects_unauthenticated(client):
    response = client.get("/dashboard/")
    assert response.status_code == 302
    assert "/accounts/login/" in response["Location"]


@pytest.mark.django_db
def test_dashboard_accessible_to_teacher(client):
    teacher = User.objects.create_user("dashteacher", password="pass", is_teacher=True)
    client.login(username="dashteacher", password="pass")
    response = client.get("/dashboard/")
    assert response.status_code == 200
    teacher.delete()


@pytest.mark.django_db
def test_dashboard_forbidden_for_non_teacher(client):
    admin = User.objects.create_superuser("dashadmin", password="pass")
    client.login(username="dashadmin", password="pass")
    response = client.get("/dashboard/")
    assert response.status_code == 403
    admin.delete()


@pytest.mark.django_db
def test_root_sends_teacher_to_dashboard(client):
    teacher = User.objects.create_user("rootteacher", password="pass", is_teacher=True)
    client.login(username="rootteacher", password="pass")
    response = client.get("/")
    assert response.status_code == 302
    assert response["Location"].endswith("/dashboard/")
    teacher.delete()


@pytest.mark.django_db
def test_root_sends_superuser_to_host(client):
    su = User.objects.create_superuser("rootsu", password="pass")
    client.login(username="rootsu", password="pass")
    response = client.get("/")
    assert response.status_code == 302
    assert response["Location"].endswith("/host/")
    su.delete()
