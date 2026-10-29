# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
import pytest
from django.urls import reverse

from accounts.models import User


@pytest.mark.django_db
def test_unauthenticated_host_redirects_to_host_login(client):
    """Accessing /host/ while unauthenticated redirects to /host/login/?next=/host/."""
    response = client.get(reverse("host:home"))
    assert response.status_code == 302
    assert response["Location"].startswith(reverse("host:login"))
    assert "next=%2Fhost%2F" in response["Location"] or "next=/host/" in response["Location"]


@pytest.mark.django_db
def test_host_login_page_renders_dedicated_host_ui(client):
    """The /host/login/ endpoint renders a distinct host-only login page."""
    response = client.get(reverse("host:login"))
    assert response.status_code == 200
    content = response.content.decode()

    # Host specific elements
    assert "Host Sign In" in content
    assert "Host Control Station" in content
    assert 'name="username"' in content
    assert 'name="password"' in content
    assert reverse("host:login") in content
    assert reverse("accounts:login") in content

    # Must NOT have student PIN inputs or student/teacher role sliders
    assert "role-slider" not in content
    assert "pin-inputs" not in content
    assert "pin-digit" not in content
    assert 'name="roll_number"' not in content
    assert 'name="machine_number"' not in content


@pytest.mark.django_db
def test_host_account_cannot_login_from_unified_portal(client):
    """Host/admin accounts must be blocked from logging in on the default unified portal."""
    su = User.objects.create_superuser("host_admin", password="hostpassword123")
    url = reverse("accounts:login")

    response = client.post(
        url,
        {"username": "host_admin", "password": "hostpassword123"},
    )
    # Must NOT redirect to host:home or dashboard
    assert response.status_code == 200
    assert client.session.get("_auth_user_id") is None

    content = response.content.decode()
    assert "Host administrator accounts cannot sign in from the classroom portal" in content
    assert reverse("host:login") in content

    su.delete()


@pytest.mark.django_db
def test_teacher_can_login_from_unified_portal(client):
    """Teachers continue to successfully log in from the unified classroom portal."""
    teacher = User.objects.create_user(
        "teacher_alice", password="teacherpassword123", is_teacher=True
    )
    url = reverse("accounts:login")

    response = client.post(
        url,
        {"username": "teacher_alice", "password": "teacherpassword123"},
    )
    assert response.status_code == 302
    assert response["Location"] == reverse("dashboard")
    assert str(client.session.get("_auth_user_id")) == str(teacher.pk)

    teacher.delete()


@pytest.mark.django_db
def test_teacher_cannot_login_from_host_portal(client):
    """Non-host (e.g. teacher) accounts are rejected on the host login page."""
    teacher = User.objects.create_user(
        "teacher_bob", password="teacherpassword123", is_teacher=True
    )
    url = reverse("host:login")

    response = client.post(
        url,
        {"username": "teacher_bob", "password": "teacherpassword123"},
    )
    assert response.status_code == 200
    assert client.session.get("_auth_user_id") is None

    content = response.content.decode()
    assert "Only host administrator accounts may sign in here" in content

    teacher.delete()


@pytest.mark.django_db
def test_host_login_success_redirects_to_host_home(client):
    """Host credentials submitted on /host/login/ successfully authenticate and redirect."""
    su = User.objects.create_superuser("host_root", password="rootpassword123")
    url = reverse("host:login")

    response = client.post(
        url,
        {"username": "host_root", "password": "rootpassword123"},
    )
    assert response.status_code == 302
    assert response["Location"] == reverse("host:home")
    assert str(client.session.get("_auth_user_id")) == str(su.pk)

    su.delete()


@pytest.mark.django_db
def test_host_login_respects_next_redirect(client):
    """Host login correctly redirects to the requested next URL."""
    su = User.objects.create_superuser("host_next", password="nextpassword123")
    next_url = reverse("host:security-events")
    login_url = f"{reverse('host:login')}?next={next_url}"

    response = client.post(
        login_url,
        {"username": "host_next", "password": "nextpassword123", "next": next_url},
    )
    assert response.status_code == 302
    assert response["Location"] == next_url
    assert str(client.session.get("_auth_user_id")) == str(su.pk)

    su.delete()


@pytest.mark.django_db
def test_already_authenticated_host_redirected_from_login(client):
    """An already authenticated host is redirected to host:home when accessing /host/login/."""
    su = User.objects.create_superuser("host_authed", password="authedpassword123")
    client.login(username="host_authed", password="authedpassword123")

    response = client.get(reverse("host:login"))
    assert response.status_code == 302
    assert response["Location"] == reverse("host:home")

    su.delete()


@pytest.mark.django_db
def test_already_authenticated_teacher_sees_host_login_with_switch_notice(client):
    """A logged-in teacher visiting /host/login/ sees the login page with role-switch context."""
    teacher = User.objects.create_user(
        "teacher_active", password="activepassword123", is_teacher=True
    )
    client.login(username="teacher_active", password="activepassword123")

    response = client.get(reverse("host:login"))
    assert response.status_code == 200
    content = response.content.decode()
    assert "Currently signed in as" in content
    assert "teacher_active" in content

    teacher.delete()


@pytest.mark.django_db
def test_host_logout_redirects_to_host_login(client):
    """Logging out from /host/logout/ redirects directly to the host login page."""
    su = User.objects.create_superuser("host_logout_user", password="logoutpassword123")
    client.login(username="host_logout_user", password="logoutpassword123")

    response = client.post(reverse("host:logout"))
    assert response.status_code == 302
    assert response["Location"] == reverse("host:login")
    assert client.session.get("_auth_user_id") is None

    su.delete()
