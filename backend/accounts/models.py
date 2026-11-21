# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Store staff and student credentials and email-bound invitations."""

from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """LabCast user. Teachers and admins only; students are NOT Django users."""

    is_teacher = models.BooleanField(default=False)
    private_code = models.CharField(
        max_length=8,
        blank=True,
        default="",
        db_index=True,
        help_text="6-character teacher passcode for student access.",
    )

    class Meta:
        db_table = "accounts_user"

    def __str__(self) -> str:
        role = "teacher" if self.is_teacher else "admin"
        return f"{self.username} ({role})"


class TeacherInvitation(models.Model):
    """A time-limited, email-bound grant from an operator."""

    email = models.EmailField(unique=True)
    user = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL)
    digest = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    redeemed_at = models.DateTimeField(null=True, blank=True)


class StudentAccount(models.Model):
    """Credentials shared by roster entries verified by the same student."""

    email = models.EmailField(unique=True)
    password = models.CharField(max_length=128)
    session_version = models.PositiveIntegerField(default=1)
    reset_digest = models.CharField(max_length=64, blank=True, default="")
    reset_expires_at = models.DateTimeField(null=True, blank=True)
