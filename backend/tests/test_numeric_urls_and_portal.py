# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
import pytest
from django.urls import reverse

from accounts.models import User
from classes.models import Batch, ClassStatus, LabClass


@pytest.mark.django_db
def test_numeric_class_url_direct_access(client):
    """Direct numeric URL /<6-digit-code>/ redirects unjoined student to login."""
    teacher = User.objects.create_user("prof_numeric", password="password", is_teacher=True)
    batch = Batch.objects.create(teacher=teacher, name="2025-29")
    cls = LabClass.objects.create(
        teacher=teacher, batch=batch, name="Algorithms Lab", status=ClassStatus.ACTIVE
    )

    # Pure numeric URL with trailing slash redirects to student login with code
    response = client.get(f"/{cls.code}/")
    assert response.status_code == 302
    assert response["Location"] == f"/accounts/login/?role=student&code={cls.code}"

    # Pure numeric URL without trailing slash
    response_no_slash = client.get(f"/{cls.code}")
    assert response_no_slash.status_code in (301, 302)

    cls.delete()
    teacher.delete()


@pytest.mark.django_db
def test_class_detail_and_broadcast_show_numeric_url_and_pin(client):
    """Class detail and teacher broadcast surfaces display numeric URL and PIN."""
    teacher = User.objects.create_user("prof_broadcast", password="password", is_teacher=True)
    batch = Batch.objects.create(teacher=teacher, name="2025-29")
    cls = LabClass.objects.create(
        teacher=teacher, batch=batch, name="Data Structures", status=ClassStatus.ACTIVE
    )

    client.login(username="prof_broadcast", password="password")

    detail_resp = client.get(reverse("classes:detail", kwargs={"code": cls.code}))
    assert detail_resp.status_code == 200
    content = detail_resp.content.decode()
    assert cls.code in content
    assert f"/{cls.code}/" in content

    broadcast_resp = client.get(reverse("broadcast:teach", kwargs={"code": cls.code}), follow=True)
    assert broadcast_resp.status_code == 200
    b_content = broadcast_resp.content.decode()
    assert cls.code in b_content
    assert f"/{cls.code}/" in b_content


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
    assert "Roll / Student ID" in content
    assert "Join Class Broadcast" in content
