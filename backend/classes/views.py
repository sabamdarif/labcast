# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
# SPDX-FileCopyrightText: 2026 DEV_Faizan <238895052+faizanfatmi@users.noreply.github.com>
"""
Class lifecycle and the student join flow.

Student sessions must own a current roster admission.
"""

import json
import uuid
from datetime import datetime
from typing import Any

from django.contrib import messages
from django.core.cache import cache
from django.db import connection, transaction
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.generic import DetailView, View

from accounts.views import TeacherRequiredMixin
from attendance.models import Attendance
from broadcast.token import (
    browser_livekit_url,
    browser_turn_servers,
    delete_room,
    remote_participant,
    student_identity,
    student_token,
    teacher_token,
)
from classes.forms import JoinForm
from classes.models import (
    ClassQuestion,
    ClassQuestionSubmission,
    ClassStatus,
    ClassTestCase,
    LabClass,
)
from exams.models import Exam
from security.models import BannedRoll
from security.payloads import json_object

from .guest import admission_owned, request_limited, signaling_binding

SESSION_KEY = "labcast_student"


def _teacher_class(request, code: str) -> LabClass:
    return get_object_or_404(LabClass, code=code, teacher=request.user)


def format_away_duration(seconds: int) -> str:
    """Format total away seconds as human readable (e.g. 45s, 4m, 4m 12s)."""
    if seconds < 60:
        return f"{seconds}s"
    minutes = seconds // 60
    rem_sec = seconds % 60
    if rem_sec == 0:
        return f"{minutes}m"
    return f"{minutes}m {rem_sec}s"


def _attendance_row(
    attendance: Attendance,
    is_banned: bool = False,
    now: datetime | None = None,
) -> dict[str, Any]:
    if now is None:
        now = timezone.now()
    is_left = attendance.left_at is not None and (now - attendance.left_at).total_seconds() >= 10
    away_sec = attendance.total_away_seconds
    if is_left and attendance.left_at is not None:
        away_sec += max(int((now - attendance.left_at).total_seconds()), 0)
    away_display = format_away_duration(away_sec) if away_sec > 0 else ""
    is_rejoined = not is_left and not is_banned and (
        attendance.leave_count > 0 or attendance.total_away_seconds > 0
    )
    return {
        "id": attendance.pk,
        "name": attendance.name,
        "roll_number": attendance.roll_number,
        "machine_number": attendance.machine_number,
        "os": attendance.os,
        "joined_at": attendance.joined_at.isoformat(),
        "is_banned": is_banned,
        "is_left": is_left,
        "is_rejoined": is_rejoined,
        "total_away_seconds": away_sec,
        "away_display": away_display,
    }


def _serialize_class_question(q: ClassQuestion, include_hidden: bool = False) -> dict[str, Any]:
    test_cases = []
    for tc in q.test_cases.all():
        if tc.is_hidden and not include_hidden:
            continue
        test_cases.append(
            {
                "id": tc.pk,
                "order": tc.order,
                "input_params": tc.input_params,
                "input_data": tc.input_data,
                "expected_output": tc.expected_output,
                "is_hidden": tc.is_hidden,
            }
        )
    return {
        "id": q.pk,
        "order": q.order,
        "title": q.title,
        "description_markdown": q.description_markdown,
        "function_name": q.function_name,
        "return_type": q.return_type,
        "takes_input": q.takes_input,
        "parameters": q.parameters,
        "starter_code": q.starter_code,
        "is_published": q.is_published,
        "published_at": q.published_at.isoformat() if q.published_at else None,
        "test_cases": test_cases,
    }


def _current_student(request, cls: LabClass):
    """The open Attendance row for this browser, if it belongs to this class."""
    session = request.session.get(SESSION_KEY) or {}
    if session.get("class") != cls.code:
        return None
    attendance_id = session.get("attendance_id")
    if not attendance_id:
        return None
    attendance = cls.attendance.filter(pk=attendance_id).first()
    if attendance and admission_owned(session, cls, attendance.student_id):
        return attendance
    return None


