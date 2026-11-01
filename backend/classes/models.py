# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
import random
import re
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
    start_year = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Starting calendar year of cohort, e.g. 2025.",
    )
    end_year = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Graduation calendar year of cohort, e.g. 2029.",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "batches"
        constraints = [
            models.UniqueConstraint(fields=["teacher", "name"], name="unique_batch_per_teacher"),
        ]

    def __str__(self) -> str:
        return self.name

    def resolve_start_year(self) -> int | None:
        if self.start_year:
            return self.start_year
        m = re.match(r"^(\d{4})[^\d]+(\d{2,4})$", self.name.strip())
        if m:
            try:
                return int(m.group(1))
            except ValueError:
                pass
        return None

    def resolve_end_year(self) -> int | None:
        if self.end_year:
            return self.end_year
        m = re.match(r"^(\d{4})[^\d]+(\d{2,4})$", self.name.strip())
        if m:
            try:
                end_val = int(m.group(2))
                if end_val < 100:
                    start_val = int(m.group(1))
                    century = (start_val // 100) * 100
                    return century + end_val
                return end_val
            except ValueError:
                pass
        return None

    @property
    def duration_years(self) -> int:
        s = self.resolve_start_year()
        e = self.resolve_end_year()
        if s and e and e > s:
            return e - s
        return 4

    def get_academic_structure(self, target_date=None) -> dict:
        """
        Compute academic years and semesters up to target date.
        Omits future years beyond the current calendar academic year.
        """
        if target_date is None:
            target_date = timezone.now()
        start = self.resolve_start_year() or target_date.year
        duration = self.duration_years

        if target_date.month >= 7:
            current_year_num = target_date.year - start + 1
            current_sem = max(1, (current_year_num - 1) * 2 + 1)
        else:
            current_year_num = target_date.year - start
            current_sem = max(1, current_year_num * 2)

        current_year_num = max(1, min(current_year_num, duration))
        current_sem = max(1, min(current_sem, duration * 2))

        years = []
        for y in range(1, current_year_num + 1):
            cal_start = start + y - 1
            cal_end = cal_start + 1
            sem_odd = (y - 1) * 2 + 1
            sem_even = y * 2
            years.append({
                "year_number": y,
                "label": f"Year {y}",
                "session_label": f"{cal_start}-{str(cal_end)[-2:]}",
                "is_current": (y == current_year_num),
                "semesters": [
                    {
                        "number": sem_odd,
                        "label": f"Semester {sem_odd}",
                        "short_label": f"Sem {sem_odd}",
                        "is_current": (sem_odd == current_sem),
                    },
                    {
                        "number": sem_even,
                        "label": f"Semester {sem_even}",
                        "short_label": f"Sem {sem_even}",
                        "is_current": (sem_even == current_sem),
                    },
                ],
            })

        return {
            "current_year": current_year_num,
            "current_semester": current_sem,
            "years": years,
        }

    def academic_status_display(self, target_date=None) -> str:
        structure = self.get_academic_structure(target_date)
        curr_yr = structure["current_year"]
        curr_sem = structure["current_semester"]
        return f"Year {curr_yr}, Semester {curr_sem}"

    def save(self, *args, **kwargs):  # type: ignore[override]
        if not self.start_year:
            parsed_start = self.resolve_start_year()
            if parsed_start:
                self.start_year = parsed_start
        if not self.end_year:
            parsed_end = self.resolve_end_year()
            if parsed_end:
                self.end_year = parsed_end
        super().save(*args, **kwargs)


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
        return f"{self.roll_number} - {self.name}"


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
    `room_id` is the internal LiveKit room name, kept separate so the room is
    stable while the code is the human-facing id.
    """

    name = models.CharField(max_length=200)
    subject = models.CharField(
        max_length=200,
        blank=True,
        help_text="Optional subject or course name, e.g. 'Operating Systems Lab'.",
    )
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
    academic_year = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        db_index=True,
        help_text="Academic year of cohort when class was taught (1, 2, 3, 4).",
    )
    semester = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        db_index=True,
        help_text="Continuous semester number (1 through 8).",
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
        title = self.subject if self.subject else self.name
        return f"{title} [{self.status}]"

    @property
    def display_name(self) -> str:
        return self.subject if self.subject else self.name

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
