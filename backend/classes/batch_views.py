# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""
Batch management: cohorts, their CSV rosters, and roll-number bans.

A batch is a teacher's student group (e.g. "2025-29"). Its roster is uploaded
once and every class in the batch draws from it, so the teacher does not
re-enter the same students each session.
"""

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.db.models import Count, Q, QuerySet
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.generic import View

from accounts.views import TeacherRequiredMixin
from classes.forms import BatchForm, RosterUploadForm
from classes.models import Batch, BatchStudent, ClassStatus, LabClass
from classes.roster import parse_roster
from exams.forms import ExamCreateForm
from security.models import BannedRoll


def _teacher_batch(request, pk: int) -> Batch:
    return get_object_or_404(Batch, pk=pk, teacher=request.user)


def _batch_list(user) -> QuerySet[Batch]:
    """A teacher's batches with the counts the list template renders."""
    return (
        Batch.objects.filter(teacher=user)
        .annotate(
            student_count=Count("students", filter=Q(students__is_enrolled=True), distinct=True),
            class_count=Count("classes", distinct=True),
        )
        .order_by("-created_at")
    )


def _ingest(batch: Batch, upload) -> tuple[int, list[str], str]:
    """
    Read an UploadedFile into the batch roster.

    Returns (saved_count, warnings, error). Upserts on (batch, roll_number) so
    re-uploading a corrected file updates names without duplicating rows.
    """
    parsed = parse_roster(upload.read())
    if not parsed.ok:
        return 0, parsed.warnings, parsed.error

    with transaction.atomic():
        Batch.objects.select_for_update().get(pk=batch.pk)
        existing = {student.roll_number: student for student in batch.students.all()}
        email_owners = {student.email: student.roll_number for student in existing.values()
                        if student.email}
        students = []
        for row in parsed.rows:
            roll = row["roll_number"]
            previous = existing.get(roll)
            email = row.get("email", previous.email if previous else "")
            if previous and previous.account_id and email != previous.email:
                return 0, parsed.warnings, f"{roll} already has an account with another email."
            if email and email_owners.setdefault(email, roll) != roll:
                return 0, parsed.warnings, f"Email {email} is already assigned to another roll."
            students.append(BatchStudent(
                batch=batch, roll_number=roll, name=row["name"], email=email, is_enrolled=True,
            ))
        BatchStudent.objects.bulk_create(
            students, batch_size=500, update_conflicts=True,
            update_fields=["name", "email", "is_enrolled"],
            unique_fields=["batch", "roll_number"],
        )
    return len(parsed.rows), parsed.warnings, ""


class BatchListView(TeacherRequiredMixin, View):
    """Redirect to dashboard or handle batch creation."""

    def get(self, request):  # type: ignore[override]
        return redirect("dashboard")

    def post(self, request):  # type: ignore[override]
        form = BatchForm(request.POST, request.FILES, teacher=request.user)
        if not form.is_valid():
            user = request.user
            batches = (
                Batch.objects.filter(teacher=user)
                .annotate(student_count=Count(
                    "students", filter=Q(students__is_enrolled=True), distinct=True,
                ))
                .order_by("-created_at")
            )
            student_count = BatchStudent.objects.filter(batch__teacher=user).count()
            active_class = (
                LabClass.objects.filter(teacher=user, status=ClassStatus.ACTIVE)
                .select_related("batch")
                .first()
            )
            classes = (
                LabClass.objects.filter(teacher=user)
                .select_related("batch")
                .annotate(joined_count=Count("attendance"))
                .order_by("-created_at")[:50]
            )
            return render(
                request,
                "dashboard/home.html",
                {
                    "batches": batches,
                    "student_count": student_count,
                    "active_class": active_class,
                    "classes": classes,
                    "batch_form": form,
                    "show_batch_modal": True,
                },
            )

        name = form.cleaned_data["name"].strip()
        start = form.cleaned_data.get("start_year")
        end = form.cleaned_data.get("end_year")
        batch = Batch.objects.create(
            teacher=request.user,
            name=name,
            start_year=int(start) if start else None,
            end_year=int(end) if end else None,
        )

        upload = form.cleaned_data.get("roster")
        if upload:
            saved, warnings, error = _ingest(batch, upload)
            if error:
                messages.error(request, f"Student list not imported: {error}")
            else:
                messages.success(request, f"Imported {saved} students into “{name}”.")
            for warning in warnings:
                messages.warning(request, warning)

        return redirect("batch-detail", pk=batch.pk)