def _join_state(cls: LabClass, attendance) -> str:
    """
    What the join page should render.

    pending: the teacher has not started the class yet
    ended:   the class is over
    joined:  this browser is in the class
    joinable: the student needs to enter their private passcode
    """
    if cls.status == ClassStatus.PENDING:
        return "pending"
    if cls.status == ClassStatus.ENDED:
        return "ended"
    if attendance is not None:
        return "joined"
    return "joinable"


class ClassDetailView(TeacherRequiredMixin, DetailView):
    """One class: live roster, attendance for a finished class, and actions."""

    template_name = "classes/detail.html"
    context_object_name = "lab_class"

    def get_object(self, queryset=None):  # type: ignore[override]
        return _teacher_class(self.request, self.kwargs["code"])

    def get_context_data(self, **kwargs):  # type: ignore[override]
        ctx = super().get_context_data(**kwargs)
        cls = self.object
        ctx["media_disconnect_failed"] = cache.get(f"room-disconnect:{cls.pk}", False)
        banned_rolls = set(cls.batch.bans.values_list("roll_number", flat=True))
        now = timezone.now()
        roster_rows = []
        for att in cls.attendance.all().order_by("joined_at"):
            setattr(att, "is_banned", att.roll_number in banned_rolls)
            is_left = att.left_at is not None and (now - att.left_at).total_seconds() >= 10
            setattr(att, "is_left", is_left)
            away_sec = att.total_away_seconds
            if is_left and att.left_at is not None:
                away_sec += max(int((now - att.left_at).total_seconds()), 0)
            setattr(att, "away_display", format_away_duration(away_sec) if away_sec > 0 else "")
            setattr(att, "total_away_seconds_display", away_sec)
            is_rejoined = not is_left and not att.is_banned and (
                att.leave_count > 0 or att.total_away_seconds > 0
            )
            setattr(att, "is_rejoined", is_rejoined)
            roster_rows.append(att)

        ctx["roster"] = roster_rows
        ctx["joined_count"] = (
            cls.attendance.filter(left_at__isnull=True, is_kicked=False)
            .exclude(roll_number__in=banned_rolls)
            .count()
        )
        ctx["total_students"] = cls.batch.students.count()
        teacher_code = cls.teacher.private_code if cls.teacher else ""
        if teacher_code:
            ctx["join_url"] = self.request.build_absolute_uri(
                reverse("classes:direct-link", kwargs={"passcode": teacher_code, "code": cls.code})
            )
        else:
            ctx["join_url"] = self.request.build_absolute_uri(
                reverse("classes:join", kwargs={"code": cls.code})
            )
        ctx["teacher_passcode"] = teacher_code
        if cls.status == ClassStatus.ACTIVE:
            ctx["livekit_token"] = teacher_token(
                str(cls.room_id), f"teacher-{self.request.user.pk}"
            )
            ctx["livekit_url"] = browser_livekit_url(self.request)
            ctx["turn_ice_servers"] = browser_turn_servers(
                self.request, f"teacher-{self.request.user.pk}"
            )

        questions = [
            _serialize_class_question(q, include_hidden=True)
            for q in cls.questions.all().prefetch_related("test_cases")
        ]
        ctx["questions"] = questions
        ctx["questions_data"] = questions
        ctx["active_question"] = next((q for q in questions if q["is_published"]), None)
        ctx["allowed_languages"] = ["python", "c", "cpp", "java"]
        ctx["allowed_languages_json"] = json.dumps(ctx["allowed_languages"])

        if cls.status == ClassStatus.ENDED:
            attended_map = {a.roll_number: a for a in cls.attendance.all()}
            ctx["attendance_rows"] = [
                {
                    "roll_number": student.roll_number,
                    "name": student.name,
                    "present": student.roll_number in attended_map,
                    "banned": student.roll_number in banned_rolls,
                    "total_away_seconds": (
                        attended_map[student.roll_number].total_away_seconds
                        if student.roll_number in attended_map
                        else 0
                    ),
                    "away_display": (
                        format_away_duration(attended_map[student.roll_number].total_away_seconds)
                        if student.roll_number in attended_map
                        and attended_map[student.roll_number].total_away_seconds > 0
                        else ""
                    ),
                }
                for student in cls.batch.students.all()
            ]
            ctx["attendance_count"] = len(attended_map)
            ctx["absent_count"] = max(ctx["total_students"] - len(attended_map), 0)
        return ctx


