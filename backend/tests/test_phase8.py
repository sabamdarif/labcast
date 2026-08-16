# SPDX-FileCopyrightText: 2026 DEV_Faizan <238895052+faizanfatmi@users.noreply.github.com>
"""
Phase 8 — LiveKit integration tests.

Covers: token generation (format + grants), TeacherBroadcastView access control,
and the "joined" state LiveKit context injection in ClassJoinView.
"""

import base64
import json

import pytest
from django.conf import settings

from accounts.models import User
from attendance.models import Attendance
from broadcast.token import browser_livekit_url, student_token, teacher_token
from classes.models import LabClass
from devices.models import Device, DeviceRole, DeviceStatus, DeviceToken

PAT = settings.PAT_COOKIE_NAME


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _decode_jwt_payload(token: str) -> dict:
    """Decode the JWT payload without signature verification (tests only)."""
    payload = token.split(".")[1]
    payload += "=" * (-len(payload) % 4)  # restore base64 padding
    return json.loads(base64.urlsafe_b64decode(payload))


def _teacher(name: str = "p8_teacher") -> User:
    return User.objects.create_user(name, password="pass", is_teacher=True)


def _teacher_device(ip: str) -> tuple[Device, str]:
    """Create an approved teacher device and return (device, raw_pat)."""
    device = Device.objects.create(
        last_seen_ip=ip, role=DeviceRole.TEACHER, status=DeviceStatus.APPROVED
    )
    return device, DeviceToken.issue(device, ip)


def _student_device(ip: str) -> tuple[Device, str]:
    device = Device.objects.create(
        last_seen_ip=ip, role=DeviceRole.STUDENT, status=DeviceStatus.APPROVED
    )
    return device, DeviceToken.issue(device, ip)


def _active_class(teacher: User) -> LabClass:
    cls = LabClass.objects.create(name="Phase 8 Test Class", teacher=teacher)
    cls.start()
    return cls


# ---------------------------------------------------------------------------
# Token generation
# ---------------------------------------------------------------------------


def test_teacher_token_is_jwt():
    token = teacher_token("room-abc", "teacher-1")
    assert isinstance(token, str)
    assert token.count(".") == 2, "Expected a three-part JWT"


def test_student_token_is_jwt():
    token = student_token("room-abc", "device-1", "Alice")
    assert isinstance(token, str)
    assert token.count(".") == 2


def test_teacher_token_can_publish():
    token = teacher_token("room-xyz", "teacher-1")
    payload = _decode_jwt_payload(token)
    # LiveKit embeds grants under the "video" claim
    assert payload["video"]["canPublish"] is True
    assert payload["video"]["canSubscribe"] is True
    assert payload["video"]["room"] == "room-xyz"


def test_student_token_cannot_publish():
    token = student_token("room-xyz", "device-7", "Bob")
    payload = _decode_jwt_payload(token)
    assert payload["video"]["canPublish"] is False
    assert payload["video"]["canSubscribe"] is True
    assert payload["video"]["room"] == "room-xyz"


def test_student_token_identity():
    token = student_token("room-1", "device-42", "Charlie")
    payload = _decode_jwt_payload(token)
    assert payload["sub"] == "device-42"
    assert payload["name"] == "Charlie"


def test_teacher_token_identity():
    token = teacher_token("room-1", "teacher-5")
    payload = _decode_jwt_payload(token)
    assert payload["sub"] == "teacher-5"
    assert payload["name"] == "Teacher"


def test_browser_livekit_url_uses_public_url_setting(settings):
    settings.LIVEKIT_PUBLIC_URL = "ws://192.168.1.100:7880"

    class FakeRequest:
        META = {"HTTP_HOST": "ignored-host"}

    assert browser_livekit_url(FakeRequest()) == "ws://192.168.1.100:7880"


def test_browser_livekit_url_derives_from_host(settings):
    settings.LIVEKIT_PUBLIC_URL = ""

    class FakeRequest:
        META = {"HTTP_HOST": "192.168.1.50"}

    assert browser_livekit_url(FakeRequest()) == "ws://192.168.1.50:7880"


def test_browser_livekit_url_strips_port_from_host(settings):
    settings.LIVEKIT_PUBLIC_URL = ""

    class FakeRequest:
        META = {"HTTP_HOST": "192.168.1.50:80"}

    assert browser_livekit_url(FakeRequest()) == "ws://192.168.1.50:7880"


# ---------------------------------------------------------------------------
# TeacherBroadcastView — access control
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_broadcast_view_requires_login(client):
    teacher = _teacher()
    cls = _active_class(teacher)
    response = client.get(f"/broadcast/{cls.room_id}/teach/")
    assert response.status_code == 302


