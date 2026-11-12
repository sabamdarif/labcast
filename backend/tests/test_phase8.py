# SPDX-FileCopyrightText: 2026 DEV_Faizan <238895052+faizanfatmi@users.noreply.github.com>
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""
Phase 8 (refactored): LiveKit integration. The signaling WebSocket rides the
site's own host at /livekit (single public URL); the broadcast page is reached
by the 6-digit class code and requires a logged-in teacher.
"""

import base64
import json

import pytest

from accounts.models import User
from attendance.models import Attendance
from broadcast.token import (
    browser_livekit_url,
    student_identity,
    student_token,
    teacher_token,
)
from classes.models import Batch, BatchStudent, LabClass


def _decode_jwt_payload(token: str) -> dict:
    payload = token.split(".")[1]
    payload += "=" * (-len(payload) % 4)
    return json.loads(base64.urlsafe_b64decode(payload))


def _teacher(name: str = "p8_teacher") -> User:
    return User.objects.create_user(name, password="pass", is_teacher=True)


def _active_class(teacher: User) -> LabClass:
    cls = LabClass.objects.create(name="Phase 8 Test Class", teacher=teacher, batch=_batch(teacher))
    cls.start()
    return cls


def _batch(teacher: User) -> Batch:
    return Batch.objects.create(teacher=teacher, name="2025-29")


def test_teacher_token_is_jwt():
    token = teacher_token("room-abc", "teacher-1")
    assert isinstance(token, str)
    assert token.count(".") == 2


def test_student_token_is_jwt():
    token = student_token("room-abc", "device-1", "Alice")
    assert isinstance(token, str)
    assert token.count(".") == 2


def test_teacher_token_can_publish():
    token = teacher_token("room-xyz", "teacher-1")
    payload = _decode_jwt_payload(token)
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


def test_browser_livekit_url_derives_livekit_path_from_host(settings):
    settings.LIVEKIT_PUBLIC_URL = ""

    class FakeRequest:
        META = {"HTTP_HOST": "192.168.1.50"}

    assert browser_livekit_url(FakeRequest()) == "ws://192.168.1.50/livekit"


def test_browser_livekit_url_uses_wss_for_https(settings):
    settings.LIVEKIT_PUBLIC_URL = ""

    class FakeRequest:
        META = {"HTTP_HOST": "192.168.1.50", "wsgi.url_scheme": "https"}

    assert browser_livekit_url(FakeRequest()) == "wss://192.168.1.50/livekit"


@pytest.mark.django_db
def test_broadcast_view_requires_login(client):
    teacher = _teacher()
    cls = _active_class(teacher)
    response = client.get(f"/broadcast/{cls.code}/teach/")
    assert response.status_code == 302


@pytest.mark.django_db
def test_broadcast_view_requires_teacher_role(client):
    """A signed-in non-teacher must not reach the broadcast page."""
    User.objects.create_user("p8_student", password="pass", is_teacher=False)
    teacher = _teacher()
    cls = _active_class(teacher)
    client.login(username="p8_student", password="pass")
    response = client.get(f"/broadcast/{cls.code}/teach/")
    assert response.status_code == 403


@pytest.mark.django_db
def test_broadcast_ok_for_logged_in_teacher_with_no_cookies(client):
    """
    Regression: the reported bug. The page used to require a device PAT, and in
    the deployed topology (Django behind Caddy) the device was never recognised,
    so this answered 403 on every attempt. Session auth alone must be enough.
    """
    teacher = _teacher("p8_plain_teacher")
    cls = _active_class(teacher)
    client.login(username="p8_plain_teacher", password="pass")

    response = client.get(
        f"/broadcast/{cls.code}/teach/",
        REMOTE_ADDR="172.28.0.5",
        HTTP_X_FORWARDED_FOR="172.28.0.1",
        follow=True,
    )

    assert response.status_code == 200
    assert b"livekit-client" in response.content
    assert b"LIVEKIT_TOKEN" in response.content


@pytest.mark.django_db
def test_broadcast_view_404_for_pending_class(client):
    teacher = _teacher()
    LabClass.objects.create(name="Pending", teacher=teacher, batch=_batch(teacher))
    client.login(username="p8_teacher", password="pass")
    response = client.get("/broadcast/000000/teach/")
    assert response.status_code == 404


@pytest.mark.django_db
def test_broadcast_view_404_for_other_teachers_class(client):
    _teacher()
    other = _teacher("p8_other_teacher")
    cls = _active_class(other)
    client.login(username="p8_teacher", password="pass")
    response = client.get(f"/broadcast/{cls.code}/teach/")
    assert response.status_code == 404


@pytest.mark.django_db
def test_broadcast_view_redirects_to_class_detail(client):
    teacher = _teacher("p8_redir_teacher")
    cls = _active_class(teacher)
    client.login(username="p8_redir_teacher", password="pass")
    response = client.get(f"/broadcast/{cls.code}/teach/")
    assert response.status_code == 302
    assert response.headers["Location"] == f"/classes/{cls.code}/"


@pytest.mark.django_db
def test_active_class_detail_combines_broadcast_and_roster(client):
    teacher = _teacher("p8_unified_teacher")
    cls = _active_class(teacher)
    client.login(username="p8_unified_teacher", password="pass")
    response = client.get(f"/classes/{cls.code}/")
    assert response.status_code == 200
    content = response.content
    assert b"livekit-client" in content
    assert b"LIVEKIT_TOKEN" in content
    assert b"start-btn" in content
    assert b"stop-btn" in content
    assert b"Joined students" in content
    assert b"roster-body" in content


@pytest.mark.django_db
def test_class_start_redirects_to_class_detail(client):
    teacher = _teacher("p8_start_teacher")
    batch = _batch(teacher)
    cls = LabClass.objects.create(name="Pending", teacher=teacher, batch=batch)
    client.login(username="p8_start_teacher", password="pass")
    response = client.post(f"/classes/{cls.code}/start/")
    assert response.status_code == 302
    assert response.headers["Location"] == f"/classes/{cls.code}/"


@pytest.mark.django_db
def test_dashboard_active_class_has_single_broadcast_button(client):
    teacher = _teacher("p8_dash_teacher")
    cls = _active_class(teacher)
    client.login(username="p8_dash_teacher", password="pass")
    response = client.get("/dashboard/")
    assert response.status_code == 200
    html = response.content.decode()
    assert f"/classes/{cls.code}/" in html
    assert f"/broadcast/{cls.code}/teach/" not in html


def _joined_client(client, roll: str = "5", name: str = "Dave"):
    """Put a student into an active class the same way a browser would."""
    teacher = _teacher()
    batch = _batch(teacher)
    cls = LabClass.objects.create(name="Phase 8 Join", teacher=teacher, batch=batch)
    cls.start()
    BatchStudent.objects.create(batch=batch, roll_number=roll, name=name)
    client.post(f"/{cls.code}/", {"roll_number": roll})
    return cls, name, roll


@pytest.mark.django_db
def test_joined_state_has_livekit_token(client):
    cls, _name, _roll = _joined_client(client)

    response = client.get(f"/{cls.code}/")

    assert response.status_code == 200
    assert b"LIVEKIT_TOKEN" in response.content
    assert b"livekit-client" in response.content
    assert b"You are in this class" in response.content


@pytest.mark.django_db
def test_joined_state_token_uses_roster_name(client):
    cls, name, _roll = _joined_client(client, roll="6", name="Eve")

    response = client.get(f"/{cls.code}/")
    token = response.context["livekit_token"]
    payload = _decode_jwt_payload(token)

    assert payload["name"] == name


@pytest.mark.django_db
def test_student_identity_is_attendance_based(client):
    """The kick handle must derive from attendance, not a device."""
    cls, _name, _roll = _joined_client(client)
    attendance = Attendance.objects.get(lab_class=cls)
    response = client.get(f"/{cls.code}/")
    payload = _decode_jwt_payload(response.context["livekit_token"])
    assert payload["sub"] == student_identity(attendance)
    assert payload["sub"] == f"student-{attendance.pk}"


@pytest.mark.django_db
def test_joined_state_renders_monaco_workspace(client):
    """Joined student page renders Monaco editor and split workbench."""
    cls, _name, _roll = _joined_client(client)
    response = client.get(f"/{cls.code}/")

    assert response.status_code == 200
    assert b"student-workspace" in response.content
    assert b"workspace-split" in response.content
    assert b"code-language" in response.content
    assert b'value="cpp"' in response.content
    assert b"monaco-host" in response.content
    assert b"console-gutter" in response.content
    assert b"gutter-restore-btn" in response.content
    assert b"console-output" in response.content
    assert b"btn-stop-execution" in response.content
    assert b"compiler-download-overlay" in response.content
    assert b"editor.js" in response.content


def test_compiler_assets_vendored_and_accessible(client):
    """Offline WebAssembly compilers and runtimes are vendored and served."""
    compilers = [
        "c.wasm.js",
        "python.min.js",
        "cpp.min.js",
        "java.min.js",
        "clang/clang",
        "clang/lld",
        "clang/memfs",
        "clang/sysroot.tar",
        "clang/clang_runner.js",
        "pyodide/pyodide.js",
        "pyodide/pyodide.asm.js",
        "pyodide/pyodide.asm.wasm",
    ]
    for comp in compilers:
        resp = client.get(f"/static/vendor/compilers/{comp}")
        assert resp.status_code == 200, f"Expected /static/vendor/compilers/{comp} to be accessible"
        content = b"".join(resp.streaming_content)
        assert len(content) > 100


def test_settings_require_secret_key_and_livekit_credentials():
    """Missing or short keys raise ImproperlyConfigured."""
    import os
    import subprocess
    import sys

    base_env = dict(os.environ)
    cmd = [sys.executable, "-c", "import config.settings"]

    # Missing SECRET_KEY
    env = dict(base_env)
    env.update({"SECRET_KEY": "", "LIVEKIT_API_KEY": "k", "LIVEKIT_API_SECRET": "s" * 32})
    res = subprocess.run(cmd, env=env, capture_output=True, text=True)
    assert res.returncode != 0
    assert "SECRET_KEY environment variable is required" in res.stderr

    # Missing LIVEKIT_API_KEY
    env = dict(base_env)
    env.update({"SECRET_KEY": "s" * 32, "LIVEKIT_API_KEY": "", "LIVEKIT_API_SECRET": "s" * 32})
    res = subprocess.run(cmd, env=env, capture_output=True, text=True)
    assert res.returncode != 0
    assert "LIVEKIT_API_KEY environment variable is required" in res.stderr

    # Missing LIVEKIT_API_SECRET
    env = dict(base_env)
    env.update({"SECRET_KEY": "s" * 32, "LIVEKIT_API_KEY": "k", "LIVEKIT_API_SECRET": ""})
    res = subprocess.run(cmd, env=env, capture_output=True, text=True)
    assert res.returncode != 0
    assert "LIVEKIT_API_SECRET environment variable is required" in res.stderr

    # Short LIVEKIT_API_SECRET
    env = dict(base_env)
    env.update(
        {"SECRET_KEY": "s" * 32, "LIVEKIT_API_KEY": "k", "LIVEKIT_API_SECRET": "short_secret"}
    )
    res = subprocess.run(cmd, env=env, capture_output=True, text=True)
    assert res.returncode != 0
    assert "LIVEKIT_API_SECRET must be at least 32 bytes long" in res.stderr