class ClassStartView(TeacherRequiredMixin, View):
    """POST: start a PENDING class. Only one ACTIVE class per teacher at a time."""

    def post(self, request, code):  # type: ignore[override]
        cls = _teacher_class(request, code)
        if cls.status == ClassStatus.ACTIVE:
            return redirect("classes:detail", code=code)
        active = (
            LabClass.objects.filter(teacher=request.user, status=ClassStatus.ACTIVE)
            .exclude(pk=cls.pk)
            .first()
        )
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
        with transaction.atomic():
            cls = get_object_or_404(
                LabClass.objects.select_for_update(), code=code, teacher=request.user,
            )
            if cls.status not in (ClassStatus.ACTIVE, ClassStatus.ENDED):
                return redirect("classes:detail", code=code)
            cls.end()
            cls.attendance.filter(left_at__isnull=True).update(left_at=timezone.now())
        if not delete_room(str(cls.room_id)):
            cache.set(f"room-disconnect:{cls.pk}", True, timeout=7 * 86400)
            if connection.vendor == "postgresql":
                from exams.tasks import disconnect_class

                disconnect_class.defer(class_id=cls.pk, room_id=str(cls.room_id))
                messages.warning(request, "Room disconnect failed. LabCast will retry.")
            else:
                messages.error(request, "Could not disconnect the room. Try stopping it again.")
        else:
            cache.delete(f"room-disconnect:{cls.pk}")
        return redirect("classes:detail", code=code)


def _is_json_request(request) -> bool:
    return request.headers.get(
        "x-requested-with"
    ) == "XMLHttpRequest" or "application/json" in request.headers.get("accept", "")


class ClassDeleteView(TeacherRequiredMixin, View):
    """POST: delete a PENDING or ENDED class (never an ACTIVE one)."""

    def post(self, request, code):  # type: ignore[override]
        cls = _teacher_class(request, code)
        batch = cls.batch
        if cls.status != ClassStatus.ACTIVE:
            cls.delete()
            if _is_json_request(request):
                return JsonResponse({"status": "ok", "action": "delete", "code": code})
            messages.success(request, "Class deleted.")
        elif _is_json_request(request):
            return JsonResponse(
                {"status": "error", "message": "Cannot delete an active class."},
                status=400,
            )
        next_url = request.POST.get("next")
        if next_url and next_url.startswith("/") and url_has_allowed_host_and_scheme(
            next_url, allowed_hosts=set(), require_https=request.is_secure()
        ):
            return redirect(next_url)
        if batch:
            return redirect("batch-detail", pk=batch.pk)
        return redirect("dashboard")


class KickStudentView(TeacherRequiredMixin, View):
    """POST: end a student's attendance and disconnect them from the room."""

    def post(self, request, code, attendance_id):  # type: ignore[override]
        cls = _teacher_class(request, code)
        attendance = get_object_or_404(cls.attendance, pk=attendance_id)
        attendance.mark_left(is_kicked=True)
        pending = _disconnect_guest(request, cls, attendance)
        if _is_json_request(request):
            return JsonResponse(
                {
                    "status": "ok",
                    "action": "kick",
                    "media_pending": pending,
                    "attendance_id": attendance.pk,
                    "roll_number": attendance.roll_number,
                }
            )
        return redirect("classes:detail", code=code)


