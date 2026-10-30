# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
import random
import uuid

from django.conf import settings
from django.db import models, transaction
from django.utils import timezone


class ClassStatus(models.TextChoices):
    PENDING = "PENDING", "Not started"
    ACTIVE = "ACTIVE", "In progress"
    ENDED = "ENDED", "Ended"


class Batch(models.Model):
    """
    A student cohort a teacher teaches, e.g. "2025-29".

    A batch owns its roster (`BatchStudent`) and every class the teacher runs for
    that cohort. The roster is uploaded once and reused by each class, so the
    teacher does not re-enter the same students every session.
    """

    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="batches",
    )
    name = models.CharField(max_length=100, help_text='e.g. "2025-29"')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "batches"
        constraints = [
            models.UniqueConstraint(fields=["teacher", "name"], name="unique_batch_per_teacher"),
        ]

    def __str__(self) -> str:
        return self.name


class BatchStudent(models.Model):
    """One student on a batch roster. Roll number is unique within the batch."""

    batch = models.ForeignKey(Batch, on_delete=models.CASCADE, related_name="students")
    roll_number = models.CharField(max_length=50)
    name = models.CharField(max_length=200)

    class Meta:
        ordering = ["roll_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["batch", "roll_number"], name="unique_roll_per_batch"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.roll_number} — {self.name}"


def generate_class_code() -> str:
    """
    A random 6-digit code, 000000-999999, returned as a zero-padded string.

    Leading zeros are allowed, so `f"{random.randrange(0, 1000000):06d}"`.
    Uniqueness is enforced by the caller inside a transaction.
    """
    return f"{random.randrange(0, 1000000):06d}"


def unique_class_code() -> str:
    """Generate a 6-digit code that is not currently taken."""
    with transaction.atomic():
        for _ in range(50):
            code = generate_class_code()
            if not LabClass.objects.filter(code=code).exists():
                return code
    # Extremely unlikely fallback: keep generating until the DB accepts it.
    while True:
        code = generate_class_code()
        if not LabClass.objects.filter(code=code).exists():
            return code


class LabClass(models.Model):
    """
    A teaching session. Teacher starts/stops it; students join while ACTIVE.

    `code` is the short public identifier shown in URLs (/class/<code>/).
    `room_id` is the internal LiveKit room name — kept separate so the room is
    stable while the code is the human-facing id.
    """

    name = models.CharField(max_length=200)
    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="classes",
        limit_choices_to={"is_teacher": True},
    )
    batch = models.ForeignKey(
        Batch,
        on_delete=models.CASCADE,
        related_name="classes",
        help_text="The cohort this session belongs to; its roster decides who may join.",
    )
    code = models.CharField(
        max_length=6,
        unique=True,
        editable=False,
        help_text="6-digit public class code (may start with 0).",
    )
    room_id = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
        help_text="Internal LiveKit room name.",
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

    def save(self, *args, **kwargs):  # type: ignore[override]
        if not self.code:
            self.code = unique_class_code()
        super().save(*args, **kwargs)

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

    def is_overdue_pending(self) -> bool:
        """A PENDING class not started within 24h is considered stale."""
        return (
            self.status == ClassStatus.PENDING
            and (timezone.now() - self.created_at).total_seconds() > 24 * 60 * 60
        )
