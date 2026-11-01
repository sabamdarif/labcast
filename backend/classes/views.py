# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
# SPDX-FileCopyrightText: 2026 DEV_Faizan <238895052+faizanfatmi@users.noreply.github.com>
"""
Class lifecycle and the student join flow.

Students are identified by a Django session, not a device. They prove who they
are by entering the class code plus a roll number that must exist on the
class's batch roster; the name is read from that roster and never typed.
"""

from typing import Any

from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.generic import DetailView, View

from accounts.views import TeacherRequiredMixin
from attendance.models import Attendance
from broadcast.token import (
    browser_livekit_url,
    remote_participant,
    student_identity,
    student_token,
    teacher_token,
)
from broadcast.turn import get_cloudflare_turn_credentials
from classes.forms import JoinForm
from classes.models import ClassStatus, LabClass
from exams.models import Exam, ExamParticipant, ExamStatus
from security.models import BannedRoll

# Session key holding the student's current class + roster row.
SESSION_KEY = "labcast_student"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _teacher_class(request, code: str) -> LabClass:
    return get_object_or_404(LabClass, code=code, teacher=request.user)


def _attendance_row(attendance: Attendance) -> dict[str, Any]:
    return {
        "id": attendance.pk,
        "name": attendance.name,
        "roll_number": attendance.roll_number,
        "machine_number": attendance.machine_number,
        "os": attendance.os,
        "joined_at": attendance.joined_at.isoformat(),
    }


def _current_student(request, cls: LabClass):
    """The open Attendance row for this browser, if it belongs to this class."""
    session = request.session.get(SESSION_KEY) or {}
    if session.get("class") != cls.code:
        return None
    attendance_id = session.get("attendance_id")
    if not attendance_id:
        return None
    return cls.attendance.filter(
        pk=attendance_id, left_at__isnull=True
    ).first()


def _join_state(cls: LabClass, attendance) -> str:
    """
    What the join page should render.

    pending: the teacher has not started the class yet
    ended:   the class is over
    joined:  this browser is in the class
    joinable: the student may enter their roll number
    """
    if cls.status == ClassStatus.PENDING:
        return "pending"
    if cls.status == ClassStatus.ENDED:
        return "ended"
    if attendance is not None:
        return "joined"
    return "joinable"


# ---------------------------------------------------------------------------
# Teacher: class lifecycle
# ---------------------------------------------------------------------------


class ClassDetailView(TeacherRequiredMixin, DetailView):
    """One class: live roster, attendance for a finished class, and actions."""

    template_name = "classes/detail.html"
    context_object_name = "lab_class"

    def get_object(self, queryset=None):  # type: ignore[override]
        return _teacher_class(self.request, self.kwargs["code"])

    def get_context_data(self, **kwargs):  # type: ignore[override]
        ctx = super().get_context_data(**kwargs)
        cls = self.object
        present = cls.attendance.filter(left_at__isnull=True)
        ctx["roster"] = present
        ctx["joined_count"] = present.count()
        ctx["total_students"] = cls.batch.students.count()
        ctx["join_url"] = self.request.build_absolute_uri(
            reverse("classes:join", kwargs={"code": cls.code})
        )
        if cls.status == ClassStatus.ACTIVE:
            ctx["livekit_token"] = teacher_token(
                str(cls.room_id), f"teacher-{self.request.user.pk}"
            )
            ctx["livekit_url"] = browser_livekit_url(self.request)
            ctx["turn_ice_servers"] = get_cloudflare_turn_credentials()
        # After the class ends, show the full picture: everyone on the roster and
        # whether they turned up, so the teacher can take attendance away.
        if cls.status == ClassStatus.ENDED:
            attended = {a.roll_number for a in cls.attendance.all()}
            ctx["attendance_rows"] = [
                {
                    "roll_number": student.roll_number,
                    "name": student.name,
                    "present": student.roll_number in attended,
                }
                for student in cls.batch.students.all()
            ]
            ctx["attendance_count"] = len(attended)
            ctx["absent_count"] = max(ctx["total_students"] - len(attended), 0)
        return ctx


class ClassStartView(TeacherRequiredMixin, View):
    """POST: start a PENDING class. Only one ACTIVE class per teacher at a time."""

    def post(self, request, code):  # type: ignore[override]
        cls = _teacher_class(request, code)
        if cls.status == ClassStatus.ACTIVE:
            return redirect("classes:detail", code=code)
        active = LabClass.objects.filter(
            teacher=request.user, status=ClassStatus.ACTIVE
        ).exclude(pk=cls.pk).first()
        if active is not None:
            messages.error(
                request,
                f"Cannot start class: “{active.name}” is already running. Stop it first.",
            )
            return redirect("classes:detail", code=code)
        cls.start()
        return redirect("classes:detail", code=code)