class BanStudentView(TeacherRequiredMixin, View):
    """POST: ban this student's roll from the batch and remove them now."""

    def post(self, request, code, attendance_id):  # type: ignore[override]
        cls = _teacher_class(request, code)
        attendance = get_object_or_404(cls.attendance, pk=attendance_id)
        BannedRoll.ban(
            cls.batch,
            attendance.roll_number,
            reason=f"banned from '{cls.name}'",
            created_by=request.user,
        )
        attendance.mark_left(is_kicked=True)
        pending = _disconnect_guest(request, cls, attendance)
        if _is_json_request(request):
            return JsonResponse(
                {
                    "status": "ok",
                    "action": "ban",
                    "media_pending": pending,
                    "attendance_id": attendance.pk,
                    "roll_number": attendance.roll_number,
                }
            )
        return redirect("classes:detail", code=code)


def _disconnect_guest(request, cls, attendance):
    if remote_participant(str(cls.room_id), student_identity(attendance)):
        return False
    if connection.vendor == "postgresql":
        from exams.tasks import disconnect_guest

        disconnect_guest.defer(attendance_id=attendance.pk)
        messages.warning(request, "Student disconnect failed. LabCast will retry.")
    else:
        messages.warning(request, "LiveKit did not confirm the disconnect. Retry if needed.")
    return True


class UnbanStudentView(TeacherRequiredMixin, View):
    """POST: lift a ban on this student's roll number and restore attendance."""

    def post(self, request, code, attendance_id):  # type: ignore[override]
        cls = _teacher_class(request, code)
        attendance = get_object_or_404(cls.attendance, pk=attendance_id)
        BannedRoll.unban(cls.batch, attendance.roll_number)
        attendance.mark_rejoined()
        if _is_json_request(request):
            return JsonResponse(
                {
                    "status": "ok",
                    "action": "unban",
                    "attendance_id": attendance.pk,
                    "roll_number": attendance.roll_number,
                }
            )
        return redirect("classes:detail", code=code)


class ClassStatusAPI(View):
    """GET: JSON class status for student polling."""

    def get(self, request, code):  # type: ignore[override]
        cls = get_object_or_404(LabClass, code=code)
        active_q = cls.questions.filter(is_published=True).order_by("-published_at", "-id").first()
        data: dict[str, Any] = {
            "status": cls.status,
            "name": cls.name,
            "active_question_id": active_q.pk if active_q else None,
        }
        session = request.session.get(SESSION_KEY) or {}
        if session.get("class") == cls.code:
            attendance_id = session.get("attendance_id")
            if attendance_id:
                attendance = _current_student(request, cls)
                if attendance:
                    if BannedRoll.is_banned(cls.batch_id, attendance.roll_number):
                        data["student_status"] = "banned"
                    elif attendance.is_kicked or attendance.left_at is not None:
                        data["student_status"] = "kicked"
                    else:
                        data["student_status"] = "active"
                else:
                    data["student_status"] = "removed"
        response = JsonResponse(data)
        response["Cache-Control"] = "private, no-store"
        return response


class ClassRosterAPI(TeacherRequiredMixin, View):
    """GET: JSON roster of currently joined students."""

    def get(self, request, code):  # type: ignore[override]
        cls = _teacher_class(request, code)
        banned_rolls = set(cls.batch.bans.values_list("roll_number", flat=True))
        students = []
        now = timezone.now()
        for att in cls.attendance.all().order_by("joined_at"):
            is_banned = att.roll_number in banned_rolls
            students.append(_attendance_row(att, is_banned=is_banned, now=now))
        present_count = (
            cls.attendance.filter(left_at__isnull=True, is_kicked=False)
            .exclude(roll_number__in=banned_rolls)
            .count()
        )
        return JsonResponse({"students": students, "count": present_count})