class BatchDetailView(TeacherRequiredMixin, View):
    """One batch: roster, its classes, and their attendance."""

    template_name = "classes/batch_detail.html"

    def get(self, request, pk):  # type: ignore[override]
        batch = _teacher_batch(request, pk)
        active_class = LabClass.objects.filter(
            teacher=request.user, status=ClassStatus.ACTIVE
        ).first()
        pending_class = LabClass.objects.filter(
            teacher=request.user, status=ClassStatus.PENDING
        ).first()

        academic_structure = batch.get_academic_structure()
        selected_sem = request.GET.get("sem")
        selected_year = request.GET.get("year")

        classes_qs = batch.classes.annotate(
            present_count=Count("attendance", distinct=True)
        ).order_by("-created_at")

        exams_qs = batch.exams.annotate(
            participants_count=Count("participants", distinct=True),
            questions_count=Count("questions", distinct=True),
        ).order_by("-created_at")

        return render(
            request,
            self.template_name,
            {
                "batch": batch,
                "academic_structure": academic_structure,
                "current_year": academic_structure["current_year"],
                "current_semester": academic_structure["current_semester"],
                "selected_sem": int(selected_sem)
                if (selected_sem and selected_sem.isdigit())
                else None,
                "selected_year": int(selected_year)
                if (selected_year and selected_year.isdigit())
                else None,
                "students": batch.students.filter(is_enrolled=True),
                "classes": classes_qs,
                "exams": exams_qs,
                "bans": batch.bans.all(),
                "banned_rolls": set(batch.bans.values_list("roll_number", flat=True)),
                "upload_form": RosterUploadForm(),
                "exam_form": ExamCreateForm(),
                "active_class": active_class,
                "pending_class": pending_class,
            },
        )

    def post(self, request, pk):  # type: ignore[override]
        """Create a new class inside this batch and start it immediately."""
        batch = _teacher_batch(request, pk)
        active = LabClass.objects.filter(teacher=request.user, status=ClassStatus.ACTIVE).first()
        if active:
            messages.error(
                request,
                f"Cannot create class: “{active.name}” is already running. Stop it first.",
            )
            return redirect("batch-detail", pk=batch.pk)

        pending = LabClass.objects.filter(teacher=request.user, status=ClassStatus.PENDING).first()
        if pending:
            if pending.batch_id == batch.pk:
                pending.start()
                return redirect("classes:detail", code=pending.code)
            messages.error(
                request,
                f"Cannot create class: “{pending.name}” is not started yet. "
                "Start or delete it first.",
            )
            return redirect("batch-detail", pk=batch.pk)

        structure = batch.get_academic_structure()
        now = timezone.now()

        subject = (request.POST.get("subject") or "").strip()
        sem_raw = request.POST.get("semester")
        if sem_raw and sem_raw.isdigit():
            sem = int(sem_raw)
            yr = (sem + 1) // 2
        else:
            sem = structure["current_semester"]
            yr = structure["current_year"]

        cls_name = subject if subject else now.strftime("%b %d, %H:%M")

        cls = LabClass.objects.create(
            teacher=request.user,
            batch=batch,
            name=cls_name,
            subject=subject,
            academic_year=yr,
            semester=sem,
            status=ClassStatus.ACTIVE,
            started_at=now,
        )
        return redirect("classes:detail", code=cls.code)


class BatchRosterUploadView(TeacherRequiredMixin, View):
    """Replace or extend a batch roster from a CSV."""

    def post(self, request, pk):  # type: ignore[override]
        batch = _teacher_batch(request, pk)
        form = RosterUploadForm(request.POST, request.FILES)
        if not form.is_valid():
            messages.error(request, "Choose a CSV file to upload.")
            return redirect("batch-detail", pk=batch.pk)

        saved, warnings, error = _ingest(batch, form.cleaned_data["roster"])
        if error:
            messages.error(request, f"Student list not imported: {error}")
        else:
            messages.success(request, f"Imported {saved} students.")
        for warning in warnings:
            messages.warning(request, warning)
        return redirect("batch-detail", pk=batch.pk)


