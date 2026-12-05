# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""
Exam models for teacher coding assessments, questions, test cases, and student submissions.
"""

import random
from typing import Any

from django.conf import settings
from django.db import models, transaction
from django.utils import timezone

from classes.feedback import BrowserCheck, Verdict
from classes.models import Batch, BatchStudent, LabClass
from config.room_events import event_channel, notify


class ExamStatus(models.TextChoices):
    DRAFT = "DRAFT", "Draft"
    ACTIVE = "ACTIVE", "In progress"
    ENDED = "ENDED", "Ended"


class ParticipantStatus(models.TextChoices):
    IN_PROGRESS = "IN_PROGRESS", "In progress"
    SUBMITTED = "SUBMITTED", "Submitted"


def generate_exam_code() -> str:
    return f"{random.randrange(0, 1000000):06d}"


def unique_exam_code() -> str:
    """Generate a 6-digit code that does not collide with existing classes or exams."""
    with transaction.atomic():
        for _ in range(50):
            code = generate_exam_code()
            if not Exam.objects.filter(code=code).exists() and not (
                LabClass.objects.filter(code=code).exists()
            ):
                return code
    while True:
        code = generate_exam_code()
        if not Exam.objects.filter(code=code).exists() and not (
            LabClass.objects.filter(code=code).exists()
        ):
            return code


def default_allowed_languages() -> list[str]:
    return ["python", "c", "cpp", "java"]


class Exam(models.Model):
    """A coding assessment conducted for a cohort."""

    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="exams",
        limit_choices_to={"is_teacher": True},
    )
    batch = models.ForeignKey(
        Batch,
        on_delete=models.CASCADE,
        related_name="exams",
        help_text="The cohort taking this exam.",
    )
    title = models.CharField(max_length=200, blank=True)
    description = models.TextField(blank=True)
    academic_year = models.PositiveSmallIntegerField(null=True, blank=True, db_index=True)
    semester = models.PositiveSmallIntegerField(null=True, blank=True, db_index=True)
    code = models.CharField(
        max_length=6,
        unique=True,
        null=True,
        blank=True,
        editable=False,
        help_text="6-digit public PIN code.",
    )
    status = models.CharField(
        max_length=10,
        choices=ExamStatus.choices,
        default=ExamStatus.DRAFT,
        db_index=True,
    )
    allowed_languages = models.JSONField(
        default=default_allowed_languages,
        help_text="List of allowed programming languages for this exam.",
    )
    authoring_version = models.PositiveSmallIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    ended_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "exams"

    def __str__(self) -> str:
        return f"{self.title} [{self.status}]"

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self.title or not self.title.strip():
            self.title = timezone.now().strftime("%b %d, %H:%M")
        if self.status == ExamStatus.ACTIVE and not self.code:
            self.code = unique_exam_code()
        super().save(*args, **kwargs)

    def publish_and_start(self) -> None:
        """Mark exam as active and record start time."""
        if self.status != ExamStatus.ACTIVE:
            if not self.code:
                self.code = unique_exam_code()
            self.status = ExamStatus.ACTIVE
            self.started_at = timezone.now()
            self.save(update_fields=["code", "status", "started_at"])
            notify(event_channel("exam", self.pk))

    def end(self) -> None:
        """Mark exam as ended."""
        if self.status == ExamStatus.ACTIVE:
            self.status = ExamStatus.ENDED
            self.ended_at = timezone.now()
            self.save(update_fields=["status", "ended_at"])
            notify(event_channel("exam", self.pk), event_channel("exam", self.pk, "teacher"))


class ExamQuestion(models.Model):
    """One problem in an exam."""

    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name="questions")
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
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["order", "id"]

    def __str__(self) -> str:
        return f"Q{self.order}: {self.title}"


class QuestionTestCase(models.Model):
    """An input and expected output test case for a question."""

    question = models.ForeignKey(ExamQuestion, on_delete=models.CASCADE, related_name="test_cases")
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


class ExamParticipant(models.Model):
    """A student taking an exam."""

    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name="participants")
    student = models.ForeignKey(
        BatchStudent,
        on_delete=models.SET_NULL,
        null=True,
        related_name="exam_participations",
    )
    roll_number = models.CharField(max_length=50)
    name = models.CharField(max_length=200)
    joined_at = models.DateTimeField(auto_now_add=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    review_revision = models.PositiveIntegerField(default=0)
    review_published = models.BooleanField(default=False)
    status = models.CharField(
        max_length=15,
        choices=ParticipantStatus.choices,
        default=ParticipantStatus.IN_PROGRESS,
    )
    is_locked = models.BooleanField(default=False, db_index=True)
    lock_reason = models.CharField(max_length=255, blank=True)
    locked_at = models.DateTimeField(null=True, blank=True)
    left_at = models.DateTimeField(null=True, blank=True)
    total_away_seconds = models.PositiveIntegerField(
        default=0,
        help_text="Accumulated seconds spent away from the exam workspace.",
    )
    leave_count = models.PositiveIntegerField(
        default=0,
        help_text="Number of times the student left/closed the exam tab.",
    )
    leave_history = models.JSONField(
        default=list,
        blank=True,
        help_text="Chronological list of leave periods during exam.",
    )

    class Meta:
        ordering = ["roll_number"]
        constraints = [
            models.UniqueConstraint(fields=["exam", "student"], name="unique_exam_participant"),
        ]

    def __str__(self) -> str:
        return f"{self.roll_number} - {self.name} ({self.status})"

    def mark_left(self) -> None:
        """Atomic leave: only set left_at if currently null."""
        now = timezone.now()
        changed = ExamParticipant.objects.filter(pk=self.pk, left_at__isnull=True).update(
            left_at=now,
        )
        self.refresh_from_db(fields=["left_at"])
        if changed:
            notify(event_channel("exam", self.exam_id, "teacher"))

    def mark_rejoined(self) -> None:
        """Atomic rejoin: calculate away duration, append to history, clear left_at."""
        if self.left_at is not None:
            now = timezone.now()
            away_sec = max(int((now - self.left_at).total_seconds()), 0)
            if away_sec > 0:
                history = list(self.leave_history)
                history.append(
                    {
                        "left_at": self.left_at.isoformat(),
                        "rejoined_at": now.isoformat(),
                        "duration_seconds": away_sec,
                    }
                )
                self.leave_history = history
                self.total_away_seconds += away_sec
                self.leave_count += 1
            self.left_at = None
            self.save(
                update_fields=[
                    "left_at",
                    "total_away_seconds",
                    "leave_count",
                    "leave_history",
                ]
            )

            notify(event_channel("exam", self.exam_id, "teacher"))

    def mark_submitted(self) -> None:
        self.status = ParticipantStatus.SUBMITTED
        self.submitted_at = timezone.now()
        self.save(update_fields=["status", "submitted_at"])
        self.notify_state()

    def notify_state(self) -> None:
        notify(
            event_channel("exam", self.exam_id, f"student-{self.pk}"),
            event_channel("exam", self.exam_id, "teacher"),
        )

    def lock_session(self, reason: str = "") -> None:
        self.is_locked = True
        self.lock_reason = reason[:255]
        self.locked_at = timezone.now()
        self.save(update_fields=["is_locked", "lock_reason", "locked_at"])
        self.notify_state()

    def unlock_session(self) -> None:
        self.is_locked = False
        self.lock_reason = ""
        self.locked_at = None
        self.save(update_fields=["is_locked", "lock_reason", "locked_at"])
        self.notify_state()

    def record_logout(self, detail: str = "Logged out during exam") -> None:
        """Flag an in-progress participant who logged out or exited an active exam."""
        if self.status != ParticipantStatus.IN_PROGRESS or self.exam.status != ExamStatus.ACTIVE:
            return
        ExamInfraction.objects.create(
            participant=self,
            event_type=InfractionType.LOGOUT,
            detail=detail,
        )
        if self.left_at is None:
            self.mark_left()
        else:
            notify(event_channel("exam", self.exam_id, "teacher"))



class ExamSubmission(models.Model):
    """A student's solution for a specific question."""

    participant = models.ForeignKey(
        ExamParticipant,
        on_delete=models.CASCADE,
        related_name="submissions",
    )
    question = models.ForeignKey(
        ExamQuestion,
        on_delete=models.CASCADE,
        related_name="submissions",
    )
    language = models.CharField(max_length=20)
    code = models.TextField()
    browser_check = models.CharField(
        max_length=12, choices=BrowserCheck.choices, default=BrowserCheck.UNCHECKED,
    )
    verdict = models.CharField(max_length=10, choices=Verdict.choices, default=Verdict.PENDING)
    line_comments = models.JSONField(default=list, blank=True)
    submitted_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["question__order"]
        constraints = [
            models.UniqueConstraint(
                fields=["participant", "question"],
                name="unique_submission_per_question",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.participant.roll_number} - {self.question.title}"


class InfractionType(models.TextChoices):
    FULLSCREEN_EXIT = "FULLSCREEN_EXIT", "Exited full screen"
    TAB_SWITCH = "TAB_SWITCH", "Switched tab or minimized"
    FOCUS_LOST = "FOCUS_LOST", "Window lost focus"
    DEVTOOLS_ATTEMPT = "DEVTOOLS_ATTEMPT", "Attempted developer tools shortcut"
    RIGHT_CLICK_ATTEMPT = "RIGHT_CLICK_ATTEMPT", "Attempted right-click context menu"
    LOGOUT = "LOGOUT", "Logged out during exam"


class ExamInfraction(models.Model):
    """An anti-cheat rule violation recorded during an exam session."""

    participant = models.ForeignKey(
        ExamParticipant,
        on_delete=models.CASCADE,
        related_name="infractions",
    )
    event_type = models.CharField(
        max_length=50,
        choices=InfractionType.choices,
        db_index=True,
    )
    detail = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["participant", "created_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.participant.roll_number} - {self.event_type} at {self.created_at}"


class ExamDraft(models.Model):
    """Latest acknowledged source for one participant and question."""

    participant = models.ForeignKey(
        ExamParticipant, on_delete=models.CASCADE, related_name="drafts"
    )
    question = models.ForeignKey(ExamQuestion, on_delete=models.CASCADE)
    language = models.CharField(max_length=20)
    code = models.TextField()

    browser_check = models.CharField(
        max_length=12, choices=BrowserCheck.choices, default=BrowserCheck.UNCHECKED,
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["participant", "question"], name="unique_exam_draft")
        ]