class ClassJoinView(View):
    """Render the waiting room or broadcast for a roster guest."""

    template_name = "classes/join.html"

    def get(self, request, code):  # type: ignore[override]
        cls = LabClass.objects.filter(code=code).first()
        if cls is None:
            return redirect("exams:workspace", code=get_object_or_404(Exam, code=code).code)
        attendance = _current_student(request, cls)

        if attendance is not None and cls.status == ClassStatus.ACTIVE:
            if BannedRoll.is_banned(cls.batch_id, attendance.roll_number):
                session = request.session.get(SESSION_KEY) or {}
                if session.get("class") == cls.code:
                    del request.session[SESSION_KEY]
                messages.error(
                    request, f"{attendance.roll_number} has been banned from this batch."
                )
                return redirect(f"/accounts/login/?role=student&code={cls.code}")
            if attendance.is_kicked:
                session = request.session.get(SESSION_KEY) or {}
                if session.get("class") == cls.code:
                    del request.session[SESSION_KEY]
                messages.error(request, "You have been removed from this class by the teacher.")
                return redirect(f"/accounts/login/?role=student&code={cls.code}")
            if attendance.left_at is not None:
                attendance.mark_rejoined()

        state = _join_state(cls, attendance)

        if state == "joinable":
            teacher_code = cls.teacher.private_code if cls.teacher else ""
            passcode_arg = f"&passcode={teacher_code}" if teacher_code else ""
            messages.info(request, "Enter your roll number to join.")
            return redirect(f"/accounts/login/?role=student&code={cls.code}{passcode_arg}")

        session = request.session.get(SESSION_KEY) or {}
        join_token = session.get("join_token")
        if attendance is not None and not join_token:
            join_token = uuid.uuid4().hex
            session["join_token"] = join_token
            request.session[SESSION_KEY] = session

        context: dict[str, Any] = {
            "lab_class": cls,
            "state": state,
            "form": JoinForm(initial={"code": cls.code}),
            "join_token": join_token,
        }
        if attendance is not None:
            context["student"] = attendance
        if state == "joined":
            assert attendance is not None
            context["livekit_token"] = student_token(
                str(cls.room_id), student_identity(attendance), attendance.name,
                signaling_binding(session["owner"]),
            )
            context["livekit_url"] = browser_livekit_url(request)
            context["turn_ice_servers"] = browser_turn_servers(
                request, student_identity(attendance)
            )
            active_q = (
                cls.questions.filter(is_published=True).order_by("-published_at", "-id").first()
            )
            if active_q:
                sub = ClassQuestionSubmission.objects.filter(
                    attendance=attendance, question=active_q
                ).first()
                q_data = _serialize_class_question(active_q, include_hidden=False)
                if sub:
                    q_data["has_submitted"] = True
                    q_data["submitted_passed"] = sub.passed
                    q_data["submitted_code"] = sub.code
                    q_data["submitted_language"] = sub.language
                context["active_question_data"] = q_data
            else:
                context["active_question_data"] = None
            context["allowed_languages"] = ["python", "c", "cpp", "java"]
            context["allowed_languages_json"] = json.dumps(context["allowed_languages"])
        return render(request, self.template_name, context)

    def post(self, request, code):
        cls = LabClass.objects.filter(code=code).first()
        passcode = request.POST.get("passcode", "").strip() or (
            cls.teacher.private_code if cls and cls.teacher else ""
        )
        roll = request.POST.get("roll_number", "").strip()
        from .guest import GuestJoinView

        join_view = GuestJoinView()
        request.POST = request.POST.copy()
        request.POST["code"] = code
        request.POST["passcode"] = passcode
        request.POST["roll_number"] = roll
        return join_view.post(request)


class ClassDirectLinkView(View):
    """
    Direct student join link: /<passcode>/<code>/
    Redirects to the student portal with PIN and teacher passcode pre-filled.
    """

    def get(self, request, passcode: str, code: str):
        cls = LabClass.objects.filter(code=code).first()
        if cls and cls.status == ClassStatus.ACTIVE:
            attendance = _current_student(request, cls)
            if attendance and not attendance.is_kicked:
                return redirect("classes:join", code=code)
        elif not cls:
            exam = Exam.objects.filter(code=code).first()
            if exam and exam.status == "ACTIVE":
                from exams.views import _current_participant

                participant = _current_participant(request, exam)
                if participant and participant.status != "banned":
                    return redirect("exams:workspace", code=code)
        return redirect(f"/accounts/login/?role=student&code={code}&passcode={passcode}")