class ClassStopView(TeacherRequiredMixin, View):
    """POST: end an ACTIVE class; disconnect all students and mark them left."""

    def post(self, request, code):  # type: ignore[override]
        cls = _teacher_class(request, code)
        if cls.status != ClassStatus.ACTIVE:
            return redirect("classes:detail", code=code)
        room = str(cls.room_id)
        for attendance in cls.attendance.filter(left_at__isnull=True):
            remote_participant(room, student_identity(attendance))
            attendance.leave()
        cls.end()
        return redirect("classes:detail", code=code)


class ClassDeleteView(TeacherRequiredMixin, View):
    """POST: delete a PENDING or ENDED class (never an ACTIVE one)."""

    def post(self, request, code):  # type: ignore[override]
        cls = _teacher_class(request, code)
        batch = cls.batch
        if cls.status != ClassStatus.ACTIVE:
            cls.delete()
            messages.success(request, "Class deleted.")
        next_url = request.POST.get("next")
        if next_url and next_url.startswith("/"):
            return redirect(next_url)
        if batch:
            return redirect("batch-detail", pk=batch.pk)
        return redirect("dashboard")


class KickStudentView(TeacherRequiredMixin, View):
    """POST: end a student's attendance and disconnect them from the room."""

    def post(self, request, code, attendance_id):  # type: ignore[override]
        cls = _teacher_class(request, code)
        attendance = get_object_or_404(
            cls.attendance, pk=attendance_id, left_at__isnull=True
        )
        remote_participant(str(cls.room_id), student_identity(attendance))
        attendance.leave()
        return redirect("classes:detail", code=code)


class BanStudentView(TeacherRequiredMixin, View):
    """POST: ban this student's roll from the batch and remove them now."""

    def post(self, request, code, attendance_id):  # type: ignore[override]
        cls = _teacher_class(request, code)
        attendance = get_object_or_404(
            cls.attendance, pk=attendance_id, left_at__isnull=True
        )
        remote_participant(str(cls.room_id), student_identity(attendance))
        BannedRoll.ban(
            cls.batch,
            attendance.roll_number,
            reason=f"banned from '{cls.name}'",
            created_by=request.user,
        )
        attendance.leave()
        return redirect("classes:detail", code=code)


# ---------------------------------------------------------------------------
# JSON API endpoints (polled by the teacher UI)
# ---------------------------------------------------------------------------


class ClassStatusAPI(View):
    """GET: JSON class status for student polling."""

    def get(self, request, code):  # type: ignore[override]
        cls = get_object_or_404(LabClass, code=code)
        return JsonResponse({"status": cls.status, "name": cls.name})


class ClassRosterAPI(TeacherRequiredMixin, View):
    """GET: JSON roster of currently joined students."""

    def get(self, request, code):  # type: ignore[override]
        cls = _teacher_class(request, code)
        rows = cls.attendance.filter(left_at__isnull=True)
        return JsonResponse(
            {"students": [_attendance_row(a) for a in rows], "count": rows.count()}
        )


# ---------------------------------------------------------------------------
# Student: join by class code + roll number
# ---------------------------------------------------------------------------