class BatchStudentDeleteView(TeacherRequiredMixin, View):
    """Remove a single roll from the batch roster."""

    def post(self, request, pk, student_id):  # type: ignore[override]
        batch = _teacher_batch(request, pk)
        BatchStudent.objects.filter(batch=batch, pk=student_id).update(is_enrolled=False)
        messages.success(request, "Student removed from the batch.")
        return redirect("batch-detail", pk=batch.pk)


class BatchStudentEditView(TeacherRequiredMixin, View):
    """Update a student's roll number, name, or email."""

    def post(self, request, pk, student_id):  # type: ignore[override]
        batch = _teacher_batch(request, pk)
        student = get_object_or_404(BatchStudent, batch=batch, pk=student_id)
        roll = request.POST.get("roll_number", "").strip()
        name = request.POST.get("name", "").strip()
        email = request.POST.get("email", "").strip().lower()

        if not roll or not name:
            messages.error(request, "Roll number and name are required.")
            return redirect("batch-detail", pk=batch.pk)

        if len(roll) > 50 or len(name) > 200:
            messages.error(request, "Roll number or name is too long.")
            return redirect("batch-detail", pk=batch.pk)

        if (
            roll != student.roll_number
            and BatchStudent.objects.filter(batch=batch, roll_number=roll)
            .exclude(pk=student.pk)
            .exists()
        ):
            messages.error(request, f"Roll number {roll} already exists in this batch.")
            return redirect("batch-detail", pk=batch.pk)

        if email:
            if len(email) > 254:
                messages.error(request, "Email must be 254 characters or fewer.")
                return redirect("batch-detail", pk=batch.pk)
            try:
                validate_email(email)
            except ValidationError:
                messages.error(request, "Enter a valid email address.")
                return redirect("batch-detail", pk=batch.pk)

        if student.account_id and email != (student.email or "").lower():
            messages.error(request, f"{roll} already has an account with another email.")
            return redirect("batch-detail", pk=batch.pk)

        if (
            email
            and email != (student.email or "").lower()
            and BatchStudent.objects.filter(batch=batch, email=email)
            .exclude(pk=student.pk)
            .exists()
        ):
            messages.error(
                request, f"Email {email} is already assigned to another student in this batch."
            )
            return redirect("batch-detail", pk=batch.pk)

        student.roll_number = roll
        student.name = name
        student.email = email
        student.save(update_fields=["roll_number", "name", "email"])
        messages.success(request, f"Updated student {roll}.")
        return redirect("batch-detail", pk=batch.pk)


def _is_json_request(request) -> bool:
    return request.headers.get(
        "x-requested-with"
    ) == "XMLHttpRequest" or "application/json" in request.headers.get("accept", "")


class BanRollView(TeacherRequiredMixin, View):
    """Ban a roll number from this batch."""

    def post(self, request, pk):  # type: ignore[override]
        batch = _teacher_batch(request, pk)
        roll = request.POST.get("roll_number", "").strip()
        reason = request.POST.get("reason", "").strip()
        if not roll:
            if _is_json_request(request):
                return JsonResponse(
                    {"status": "error", "message": "Enter a roll number to ban."},
                    status=400,
                )
            messages.error(request, "Enter a roll number to ban.")
            return redirect(f"{reverse('batch-detail', kwargs={'pk': batch.pk})}#bans")
        BannedRoll.ban(batch, roll, reason=reason, created_by=request.user)
        if _is_json_request(request):
            bans_count = BannedRoll.objects.filter(batch=batch).count()
            return JsonResponse(
                {
                    "status": "ok",
                    "action": "ban",
                    "roll_number": roll,
                    "bans_count": bans_count,
                }
            )
        messages.success(request, f"{roll} is banned from “{batch.name}”.")
        return redirect(f"{reverse('batch-detail', kwargs={'pk': batch.pk})}#bans")


class UnbanRollView(TeacherRequiredMixin, View):
    """Lift a ban."""

    def post(self, request, pk, roll_number):  # type: ignore[override]
        batch = _teacher_batch(request, pk)
        BannedRoll.unban(batch, roll_number)
        if _is_json_request(request):
            bans_count = BannedRoll.objects.filter(batch=batch).count()
            return JsonResponse(
                {
                    "status": "ok",
                    "action": "unban",
                    "roll_number": roll_number,
                    "bans_count": bans_count,
                }
            )
        messages.success(request, f"{roll_number} may join again.")
        return redirect(f"{reverse('batch-detail', kwargs={'pk': batch.pk})}#bans")
