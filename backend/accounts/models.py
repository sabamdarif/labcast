# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Store teacher accounts and email-bound operator invitations."""

import secrets
import string

from django.contrib.auth.models import AbstractUser
from django.db import models


def generate_unique_teacher_code() -> str:
    alphabet = string.ascii_letters + string.digits
    for _ in range(50):
        code = "".join(secrets.choice(alphabet) for _ in range(6))
        if not User.objects.filter(private_code=code).exists():
            return code
    return "".join(secrets.choice(alphabet) for _ in range(8))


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

    def save(self, *args, **kwargs):
        if self.is_teacher and not self.private_code:
            self.private_code = generate_unique_teacher_code()
            update_fields = kwargs.get("update_fields")
            if update_fields is not None:
                kwargs["update_fields"] = list(set(update_fields) | {"private_code"})
        super().save(*args, **kwargs)

    def regenerate_private_code(self) -> str:
        self.private_code = generate_unique_teacher_code()
        self.save(update_fields=["private_code"])
        return self.private_code



class TeacherInvitation(models.Model):
    """A time-limited, email-bound grant from an operator."""

    email = models.EmailField(unique=True)
    user = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL)
    digest = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    redeemed_at = models.DateTimeField(null=True, blank=True)
