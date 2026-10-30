# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
import pytest
from django.http import HttpResponse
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

PAT = "labcast_pat"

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


# Django only ever sees Caddy's bridge address; these pin the forwarding rules
# that keep every LAN client from collapsing onto one identity.
CADDY = "172.28.0.5"


def test_get_client_ip_uses_forwarded_for_behind_caddy():
    request = RequestFactory().get(
        "/", REMOTE_ADDR=CADDY, HTTP_X_FORWARDED_FOR="192.168.1.50"
    )
    assert get_client_ip(request) == "192.168.1.50"


def test_get_client_ip_takes_leftmost_forwarded_entry():
    request = RequestFactory().get(
        "/", REMOTE_ADDR=CADDY, HTTP_X_FORWARDED_FOR="192.168.1.50, 10.0.0.9"
    )
    assert get_client_ip(request) == "192.168.1.50"


def test_get_client_ip_ignores_forwarded_for_from_untrusted_peer():
    """A direct request must not be able to name its own address."""
    request = RequestFactory().get(
        "/", REMOTE_ADDR="192.168.1.99", HTTP_X_FORWARDED_FOR="10.0.0.1"
    )
    assert get_client_ip(request) == "192.168.1.99"


def test_get_client_ip_trusts_loopback_proxy():
    request = RequestFactory().get(
        "/", REMOTE_ADDR="127.0.0.1", HTTP_X_FORWARDED_FOR="192.168.1.77"
    )
    assert get_client_ip(request) == "192.168.1.77"


def test_get_client_ip_falls_back_when_forwarded_for_blank():
    request = RequestFactory().get("/", REMOTE_ADDR=CADDY, HTTP_X_FORWARDED_FOR="  ")
    assert get_client_ip(request) == CADDY


@pytest.mark.django_db
def test_middleware_issues_pat_for_teacher_device_behind_caddy():
    """The bug behind 'Share Screen' answering 403: no PAT ever got issued."""
    from devices.models import DeviceToken

    device = Device.objects.create(
        last_seen_ip="192.168.1.50",
        role=DeviceRole.TEACHER,
        status=DeviceStatus.APPROVED,
    )
    request = RequestFactory().get(
        "/", REMOTE_ADDR=CADDY, HTTP_X_FORWARDED_FOR="192.168.1.50"
    )
    seen = {}

    def get_response(req):
        from django.http import HttpResponse

        seen["device"] = req.device
        return HttpResponse()

    response = DeviceDetectionMiddleware(get_response)(request)

    assert seen["device"] == device
    assert response.cookies[PAT].value
    assert DeviceToken.objects.filter(device=device).exists()
    device.delete()


@pytest.mark.django_db
def test_middleware_refreshes_last_seen_ip_after_roaming():
    from devices.models import DeviceToken

    device = Device.objects.create(
        last_seen_ip="192.168.1.50",
        role=DeviceRole.STUDENT,
        status=DeviceStatus.APPROVED,
    )
    raw = DeviceToken.issue(device, "192.168.1.50")
    request = RequestFactory().get(
        "/", REMOTE_ADDR=CADDY, HTTP_X_FORWARDED_FOR="192.168.1.77"
    )
    request.COOKIES[PAT] = raw

    DeviceDetectionMiddleware(lambda req: HttpResponse())(request)

    device.refresh_from_db()
    assert device.last_seen_ip == "192.168.1.77"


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
