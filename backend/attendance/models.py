# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
from datetime import timedelta

from django.db import models
from django.utils import timezone


class Attendance(models.Model):
    """
    One student's presence in one class — the row a teacher browses afterwards.

    `left_at IS NULL` means the student is currently in the class, so the live
    roster is exactly this filter.

    `name` and `roll_number` are copied from the roster at join time rather than
    read through the FK. That is deliberate: this row records who was in the room
    on that day, and must not change if the teacher later renames a student or
    drops them from the batch.
    """

    student = models.ForeignKey(
        "classes.BatchStudent",
        on_delete=models.CASCADE,
        related_name="attendance",
    )
    lab_class = models.ForeignKey(
        "classes.LabClass",
        on_delete=models.CASCADE,
        related_name="attendance",
    )
    name = models.CharField(max_length=200)
    roll_number = models.CharField(max_length=50)
    machine_number = models.CharField(max_length=50, blank=True, default="")
    os = models.CharField(max_length=32, blank=True, default="")
    joined_at = models.DateTimeField(auto_now_add=True)
    left_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["joined_at"]

    def __str__(self) -> str:
        return f"{self.name} in {self.lab_class.name}"

    @property
    def is_present(self) -> bool:
        return self.left_at is None

    def leave(self) -> None:
        """Mark the session as left. Idempotent — keeps the first leave time."""
        if self.left_at is None:
            self.left_at = timezone.now()
            self.save(update_fields=["left_at"])

    @property
    def duration(self) -> timedelta | None:
        """Session length, or None while the student is still present."""
        if self.left_at is None:
            return None
        return self.left_at - self.joined_at
