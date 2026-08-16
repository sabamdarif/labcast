# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
import pytest
from django.test import RequestFactory

from accounts.models import User
from devices.middleware import DeviceDetectionMiddleware, get_client_ip
from devices.models import (
    AccessRequest,
    AccessRequestStatus,
    Device,
    DeviceRole,
    DeviceStatus,
    RegisteredIP,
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
# AccessRequest model
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_access_request_str():
    device = Device.objects.create(last_seen_ip="10.0.1.1")
    ar = AccessRequest.objects.create(device=device, ip_address="10.0.1.1")
    assert "10.0.1.1" in str(ar)
    assert "PENDING" in str(ar)
    ar.delete()
    device.delete()


@pytest.mark.django_db
def test_access_request_approve():
    teacher = User.objects.create_user("t_approve", password="x", is_teacher=True)
    device = Device.objects.create(last_seen_ip="10.0.1.2")
    ar = AccessRequest.objects.create(device=device, ip_address="10.0.1.2")
    ar.approve(teacher)
    ar.refresh_from_db()
    device.refresh_from_db()
    assert ar.status == AccessRequestStatus.APPROVED
    assert ar.resolved_by == teacher
    assert ar.resolved_at is not None
    assert device.status == DeviceStatus.APPROVED
    ar.delete()
    device.delete()
    teacher.delete()


@pytest.mark.django_db
def test_access_request_reject():
    teacher = User.objects.create_user("t_reject", password="x", is_teacher=True)
    device = Device.objects.create(last_seen_ip="10.0.1.3")
    ar = AccessRequest.objects.create(device=device, ip_address="10.0.1.3")
    ar.reject(teacher)
    ar.refresh_from_db()
    device.refresh_from_db()
    assert ar.status == AccessRequestStatus.REJECTED
    assert device.status == DeviceStatus.REJECTED
    ar.delete()
    device.delete()
    teacher.delete()


# ---------------------------------------------------------------------------
# RegisteredIP model
# ---------------------------------------------------------------------------


@pytest.mark.django_db(transaction=True)
def test_registered_ip_str_and_unique():
    from django.db import IntegrityError

    ip = RegisteredIP.objects.create(ip_address="192.168.1.50", label="Lab 1 Seat 1")
    assert str(ip) == "192.168.1.50"
    with pytest.raises(IntegrityError):
        RegisteredIP.objects.create(ip_address="192.168.1.50")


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
# EnrollView
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_enroll_get(client):
    response = client.get("/enroll/")
    assert response.status_code == 200


@pytest.mark.django_db
def test_enroll_post_creates_device_and_request(client):
    response = client.post("/enroll/", REMOTE_ADDR="10.0.3.1")
    assert response.status_code == 302
    assert Device.objects.filter(last_seen_ip="10.0.3.1").exists()
    device = Device.objects.get(last_seen_ip="10.0.3.1")
    assert AccessRequest.objects.filter(device=device, status=AccessRequestStatus.PENDING).exists()


@pytest.mark.django_db
def test_enroll_post_no_duplicate_pending(client):
    device = Device.objects.create(last_seen_ip="10.0.3.2")
    AccessRequest.objects.create(device=device, ip_address="10.0.3.2")
    client.post("/enroll/", REMOTE_ADDR="10.0.3.2")
    pending = AccessRequest.objects.filter(device=device, status=AccessRequestStatus.PENDING)
    assert pending.count() == 1


# ---------------------------------------------------------------------------
# EnrollStatusView
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_enroll_status_shows_pending(client):
    device = Device.objects.create(last_seen_ip="10.0.4.1")
    AccessRequest.objects.create(device=device, ip_address="10.0.4.1")
    response = client.get("/enroll/status/", REMOTE_ADDR="10.0.4.1")
    assert response.status_code == 200
    assert b"PENDING" in response.content or b"Pending" in response.content


# ---------------------------------------------------------------------------
# PendingRequestsView
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_pending_requests_requires_teacher(client):
    response = client.get("/dashboard/requests/")
    assert response.status_code == 302


@pytest.mark.django_db
def test_pending_requests_accessible_to_teacher(client):
    teacher = User.objects.create_user("req_teacher", password="pass", is_teacher=True)
    client.login(username="req_teacher", password="pass")
    response = client.get("/dashboard/requests/")
    assert response.status_code == 200
    teacher.delete()


# ---------------------------------------------------------------------------
# ApproveRequestView / RejectRequestView
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_approve_request_view(client):
    teacher = User.objects.create_user("app_teacher", password="pass", is_teacher=True)
    device = Device.objects.create(last_seen_ip="10.0.5.1")
    ar = AccessRequest.objects.create(device=device, ip_address="10.0.5.1")
    client.login(username="app_teacher", password="pass")
    response = client.post(f"/dashboard/requests/{ar.pk}/approve/")
    assert response.status_code == 302
    ar.refresh_from_db()
    assert ar.status == AccessRequestStatus.APPROVED
    teacher.delete()


@pytest.mark.django_db
def test_reject_request_view(client):
    teacher = User.objects.create_user("rej_teacher", password="pass", is_teacher=True)
    device = Device.objects.create(last_seen_ip="10.0.5.2")
    ar = AccessRequest.objects.create(device=device, ip_address="10.0.5.2")
    client.login(username="rej_teacher", password="pass")
    response = client.post(f"/dashboard/requests/{ar.pk}/reject/")
    assert response.status_code == 302
    ar.refresh_from_db()
    assert ar.status == AccessRequestStatus.REJECTED
    teacher.delete()


# ---------------------------------------------------------------------------
# Host panel views
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_host_panel_requires_superuser(client):
    teacher = User.objects.create_user("panel_teacher", password="pass", is_teacher=True)
    client.login(username="panel_teacher", password="pass")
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
    # Teacher account must be created and linked.
    assert d.user is not None
    assert d.user.username == "t_teacher"
    assert d.user.is_teacher is True
    su.delete()


@pytest.mark.django_db
def test_add_and_remove_lab_ip(client):
    su = User.objects.create_superuser("labip_su", password="pass")
    client.login(username="labip_su", password="pass")
    client.post("/host/lab-ips/add/", {"ip_address": "192.168.2.10", "label": ""})
    assert RegisteredIP.objects.filter(ip_address="192.168.2.10").exists()
    ip_obj = RegisteredIP.objects.get(ip_address="192.168.2.10")
    client.post(f"/host/lab-ips/{ip_obj.pk}/remove/")
    assert not RegisteredIP.objects.filter(ip_address="192.168.2.10").exists()
    su.delete()