class ClassLeaveView(View):
    """POST: leave the class and disable the admission until the guest returns."""

    def post(self, request, code):  # type: ignore[override]
        cls = get_object_or_404(LabClass, code=code)
        attendance = _current_student(request, cls)
        if attendance is not None:
            attendance.leave()
        session = request.session.get(SESSION_KEY) or {}
        if session.get("class") == cls.code:
            del request.session[SESSION_KEY]
        return redirect("classes:join", code=code)


class ClassBeaconLeaveView(View):
    """POST beacon sent via navigator.sendBeacon when student leaves or closes tab."""

    def post(self, request, code):  # type: ignore[override]
        cls = LabClass.objects.filter(code=code).first()
        if not cls or cls.status == ClassStatus.ENDED:
            return HttpResponse(status=204)
        session = request.session.get(SESSION_KEY) or {}
        if session.get("class") != cls.code:
            return HttpResponse(status=204)
        token = request.POST.get("join_token") or request.headers.get("X-Join-Token")
        if not token or token != session.get("join_token"):
            return HttpResponse(status=204)
        attendance = _current_student(request, cls)
        if attendance and attendance.left_at is None:
            attendance.mark_left()
        return HttpResponse(status=204)


class ClassQuestionAPI(TeacherRequiredMixin, View):
    """Teacher API: list, create, update, and delete class questions."""

    def get(self, request, code):  # type: ignore[override]
        cls = _teacher_class(request, code)
        questions = [
            _serialize_class_question(q, include_hidden=True)
            for q in cls.questions.all().prefetch_related("test_cases")
        ]
        return JsonResponse({"status": "ok", "questions": questions})

    def post(self, request, code):  # type: ignore[override]
        cls = _teacher_class(request, code)
        try:
            payload = json_object(request)
        except ValueError:
            return JsonResponse({"status": "error", "error": "Invalid JSON"}, status=400)

        q_id = payload.get("id")
        if (q_id is not None and (type(q_id) is not int or not 0 < q_id < 2**63)) or any(
            key in payload and not isinstance(payload[key], str)
            for key in ("title", "description_markdown", "function_name", "return_type")
        ):
            return JsonResponse({"error": "Invalid question."}, status=400)
        title = payload.get("title", "").strip() or "Untitled Question"
        description_markdown = payload.get("description_markdown", "")
        function_name = payload.get("function_name", "").strip() or "solve"
        return_type = payload.get("return_type", "").strip() or "void"
        takes_input = bool(payload.get("takes_input", True))
        parameters = payload.get("parameters", [])
        starter_code = payload.get("starter_code", {})
        test_cases_data = payload.get("test_cases", [])
        if (
            len(title) > 255 or len(description_markdown) > 16000
            or len(function_name) > 100 or len(return_type) > 50
            or not isinstance(parameters, list) or len(parameters) > 12
            or not all(
                isinstance(item, dict) and isinstance(item.get("name"), str)
                and isinstance(item.get("type"), str) for item in parameters
            )
            or not isinstance(starter_code, dict)
            or not all(
                lang in ("python", "c", "cpp", "java")
                and isinstance(source, str) and len(source) <= 64 * 1024
                for lang, source in starter_code.items()
            )
            or not isinstance(test_cases_data, list) or len(test_cases_data) > 20
            or not all(
                isinstance(case, dict)
                and isinstance(case.get("input_params", {}), dict)
                and isinstance(case.get("input_data", ""), str)
                and len(case.get("input_data", "")) <= 8192
                and isinstance(case.get("expected_output", ""), str)
                and len(case.get("expected_output", "")) <= 8192
                for case in test_cases_data
            )
        ):
            return JsonResponse({"error": "Invalid question or test case."}, status=400)

        with transaction.atomic():
            if q_id:
                q = get_object_or_404(ClassQuestion, lab_class=cls, pk=q_id)
                q.title = title
                q.description_markdown = description_markdown
                q.function_name = function_name
                q.return_type = return_type
                q.takes_input = takes_input
                q.parameters = parameters
                q.starter_code = starter_code
                q.save()
            else:
                max_order = cls.questions.count() + 1
                q = ClassQuestion.objects.create(
                    lab_class=cls,
                    order=max_order,
                    title=title,
                    description_markdown=description_markdown,
                    function_name=function_name,
                    return_type=return_type,
                    takes_input=takes_input,
                    parameters=parameters,
                    starter_code=starter_code,
                )

            q.test_cases.all().delete()
            for idx, tc in enumerate(test_cases_data, start=1):
                ClassTestCase.objects.create(
                    question=q,
                    order=idx,
                    input_params=tc.get("input_params", {}),
                    input_data=tc.get("input_data", ""),
                    expected_output=tc.get("expected_output", ""),
                    is_hidden=bool(tc.get("is_hidden", False)),
                )

        return JsonResponse(
            {
                "status": "ok",
                "question": _serialize_class_question(q, include_hidden=True),
            }
        )

    def delete(self, request, code):  # type: ignore[override]
        cls = _teacher_class(request, code)
        try:
            payload = json_object(request)
        except ValueError:
            return JsonResponse({"status": "error", "error": "Invalid JSON"}, status=400)
        q_id = payload.get("id")
        if type(q_id) is not int or not 0 < q_id < 2**63:
            return JsonResponse({"status": "error", "error": "Missing id"}, status=400)
        q = get_object_or_404(ClassQuestion, lab_class=cls, pk=q_id)
        q.delete()
        return JsonResponse({"status": "ok"})


