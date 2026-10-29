# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
import pytest
from django.conf import settings
from django.urls import reverse

from accounts.models import User
from classes.models import ClassStatus, LabClass
from devices.models import Device, DeviceRole, DeviceStatus, DeviceToken


@pytest.mark.django_db
def test_numeric_class_url_direct_access(client):
    """Direct numeric URL /<6-digit-code>/ loads the class join page."""
    teacher = User.objects.create_user("prof_numeric", password="password", is_teacher=True)
    cls = LabClass.objects.create(teacher=teacher, name="Algorithms Lab", status=ClassStatus.ACTIVE)

    # Pure numeric URL with trailing slash
    response = client.get(f"/{cls.code}/")
    assert response.status_code == 200
    assert cls.name in response.content.decode()

    # Pure numeric URL without trailing slash
    response_no_slash = client.get(f"/{cls.code}")
    assert response_no_slash.status_code in (200, 301, 302)

    cls.delete()
    teacher.delete()


@pytest.mark.django_db
def test_class_create_returns_numeric_url(client):
    """Teacher creating a class receives a purely numeric join_url."""
    teacher = User.objects.create_user("prof_creator", password="password", is_teacher=True)
    client.login(username="prof_creator", password="password")

    response = client.post(reverse("classes:create"))
    assert response.status_code == 200
    data = response.json()
    code = data["code"]
    join_url = data["join_url"]

    # The join_url must be just based on numbers (no /class/ or /classes/ in path)
    assert join_url.endswith(f"/{code}/")
    assert f"/class/{code}/" not in join_url

    LabClass.objects.filter(code=code).delete()
    teacher.delete()


@pytest.mark.django_db
def test_class_detail_and_broadcast_show_numeric_url_and_pin(client):
    """Class detail and teacher broadcast surfaces display numeric URL and PIN."""
    teacher = User.objects.create_user("prof_broadcast", password="password", is_teacher=True)
    cls = LabClass.objects.create(
        teacher=teacher, name="Data Structures", status=ClassStatus.ACTIVE
    )

    device = Device.objects.create(
        last_seen_ip="10.10.1.1",
        role=DeviceRole.TEACHER,
        status=DeviceStatus.APPROVED,
        is_known_lab=True,
    )
    raw_token = DeviceToken.issue(device, "10.10.1.1")

    client.login(username="prof_broadcast", password="password")
    client.cookies[settings.PAT_COOKIE_NAME] = raw_token

    # Check detail page
    detail_resp = client.get(reverse("classes:detail", kwargs={"code": cls.code}))
    assert detail_resp.status_code == 200
    content = detail_resp.content.decode()
    assert cls.code in content
    assert f"/{cls.code}/" in content

    # Check broadcast page
    broadcast_resp = client.get(
        reverse("broadcast:teach", kwargs={"code": cls.code}), REMOTE_ADDR="10.10.1.1"
    )
    assert broadcast_resp.status_code == 200
    b_content = broadcast_resp.content.decode()
    assert cls.code in b_content
    assert f"/{cls.code}/" in b_content

    cls.delete()
    teacher.delete()


@pytest.mark.django_db
def test_unified_portal_pin_boxes_and_elements(client):
    """The unified portal contains the 6 PIN digit boxes and required fields."""
    url = reverse("accounts:login")
    response = client.get(url)
    assert response.status_code == 200
    content = response.content.decode()

    # 6 PIN boxes
    assert 'class="pin-digit"' in content
    assert 'data-index="0"' in content
    assert 'data-index="5"' in content

    # Form labels & placeholders from design
    assert "Class PIN" in content
    assert "Full Name" in content
    assert "Roll / Student ID" in content
    assert "Workstation / PC #" in content
    assert "Join Class Broadcast" in content
