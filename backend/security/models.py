# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Store batch bans and authorization audit records."""

from django.conf import settings
from django.db import models

from config.room_events import event_channel, notify
from security.events import log_event


class BannedRoll(models.Model):
    """
    A roll number barred from a batch.

    Scoped to the batch rather than global: cohorts are independent, and a ban
    earned in one class must not silently follow the same roll into another
    teacher's batch. A student is refused at join while a matching row exists.
    """

    batch = models.ForeignKey("classes.Batch", on_delete=models.CASCADE, related_name="bans")
    roll_number = models.CharField(max_length=50)
    reason = models.CharField(max_length=200, blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="issued_bans",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["batch", "roll_number"], name="unique_ban_per_roll"),
        ]

    def __str__(self) -> str:
        return f"{self.roll_number} banned from {self.batch_id}"

    @staticmethod
    def _notify_batch(batch, roll_number):
        student = batch.students.filter(roll_number=roll_number).values_list(
            "pk", flat=True,
        ).first()
        channels = [
            event_channel("class", pk, "teacher")
            for pk in batch.classes.filter(status="ACTIVE").values_list("pk", flat=True)
        ]
        if student:
            channels.append(event_channel("batch", batch.pk, f"student-{student}"))
        if channels:
            notify(*channels)

    @classmethod
    def ban(cls, batch, roll_number, reason="", created_by=None):
        """Ban a roll from a batch; idempotent per (batch, roll)."""
        record, created = cls.objects.get_or_create(
            batch=batch,
            roll_number=roll_number,
            defaults={"reason": reason, "created_by": created_by},
        )
        if created:
            log_event("roll_banned", detail=f"{roll_number} in {batch.name}: {reason}")
            cls._notify_batch(batch, roll_number)
        return record

    @classmethod
    def is_banned(cls, batch, roll_number) -> bool:
        return cls.objects.filter(batch=batch, roll_number=roll_number).exists()

    @classmethod
    def unban(cls, batch, roll_number) -> int:
        """Lift a ban. Returns how many rows were removed."""
        removed, _ = cls.objects.filter(batch=batch, roll_number=roll_number).delete()
        if removed:
            log_event("roll_unbanned", detail=f"{roll_number} in {batch.name}")
            cls._notify_batch(batch, roll_number)
        return removed


class SecurityEvent(models.Model):
    """Audit trail for authorization-relevant events."""

    event_type = models.CharField(max_length=50, db_index=True)
    detail = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.event_type} @ {self.created_at}"