class ClassQuestionPublishAPI(TeacherRequiredMixin, View):
    """Teacher API: publish a live question to all students."""

    def post(self, request, code, pk):  # type: ignore[override]
        cls = _teacher_class(request, code)
        q = get_object_or_404(ClassQuestion, lab_class=cls, pk=pk)
        with transaction.atomic():
            cls.questions.exclude(pk=q.pk).update(is_published=False)
            q.is_published = True
            q.published_at = timezone.now()
            q.save(update_fields=["is_published", "published_at"])

        return JsonResponse(
            {
                "status": "ok",
                "question": _serialize_class_question(q, include_hidden=True),
            }
        )


class ClassQuestionWithdrawAPI(TeacherRequiredMixin, View):
    """Teacher API: withdraw active live question."""

    def post(self, request, code, pk):  # type: ignore[override]
        cls = _teacher_class(request, code)
        q = get_object_or_404(ClassQuestion, lab_class=cls, pk=pk)
        q.is_published = False
        q.save(update_fields=["is_published"])
        return JsonResponse({"status": "ok"})


class ClassQuestionResultsAPI(TeacherRequiredMixin, View):
    """Teacher API: live submission metrics and roll breakdown."""

    def get(self, request, code, pk):  # type: ignore[override]
        cls = _teacher_class(request, code)
        q = get_object_or_404(ClassQuestion, lab_class=cls, pk=pk)

        target_roll = request.GET.get("roll", "").strip()
        if target_roll:
            submission = (
                q.submissions.select_related("attendance")
                .filter(attendance__roll_number=target_roll)
                .first()
            )
            if not submission:
                return JsonResponse(
                    {"status": "error", "message": "Submission not found"}, status=404
                )
            return JsonResponse(
                {
                    "status": "ok",
                    "roll_number": submission.attendance.roll_number,
                    "name": submission.attendance.name,
                    "passed": submission.passed,
                    "language": submission.language,
                    "code": submission.code,
                    "test_results": submission.test_results,
                    "submitted_at": submission.submitted_at.strftime("%H:%M:%S"),
                }
            )

        is_summary = request.GET.get("summary") == "1"
        joined_count = cls.attendance.filter(left_at__isnull=True).count()
        submissions = q.submissions.select_related("attendance")

        if is_summary:
            sub_list = [
                {
                    "roll_number": s.attendance.roll_number,
                    "name": s.attendance.name,
                    "passed": s.passed,
                    "language": s.language,
                    "submitted_at": s.submitted_at.strftime("%H:%M:%S"),
                }
                for s in submissions
            ]
        else:
            sub_list = [
                {
                    "roll_number": s.attendance.roll_number,
                    "name": s.attendance.name,
                    "passed": s.passed,
                    "language": s.language,
                    "code": s.code,
                    "test_results": s.test_results,
                    "submitted_at": s.submitted_at.strftime("%H:%M:%S"),
                }
                for s in submissions
            ]

        return JsonResponse(
            {
                "status": "ok",
                "question_id": q.pk,
                "total_joined": joined_count,
                "submitted_count": len(sub_list),
                "passed_count": sum(1 for s in sub_list if s["passed"]),
                "submissions": sub_list,
            }
        )


