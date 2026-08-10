# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """LabCast user. Teachers and admins only — students are NOT Django users."""

    is_teacher = models.BooleanField(default=False)

    class Meta:
        db_table = "accounts_user"

    def __str__(self) -> str:
        role = "teacher" if self.is_teacher else "admin"
        return f"{self.username} ({role})"


class Student(models.Model):
    """
    School roster entry — a reference list, not an identity mechanism.

    Students are not authenticated and are not linked to devices. Who is at a
    machine is captured per-join on Attendance (Phase 9); this table only
    records who exists.
    """

    name = models.CharField(max_length=200)
    student_id = models.CharField(
        max_length=50,
        unique=True,
        help_text="School-assigned student identifier (e.g. roll number).",
    )
    notes = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.student_id})"
