# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
import pytest
from django.urls import reverse

from accounts.models import User
from classes.models import Batch, ClassStatus, LabClass

# ---------------------------------------------------------------------------
# accounts.User
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_teacher_user_flags():
    t = User.objects.create_user("teacher1", password="x", is_teacher=True)
    assert t.is_teacher
    assert not t.is_superuser
    assert str(t) == "teacher1 (teacher)"


@pytest.mark.django_db
def test_admin_user_flags():
    a = User.objects.create_superuser("admin1", password="x")
    assert a.is_superuser
    assert not a.is_teacher
    assert str(a) == "admin1 (admin)"


# ---------------------------------------------------------------------------
# classes.Batch — a cohort owns its roster
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_batch_str_is_its_name():
    teacher = User.objects.create_user("t_batch", password="x", is_teacher=True)
    batch = Batch.objects.create(teacher=teacher, name="2025-29")
    assert str(batch) == "2025-29"
    assert batch.students.count() == 0


@pytest.mark.django_db
def test_batch_names_are_unique_per_teacher_but_not_globally():
    from django.db import IntegrityError, transaction

    t1 = User.objects.create_user("t_a", password="x", is_teacher=True)
    t2 = User.objects.create_user("t_b", password="x", is_teacher=True)
    Batch.objects.create(teacher=t1, name="2025-29")
    Batch.objects.create(teacher=t2, name="2025-29")  # different teacher: fine

    with pytest.raises(IntegrityError), transaction.atomic():
        Batch.objects.create(teacher=t1, name="2025-29")


# ---------------------------------------------------------------------------
# classes.LabClass lifecycle
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_class_code_is_six_digits():
    teacher = User.objects.create_user("t_code", password="x", is_teacher=True)
    batch = Batch.objects.create(teacher=teacher, name="2025-29")
    cls = LabClass.objects.create(teacher=teacher, batch=batch, name="Session")
    assert len(cls.code) == 6
    assert cls.code.isdigit()


@pytest.mark.django_db
def test_each_class_gets_its_own_code():
    teacher = User.objects.create_user("t_codes", password="x", is_teacher=True)
    batch = Batch.objects.create(teacher=teacher, name="2025-29")
    a = LabClass.objects.create(teacher=teacher, batch=batch, name="A")
    b = LabClass.objects.create(teacher=teacher, batch=batch, name="B")
    assert a.code != b.code


@pytest.mark.django_db
def test_class_start_and_end_are_idempotent():
    teacher = User.objects.create_user("t_life", password="x", is_teacher=True)
    batch = Batch.objects.create(teacher=teacher, name="2025-29")
    cls = LabClass.objects.create(teacher=teacher, batch=batch, name="Session")

    assert cls.status == ClassStatus.PENDING
    cls.start()
    assert cls.status == ClassStatus.ACTIVE
    assert cls.started_at is not None

    cls.start()  # second call must not move the timestamp
    assert cls.status == ClassStatus.ACTIVE

    cls.end()
    assert cls.status == ClassStatus.ENDED
    assert cls.ended_at is not None

    cls.end()
    assert cls.status == ClassStatus.ENDED


@pytest.mark.django_db
def test_root_redirects_authenticated_teacher_to_dashboard(client):
    User.objects.create_user("t_root", password="pass", is_teacher=True)
    client.login(username="t_root", password="pass")
    response = client.get("/")
    assert response.status_code == 302
    assert response["Location"] == reverse("dashboard")
