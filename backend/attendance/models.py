# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
from datetime import timedelta

from django.db import models
from django.utils import timezone

from config.room_events import event_channel, notify


class Attendance(models.Model):
    """
    One student's presence in one class, the row a teacher browses afterwards.

    `left_at IS NULL` means the student is currently in the class, so the live
    roster is exactly this filter.

    `name` and `roll_number` are copied from the roster at join time rather than
    read through the FK. That is deliberate: this row records who was in the room
    on that day, and must not change if the teacher later renames a student or
    drops them from the batch.
    """

    student = models.ForeignKey(
        "classes.BatchStudent",
        on_delete=models.SET_NULL,
        null=True,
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
    is_kicked = models.BooleanField(
        default=False,
        help_text="Whether this student was explicitly removed or banned by the teacher.",
    )
    total_away_seconds = models.PositiveIntegerField(
        default=0,
        help_text="Accumulated seconds spent away from the class across all leave/rejoin cycles.",
    )
    leave_count = models.PositiveIntegerField(
        default=0,
        help_text="Number of times the student left and rejoined.",
    )
    leave_history = models.JSONField(
        default=list,
        blank=True,
        help_text="Chronological list of leave periods with ISO timestamps and durations.",
    )

    class Meta:
        ordering = ["joined_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["lab_class", "student"],
                name="unique_student_attendance_per_class",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.name} in {self.lab_class.name}"

    @property
    def is_present(self) -> bool:
        return self.left_at is None and not self.is_kicked

    def mark_left(self, is_kicked: bool = False) -> None:
        """Atomic leave: only set left_at if null, flag kicked if applicable."""
        now = timezone.now()
        fields = ["left_at"]
        if is_kicked:
            fields.append("is_kicked")
            changed = Attendance.objects.filter(pk=self.pk).update(left_at=now, is_kicked=True)
        else:
            changed = Attendance.objects.filter(pk=self.pk, left_at__isnull=True).update(
                left_at=now,
            )
        self.refresh_from_db(fields=fields)
        if changed:
            notify(event_channel("class", self.lab_class_id, "teacher"))

    def mark_rejoined(self) -> None:
        """Atomic rejoin: calculate away duration, append to history, clear left_at."""
        if self.left_at is not None:
            now = timezone.now()
            away_sec = max(int((now - self.left_at).total_seconds()), 0)
            if away_sec >= 10:
                history = list(self.leave_history)
                history.append({
                    "left_at": self.left_at.isoformat(),
                    "rejoined_at": now.isoformat(),
                    "duration_seconds": away_sec,
                })
                self.leave_history = history
                self.total_away_seconds += away_sec
                self.leave_count += 1
            self.left_at = None
            self.is_kicked = False
            self.save(
                update_fields=[
                    "left_at",
                    "is_kicked",
                    "total_away_seconds",
                    "leave_count",
                    "leave_history",
                ]
            )

            notify(event_channel("class", self.lab_class_id, "teacher"))

    def leave(self) -> None:
        """Mark the session as left. Idempotent: keeps the first leave time."""
        self.mark_left()

    @property
    def duration(self) -> timedelta | None:
        """Session length, or None while the student is still present."""
        if self.left_at is None:
            return None
        return self.left_at - self.joined_at