@pytest.mark.django_db
def test_broadcast_view_requires_teacher_pat(client):
    """Login alone is not enough — R15 requires teacher PAT too."""
    teacher = _teacher()
    cls = _active_class(teacher)
    client.login(username="p8_teacher", password="pass")
    # No PAT cookie set
    response = client.get(f"/broadcast/{cls.room_id}/teach/", REMOTE_ADDR="10.9.0.1")
    assert response.status_code in (302, 403)


@pytest.mark.django_db
def test_broadcast_view_rejects_student_pat(client):
    teacher = _teacher()
    cls = _active_class(teacher)
    _device, raw = _student_device("10.9.0.2")
    client.login(username="p8_teacher", password="pass")
    client.cookies[PAT] = raw
    response = client.get(f"/broadcast/{cls.room_id}/teach/", REMOTE_ADDR="10.9.0.2")
    assert response.status_code in (302, 403)


@pytest.mark.django_db
def test_broadcast_view_ok_for_teacher_with_pat(client):
    teacher = _teacher()
    cls = _active_class(teacher)
    _device, raw = _teacher_device("10.9.0.3")
    client.login(username="p8_teacher", password="pass")
    client.cookies[PAT] = raw
    response = client.get(f"/broadcast/{cls.room_id}/teach/", REMOTE_ADDR="10.9.0.3")
    assert response.status_code == 200
    assert b"livekit-client" in response.content
    assert b"LIVEKIT_TOKEN" in response.content


@pytest.mark.django_db
def test_broadcast_view_404_for_pending_class(client):
    teacher = _teacher()
    cls = LabClass.objects.create(name="Pending", teacher=teacher)  # PENDING, not started
    _device, raw = _teacher_device("10.9.0.4")
    client.login(username="p8_teacher", password="pass")
    client.cookies[PAT] = raw
    response = client.get(f"/broadcast/{cls.room_id}/teach/", REMOTE_ADDR="10.9.0.4")
    assert response.status_code == 404


@pytest.mark.django_db
def test_broadcast_view_404_for_other_teachers_class(client):
    _teacher()  # create a teacher but use a different one for the class
    other = _teacher("p8_other_teacher")
    cls = _active_class(other)
    _device, raw = _teacher_device("10.9.0.5")
    client.login(username="p8_teacher", password="pass")
    client.cookies[PAT] = raw
    response = client.get(f"/broadcast/{cls.room_id}/teach/", REMOTE_ADDR="10.9.0.5")
    assert response.status_code == 404


# ---------------------------------------------------------------------------
# ClassJoinView — "joined" state receives LiveKit context
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_joined_state_has_livekit_token(client):
    teacher = _teacher()
    cls = _active_class(teacher)
    device, raw = _student_device("10.9.1.1")
    Attendance.objects.create(
        device=device, lab_class=cls, name="Dave", roll_number="5", machine_number="M1"
    )
    client.cookies[PAT] = raw

    response = client.get(f"/class/{cls.room_id}/", REMOTE_ADDR="10.9.1.1")

    assert response.status_code == 200
    assert b"LIVEKIT_TOKEN" in response.content
    assert b"livekit-client" in response.content
    assert b"are in this class" in response.content


@pytest.mark.django_db
def test_joined_state_token_uses_display_name(client):
    teacher = _teacher()
    cls = _active_class(teacher)
    device, raw = _student_device("10.9.1.2")
    Attendance.objects.create(
        device=device, lab_class=cls, name="Eve", roll_number="6", machine_number="M2"
    )
    client.cookies[PAT] = raw

    response = client.get(f"/class/{cls.room_id}/", REMOTE_ADDR="10.9.1.2")

    assert response.status_code == 200
    content = response.content.decode()
    # The token is embedded in the page — decode and verify the name
    import re

    match = re.search(r'LIVEKIT_TOKEN = "([^"]+)"', content)
    assert match, "LIVEKIT_TOKEN not found in page"
    payload = _decode_jwt_payload(match.group(1))
    assert payload["name"] == "Eve"
    assert payload["video"]["canPublish"] is False


@pytest.mark.django_db
def test_form_state_has_no_livekit_token(client):
    """Unenrolled device in form state should not receive a LiveKit token."""
    teacher = _teacher()
    cls = _active_class(teacher)
    device, raw = _student_device("10.9.1.3")
    # No Attendance — device is APPROVED but not yet joined
    client.cookies[PAT] = raw

    response = client.get(f"/class/{cls.room_id}/", REMOTE_ADDR="10.9.1.3")

    assert b"LIVEKIT_TOKEN" not in response.content