class JoinByCodeView(View):
    """
    The student form on the landing page.

    POST `code` + `roll_number`. The roll must exist on the class's batch
    roster; the display name comes from that roster, so a student cannot choose
    their own identity. Join is immediate: the teacher does not approve.
    """

    def get(self, request):  # type: ignore[override]
        return redirect(reverse("accounts:login") + "?role=student")

    def post(self, request):  # type: ignore[override]
        form = JoinForm(request.POST)
        if not form.is_valid():
            messages.error(request, "Enter the class code and your roll number.")
            return redirect(reverse("accounts:login") + "?role=student")

        code = form.cleaned_data["code"].strip()
        roll = form.cleaned_data["roll_number"].strip()

        cls = LabClass.objects.filter(code=code).first()
        if cls is None:
            exam = Exam.objects.filter(code=code).first()
            if exam is not None:
                if exam.status == ExamStatus.ENDED:
                    messages.error(request, f'Exam "{exam.title}" has already ended.')
                    return redirect(reverse("accounts:login") + "?role=student")

                student = exam.batch.students.filter(roll_number=roll).first()
                if student is None:
                    messages.error(
                        request,
                        f"{roll} is not on the list for this exam. Check your roll number, "
                        "or ask your teacher to add you.",
                    )
                    return redirect(reverse("accounts:login") + f"?role=student&code={code}")

                if BannedRoll.is_banned(exam.batch, roll):
                    messages.error(
                        request, f"{roll} has been banned from this batch. Contact your teacher."
                    )
                    return redirect(reverse("accounts:login") + "?role=student")

                participant, _ = ExamParticipant.objects.get_or_create(
                    exam=exam,
                    student=student,
                    defaults={
                        "name": student.name,
                        "roll_number": student.roll_number,
                    },
                )
                request.session["labcast_exam"] = {
                    "exam": exam.code,
                    "participant_id": participant.pk,
                }
                return redirect("exams:workspace", code=exam.code)

            messages.error(request, f"No class found with code {code}.")
            return redirect(reverse("accounts:login") + "?role=student")
        if cls.status == ClassStatus.ENDED:
            messages.error(request, f'Class "{cls.name}" has already ended.')
            return redirect(reverse("accounts:login") + "?role=student")

        student = cls.batch.students.filter(roll_number=roll).first()
        if student is None:
            messages.error(
                request,
                f"{roll} is not on the list for this class. Check your roll number, "
                "or ask your teacher to add you.",
            )
            return redirect(reverse("accounts:login") + f"?role=student&code={code}")

        if BannedRoll.is_banned(cls.batch, roll):
            messages.error(
                request, f"{roll} has been banned from this batch. Contact your teacher."
            )
            return redirect(reverse("accounts:login") + "?role=student")

        attendance = cls.attendance.filter(
            student=student, left_at__isnull=True
        ).first()
        if attendance is None:
            attendance = Attendance.objects.create(
                student=student,
                lab_class=cls,
                name=student.name,
                roll_number=student.roll_number,
            )

        request.session[SESSION_KEY] = {
            "class": cls.code,
            "attendance_id": attendance.pk,
        }
        return redirect("classes:join", code=cls.code)


class ClassJoinView(View):
    """
    The class page itself: waiting room, join form, or the live broadcast.

    A student who already joined this class in this browser goes straight to the
    broadcast; anyone else is asked for their roll number.
    """

    template_name = "classes/join.html"

    def _class(self):
        return get_object_or_404(LabClass, code=self.kwargs["code"])

    def get(self, request, code):  # type: ignore[override]
        if not LabClass.objects.filter(code=code).exists() and (
            Exam.objects.filter(code=code).exists()
        ):
            return redirect("exams:workspace", code=code)
        cls = self._class()
        attendance = _current_student(request, cls)
        state = _join_state(cls, attendance)

        context: dict[str, Any] = {
            "lab_class": cls,
            "state": state,
            "form": JoinForm(initial={"code": cls.code}),
        }
        if attendance is not None:
            context["student"] = attendance
        if state == "joined":
            assert attendance is not None
            context["livekit_token"] = student_token(
                str(cls.room_id), student_identity(attendance), attendance.name
            )
            context["livekit_url"] = browser_livekit_url(request)
            context["turn_ice_servers"] = get_cloudflare_turn_credentials()
        return render(request, self.template_name, context)

    def post(self, request, code):  # type: ignore[override]
        """Roll-number entry from this page (no landing-page round trip)."""
        cls = self._class()
        if cls.status != ClassStatus.ACTIVE:
            return redirect("classes:join", code=code)

        roll = request.POST.get("roll_number", "").strip()
        student = cls.batch.students.filter(roll_number=roll).first()
        if student is None:
            messages.error(
                request,
                f"{roll} is not on the list for this class. Check your roll number.",
            )
            return redirect("classes:join", code=code)
        if BannedRoll.is_banned(cls.batch, roll):
            messages.error(request, f"{roll} has been banned from this batch.")
            return redirect("classes:join", code=code)

        attendance = cls.attendance.filter(
            student=student, left_at__isnull=True
        ).first()
        if attendance is None:
            attendance = Attendance.objects.create(
                student=student,
                lab_class=cls,
                name=student.name,
                roll_number=student.roll_number,
            )
        request.session[SESSION_KEY] = {
            "class": cls.code,
            "attendance_id": attendance.pk,
        }
        return redirect("classes:join", code=code)


class ClassLeaveView(View):
    """POST: leave the class and clear the student's session."""

    def post(self, request, code):  # type: ignore[override]
        cls = get_object_or_404(LabClass, code=code)
        attendance = _current_student(request, cls)
        if attendance is not None:
            attendance.leave()
        session = request.session.get(SESSION_KEY) or {}
        if session.get("class") == cls.code:
            del request.session[SESSION_KEY]
        return redirect("classes:join", code=code)
