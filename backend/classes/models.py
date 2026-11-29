# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Store batch rosters, class history, and Live Challenges."""

import random
import re
import uuid

from django.conf import settings
from django.db import models, transaction
from django.utils import timezone

from .feedback import BrowserCheck, Verdict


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
    setup_token = models.CharField(max_length=48, unique=True, null=True, blank=True)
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
            years.append(
                {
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
                }
            )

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
    email = models.EmailField(blank=True, default="")
    account = models.ForeignKey(
        "accounts.StudentAccount", null=True, blank=True, on_delete=models.PROTECT,
        related_name="enrollments",
    )
    is_enrolled = models.BooleanField(default=True)

    class Meta:
        ordering = ["roll_number"]
        constraints = [
            models.UniqueConstraint(fields=["batch", "roll_number"], name="unique_roll_per_batch"),
            models.UniqueConstraint(
                fields=["batch", "email"],
                condition=~models.Q(email=""),
                name="unique_email_per_batch",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.roll_number} - {self.name}"


class StudentSetupCode(models.Model):
    """A short-lived email proof tied to one roster entry and browser."""

    student = models.OneToOneField(BatchStudent, on_delete=models.CASCADE)
    digest = models.CharField(max_length=64)
    expires_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)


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
    roster_recorded = models.BooleanField(default=False)
    enrolled_students = models.ManyToManyField(BatchStudent, related_name="class_enrollments")
    started_at = models.DateTimeField(null=True, blank=True)
    ended_at = models.DateTimeField(null=True, blank=True)

    challenge_revision = models.PositiveBigIntegerField(default=0)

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
        with transaction.atomic():
            Batch.objects.select_for_update().get(pk=self.batch_id)
            if LabClass.objects.filter(pk=self.pk, status=ClassStatus.PENDING).update(
                status=ClassStatus.ACTIVE, started_at=timezone.now(), roster_recorded=True,
            ):
                self.enrolled_students.add(
                    *self.batch.students.filter(is_enrolled=True).values_list("pk", flat=True)
                )
            self.refresh_from_db(fields=["status", "started_at", "roster_recorded"])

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


class ClassQuestion(models.Model):
    """A coding practice question for a live class and its history."""

    lab_class = models.ForeignKey(
        LabClass,
        on_delete=models.CASCADE,
        related_name="questions",
    )
    client_key = models.UUIDField(null=True, blank=True, unique=True, editable=False)
    revision = models.PositiveIntegerField(default=1)
    definition = models.JSONField(null=True, blank=True)
    order = models.PositiveIntegerField(default=1)
    title = models.CharField(max_length=255)
    description_markdown = models.TextField(help_text="Problem statement in Markdown format.")
    function_name = models.CharField(
        max_length=100,
        default="solve",
        blank=True,
        help_text="Name of the entry method or function.",
    )
    return_type = models.CharField(
        max_length=50,
        default="void",
        blank=True,
        help_text="Return type such as int, str, bool, list[int], or void.",
    )
    takes_input = models.BooleanField(
        default=True,
        help_text="Whether this question accepts input parameters.",
    )
    parameters = models.JSONField(
        default=list,
        blank=True,
        help_text="List of parameters with name and type.",
    )
    starter_code = models.JSONField(
        default=dict,
        blank=True,
        help_text="Map of language to default starter boilerplate.",
    )
    is_published = models.BooleanField(
        default=False,
        db_index=True,
        help_text="Whether this question is actively presented to students.",
    )
    published_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["order", "id"]

    def __str__(self) -> str:
        status_str = "Published" if self.is_published else "Draft"
        return f"{self.lab_class.code} - Q{self.order}: {self.title} [{status_str}]"


class ClassTestCase(models.Model):
    """A test case for a live class question."""

    question = models.ForeignKey(
        ClassQuestion,
        on_delete=models.CASCADE,
        related_name="test_cases",
    )
    order = models.PositiveIntegerField(default=1)
    input_params = models.JSONField(
        default=dict,
        blank=True,
        help_text="Map of parameter name to value string.",
    )
    input_data = models.TextField(blank=True, help_text="Standard input passed to student code.")
    expected_output = models.TextField(help_text="Expected standard output.")
    is_hidden = models.BooleanField(
        default=False,
        help_text="If true, inputs and expected outputs are hidden from student during tests.",
    )

    class Meta:
        ordering = ["order", "id"]

    def __str__(self) -> str:
        visibility = "Hidden" if self.is_hidden else "Visible"
        return f"Case #{self.order} ({visibility})"


class ClassQuestionSubmission(models.Model):
    """A student's solution and evaluation results for a live class question."""

    class Origin(models.TextChoices):
        LIVE = "live", "Live"
        AFTER_CLASS = "after_class", "After class"

    attendance = models.ForeignKey(
        "attendance.Attendance",
        on_delete=models.SET_NULL,
        null=True,
        related_name="question_submissions",
    )
    student = models.ForeignKey(
        BatchStudent, null=True, on_delete=models.PROTECT, related_name="challenge_attempts",
    )
    question = models.ForeignKey(
        ClassQuestion,
        on_delete=models.CASCADE,
        related_name="submissions",
    )
    origin = models.CharField(max_length=12, choices=Origin.choices, default=Origin.LIVE)
    language = models.CharField(max_length=20)
    code = models.TextField()
    browser_check = models.CharField(
        max_length=12, choices=BrowserCheck.choices, default=BrowserCheck.UNCHECKED,
    )
    verdict = models.CharField(max_length=10, choices=Verdict.choices, default=Verdict.PENDING)
    line_comments = models.JSONField(default=list, blank=True)
    legacy_feedback = models.BooleanField(default=False)
    test_results = models.JSONField(default=list, blank=True)
    submitted_at = models.DateTimeField(default=timezone.now)
    request_id = models.UUIDField(null=True)

    class Meta:
        ordering = ["-submitted_at", "-pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["student", "question", "request_id"],
                name="unique_challenge_attempt_request",
            ),
        ]
        indexes = [models.Index(fields=["origin", "-submitted_at"])]

    def __str__(self) -> str:
        return f"{self.question.title} ({self.get_verdict_display()})"  # type: ignore[attr-defined]


class ClassSubmissionReview(models.Model):
    """Publication state per student, class, and origin.

    A negative key identifies legacy attendance without a roster link.
    """

    lab_class = models.ForeignKey(LabClass, on_delete=models.CASCADE)
    student_key = models.BigIntegerField()
    origin = models.CharField(max_length=12, choices=ClassQuestionSubmission.Origin.choices)
    revision = models.PositiveIntegerField(default=0)
    published = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["lab_class", "student_key", "origin"], name="unique_class_review",
            ),
        ]


class GuestAdmission(models.Model):
    """One private credential and active browser grant per student and room."""

    student = models.ForeignKey(BatchStudent, on_delete=models.CASCADE)
    lab_class = models.ForeignKey(LabClass, null=True, on_delete=models.CASCADE)
    exam = models.ForeignKey("exams.Exam", null=True, on_delete=models.CASCADE)
    digest = models.CharField(max_length=64, unique=True)
    owner = models.CharField(max_length=64, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(lab_class__isnull=False, exam__isnull=True)
                    | models.Q(lab_class__isnull=True, exam__isnull=False)
                ),
                name="guest_admission_one_room",
            ),
            models.UniqueConstraint(
                fields=["lab_class", "student"], name="guest_admission_one_class_student"
            ),
            models.UniqueConstraint(
                fields=["exam", "student"], name="guest_admission_one_exam_student"
            ),
        ]
