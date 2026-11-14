# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """LabCast user. Teachers and admins only; students are NOT Django users."""

    is_teacher = models.BooleanField(default=False)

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
