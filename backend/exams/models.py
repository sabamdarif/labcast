# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""
Exam models for teacher coding assessments, questions, test cases, and student submissions.
"""

import random
from typing import Any

from django.conf import settings
from django.db import models, transaction
from django.utils import timezone

from classes.models import Batch, BatchStudent, LabClass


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

    def end(self) -> None:
        """Mark exam as ended."""
        if self.status == ExamStatus.ACTIVE:
            self.status = ExamStatus.ENDED
            self.ended_at = timezone.now()
            self.save(update_fields=["status", "ended_at"])


class ExamQuestion(models.Model):
    """One problem in an exam."""

    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name="questions")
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
        on_delete=models.CASCADE,
        related_name="exam_participations",
    )
    roll_number = models.CharField(max_length=50)
    name = models.CharField(max_length=200)
    joined_at = models.DateTimeField(auto_now_add=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(
        max_length=15,
        choices=ParticipantStatus.choices,
        default=ParticipantStatus.IN_PROGRESS,
    )

    class Meta:
        ordering = ["roll_number"]
        constraints = [
            models.UniqueConstraint(fields=["exam", "student"], name="unique_exam_participant"),
        ]

    def __str__(self) -> str:
        return f"{self.roll_number} - {self.name} ({self.status})"

    def mark_submitted(self) -> None:
        self.status = ParticipantStatus.SUBMITTED
        self.submitted_at = timezone.now()
        self.save(update_fields=["status", "submitted_at"])


class ExamSubmission(models.Model):
    """A student's solution and test results for a specific question."""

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
    passed = models.BooleanField(default=False)
    test_results = models.JSONField(default=list, blank=True)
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
        status_text = "Passed" if self.passed else "Failed"
        return f"{self.participant.roll_number} - {self.question.title} [{status_text}]"
