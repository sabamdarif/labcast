# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
import pytest
from django.test import RequestFactory

from accounts.models import User
from classes.models import LabClass
from devices.middleware import DeviceDetectionMiddleware, get_client_ip
from devices.models import (
    AccessRequest,
    AccessRequestStatus,
    Device,
    DeviceRole,
    DeviceStatus,
)

# ---------------------------------------------------------------------------
# get_client_ip helper
# ---------------------------------------------------------------------------


def test_get_client_ip_returns_remote_addr():
    factory = RequestFactory()
    request = factory.get("/", REMOTE_ADDR="10.0.0.1")
    assert get_client_ip(request) == "10.0.0.1"


def test_get_client_ip_empty_when_missing():
    factory = RequestFactory()
    request = factory.get("/")
    request.META.pop("REMOTE_ADDR", None)
    assert get_client_ip(request) == ""


# ---------------------------------------------------------------------------
# DeviceDetectionMiddleware
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_middleware_attaches_client_ip():
    device = Device.objects.create(last_seen_ip="10.0.0.2")
    factory = RequestFactory()
    request = factory.get("/", REMOTE_ADDR="10.0.0.2")
    called = {}

    def get_response(req):
        called["ip"] = req.client_ip
        called["device"] = req.device
        from django.http import HttpResponse

        return HttpResponse()

    middleware = DeviceDetectionMiddleware(get_response)
    middleware(request)

    assert called["ip"] == "10.0.0.2"
    assert called["device"] == device
    device.delete()


@pytest.mark.django_db
def test_middleware_device_none_for_unknown_ip():
    factory = RequestFactory()
    request = factory.get("/", REMOTE_ADDR="10.0.0.99")
    called = {}

    def get_response(req):
        called["device"] = req.device
        from django.http import HttpResponse

        return HttpResponse()

    middleware = DeviceDetectionMiddleware(get_response)
    middleware(request)
    assert called["device"] is None


# ---------------------------------------------------------------------------
# AccessRequest model (tied to a class)
# ---------------------------------------------------------------------------


def _teacher(name: str = "p4_teacher") -> User:
    return User.objects.create_user(name, password="pass", is_teacher=True)


def _cls(teacher: User) -> LabClass:
    return LabClass.objects.create(name="Phase 4 Class", teacher=teacher)


@pytest.mark.django_db
def test_access_request_str():
    teacher = _teacher()
    cls = _cls(teacher)
    device = Device.objects.create(last_seen_ip="10.0.1.1")
    ar = AccessRequest.objects.create(device=device, lab_class=cls, ip_address="10.0.1.1")
    assert str(ar) == f"Request {device.pk} -> {cls.pk} [PENDING]"
    ar.delete()
    device.delete()
    cls.delete()
    teacher.delete()


@pytest.mark.django_db
def test_access_request_approve():
    teacher = _teacher()
    cls = _cls(teacher)
    device = Device.objects.create(last_seen_ip="10.0.1.2")
    ar = AccessRequest.objects.create(device=device, lab_class=cls, ip_address="10.0.1.2")
    ar.approve(teacher)
    ar.refresh_from_db()
    device.refresh_from_db()
    assert ar.status == AccessRequestStatus.APPROVED
    assert ar.resolved_by == teacher
    assert ar.resolved_at is not None
    assert device.status == DeviceStatus.APPROVED
    ar.delete()
    device.delete()
    cls.delete()
    teacher.delete()


@pytest.mark.django_db
def test_access_request_reject_returns_device_to_pending():
    teacher = _teacher()
    cls = _cls(teacher)
    device = Device.objects.create(
        last_seen_ip="10.0.1.3", role=DeviceRole.STUDENT, status=DeviceStatus.PENDING
    )
    device.name = "Alice"
    device.save(update_fields=["name"])
    ar = AccessRequest.objects.create(device=device, lab_class=cls, ip_address="10.0.1.3")
    ar.reject(teacher)
    ar.refresh_from_db()
    device.refresh_from_db()
    assert ar.status == AccessRequestStatus.REJECTED
    assert device.status == DeviceStatus.PENDING  # may ask again
    assert device.name == ""  # identity cleared
    ar.delete()
    device.delete()
    cls.delete()
    teacher.delete()


# ---------------------------------------------------------------------------
# Device role field
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_device_role_defaults_to_student():
    d = Device.objects.create(last_seen_ip="10.0.2.1")
    assert d.role == DeviceRole.STUDENT
    d.delete()


@pytest.mark.django_db
def test_device_role_can_be_teacher():
    d = Device.objects.create(last_seen_ip="10.0.2.2", role=DeviceRole.TEACHER)
    assert d.role == DeviceRole.TEACHER
    d.delete()


# ---------------------------------------------------------------------------
# Host panel views (teacher devices)
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_host_panel_requires_superuser(client):
    teacher = _teacher()
    client.login(username="p4_teacher", password="pass")
    response = client.get("/host/")
    assert response.status_code == 403
    teacher.delete()


@pytest.mark.django_db
def test_host_panel_accessible_to_superuser(client):
    su = User.objects.create_superuser("panel_su", password="pass")
    client.login(username="panel_su", password="pass")
    response = client.get("/host/")
    assert response.status_code == 200
    su.delete()


@pytest.mark.django_db
def test_register_teacher_device(client):
    su = User.objects.create_superuser("reg_su", password="pass")
    client.login(username="reg_su", password="pass")
    response = client.post(
        "/host/teacher-devices/register/",
        {
            "ip_address": "10.0.6.1",
            "username": "t_teacher",
            "password": "secret123",
            "label": "Teacher PC",
        },
    )
    assert response.status_code == 302
    d = Device.objects.get(last_seen_ip="10.0.6.1")
    assert d.role == DeviceRole.TEACHER
    assert d.status == DeviceStatus.APPROVED
    assert d.user is not None
    assert d.user.username == "t_teacher"
    assert d.user.is_teacher is True
    su.delete()
