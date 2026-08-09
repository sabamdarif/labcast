# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone


class ClassStatus(models.TextChoices):
    PENDING = "PENDING", "Not started"
    ACTIVE = "ACTIVE", "In progress"
    ENDED = "ENDED", "Ended"


class LabClass(models.Model):
    """
    A teaching session. Teacher starts/stops it; students join while ACTIVE.
    room_id becomes the LiveKit room name (Phase 8).
    """

    name = models.CharField(max_length=200)
    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="classes",
        limit_choices_to={"is_teacher": True},
    )
    room_id = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
        help_text="Stable identifier used as the LiveKit room name.",
    )
    status = models.CharField(
        max_length=10,
        choices=ClassStatus.choices,
        default=ClassStatus.PENDING,
        db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    ended_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "classes"

    def __str__(self) -> str:
        return f"{self.name} [{self.status}]"

    def start(self) -> None:
        """Mark class as active. Idempotent if already ACTIVE."""
        if self.status == ClassStatus.PENDING:
            self.status = ClassStatus.ACTIVE
            self.started_at = timezone.now()
            self.save(update_fields=["status", "started_at"])

    def end(self) -> None:
        """Mark class as ended. Idempotent if already ENDED."""
        if self.status == ClassStatus.ACTIVE:
            self.status = ClassStatus.ENDED
            self.ended_at = timezone.now()
            self.save(update_fields=["status", "ended_at"])