class ClassActiveQuestionAPI(View):
    """Student API: fetch the current active question if joined."""

    def get(self, request, code):  # type: ignore[override]
        cls = get_object_or_404(LabClass, code=code)
        attendance = _current_student(request, cls)
        if attendance is None:
            return JsonResponse({"error": "Forbidden"}, status=403)

        if cls.status != ClassStatus.ACTIVE or attendance.is_kicked or BannedRoll.is_banned(
            cls.batch_id, attendance.roll_number
        ):
            return JsonResponse({"error": "Forbidden"}, status=403)
        active_q = cls.questions.filter(is_published=True).order_by("-published_at", "-id").first()
        if not active_q:
            return JsonResponse({"active": False})

        sub = ClassQuestionSubmission.objects.filter(
            attendance=attendance, question=active_q
        ).first()
        q_data = _serialize_class_question(active_q, include_hidden=False)
        return JsonResponse(
            {
                "active": True,
                "question": q_data,
                "submission": {
                    "passed": sub.passed,
                    "code": sub.code,
                    "language": sub.language,
                }
                if sub
                else None,
            }
        )


class ClassQuestionSubmitAPI(View):
    """Receive unverified practice results for an active question."""

    def post(self, request, code, pk):  # type: ignore[override]
        if request_limited(request, "practice-submit", 1800):
            return JsonResponse({"error": "Try again shortly."}, status=429)
        cls = get_object_or_404(LabClass, code=code)
        attendance = _current_student(request, cls)
        if attendance is None:
            return JsonResponse({"error": "Forbidden"}, status=403)

        if cls.status != ClassStatus.ACTIVE or attendance.is_kicked or BannedRoll.is_banned(
            cls.batch_id, attendance.roll_number
        ):
            return JsonResponse({"error": "Forbidden"}, status=403)
        q = get_object_or_404(ClassQuestion, lab_class=cls, pk=pk, is_published=True)
        try:
            payload = json_object(request)
        except ValueError:
            return JsonResponse({"error": "Invalid JSON"}, status=400)

        language = payload.get("language")
        code_text = payload.get("code")
        passed = payload.get("passed", False)
        test_results = payload.get("test_results", [])
        if (
            language not in ("python", "c", "cpp", "java") or not isinstance(code_text, str)
            or len(code_text) > 64 * 1024 or type(passed) is not bool
            or not isinstance(test_results, list) or len(test_results) > 50
        ):
            return JsonResponse({"error": "Invalid practice submission."}, status=400)

        submission, _ = ClassQuestionSubmission.objects.update_or_create(
            attendance=attendance,
            question=q,
            defaults={
                "language": language,
                "code": code_text,
                "passed": passed,
                "test_results": test_results,
            },
        )
        return JsonResponse({"status": "ok", "passed": submission.passed})
