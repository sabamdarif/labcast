# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
# SPDX-FileCopyrightText: 2026 DEV_Faizan <238895052+faizanfatmi@users.noreply.github.com>
"""
Class lifecycle and the student join flow.

Student sessions must own a current roster admission.
"""

from datetime import datetime
from typing import Any

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import transaction
from django.db.models import OuterRef, Subquery
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.generic import DetailView, View

from accounts.student_auth import SESSION_KEY as ACCOUNT_SESSION_KEY
from accounts.student_auth import current_account, student_login_redirect, student_memberships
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
from classes.models import (
    ClassQuestion,
    ClassQuestionSubmission,
    ClassStatus,
    ClassTestCase,
    LabClass,
)
from config.room_events import authorize_events, event_channel, notify, session_event
from exams.authoring import authoring_question
from exams.contracts import CAPABILITIES
from exams.models import Exam
from security.models import BannedRoll
from security.payloads import json_object

from .admission import (
    CLASS_SESSION as SESSION_KEY,
)
from .admission import remember_room, request_limited, room_membership, signaling_binding
from .challenges import (
    LANGUAGES,
    deliver_challenge,
    publish_challenge,
    serialize_class_question,
    student_challenge,
)
from .feedback import Verdict
from .submissions import record_attempt


def _teacher_class(request, code: str) -> LabClass:
    return get_object_or_404(LabClass, code=code, teacher=request.user)


def format_away_duration(seconds: int) -> str:
    """Format total away seconds as human readable (e.g. 45s, 4m, 4m 12s, 1h 4m 12s)."""
    if seconds < 60:
        return f"{seconds}s"
    if seconds < 3600:
        minutes = seconds // 60
        rem_sec = seconds % 60
        if rem_sec == 0:
            return f"{minutes}m"
        return f"{minutes}m {rem_sec}s"
    hours = seconds // 3600
    rem_min = (seconds % 3600) // 60
    rem_sec = seconds % 60
    if rem_sec == 0:
        if rem_min == 0:
            return f"{hours}h"
        return f"{hours}h {rem_min}m"
    if rem_min == 0:
        return f"{hours}h 0m {rem_sec}s"
    return f"{hours}h {rem_min}m {rem_sec}s"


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
        "left_at": attendance.left_at.isoformat() if attendance.left_at else None,
        "recorded_away_seconds": attendance.total_away_seconds,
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
        pk=attendance_id, student__in=student_memberships(request),
    ).first()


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
        ctx["total_students"] = cls.batch.students.filter(is_enrolled=True).count()
        ctx["join_url"] = self.request.build_absolute_uri(
            reverse("classes:join", kwargs={"code": cls.code})
        )
        if cls.status == ClassStatus.ACTIVE:
            ctx["livekit_token"] = teacher_token(
                str(cls.room_id), f"teacher-{self.request.user.pk}"
            )
            ctx["livekit_url"] = browser_livekit_url(self.request)
            ctx["turn_ice_servers"] = browser_turn_servers(
                self.request, f"teacher-{self.request.user.pk}"
            )

            questions = list(cls.questions.prefetch_related("test_cases"))
            ctx["questions_data"] = [
                serialize_class_question(q, include_hidden=True)
                for q in questions if q.definition is None or q.published_at
            ]
            ctx["has_legacy_questions"] = any(q.definition is None for q in questions)
            ctx["definitions"] = [
                authoring_question(q) for q in questions if q.definition is not None
                and q.published_at is None
            ]
            ctx["capabilities"] = CAPABILITIES
            ctx["allowed_languages"] = LANGUAGES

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
                for student in (cls.enrolled_students.all() if cls.roster_recorded
                                else cls.batch.students.filter(is_enrolled=True))
            ]
            ctx["attendance_count"] = len(attended_map)
            ctx["absent_count"] = max(ctx["total_students"] - len(attended_map), 0)
        return ctx


class ClassStartView(TeacherRequiredMixin, View):
    """POST: start a PENDING class. Only one ACTIVE class per teacher at a time."""

    @transaction.atomic
    def post(self, request, code):  # type: ignore[override]
        get_user_model().objects.select_for_update().get(pk=request.user.pk)
        cls = _teacher_class(request, code)
        if cls.status == ClassStatus.ACTIVE:
            return redirect("classes:detail", code=code)
        active = (
            LabClass.objects.filter(teacher=request.user, status=ClassStatus.ACTIVE)
            .exclude(pk=cls.pk)
            .first()
        )
        if active is not None:
            return redirect("classes:detail", code=code)
        cls.start()
        notify(event_channel("class", cls.pk))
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
            notify(event_channel("class", cls.pk), event_channel("class", cls.pk, "teacher"))
        if not delete_room(str(cls.room_id)):
            cache.set(f"room-disconnect:{cls.pk}", True, timeout=7 * 86400)
            from exams.tasks import disconnect_class

            disconnect_class.delay(class_id=cls.pk, room_id=str(cls.room_id))
        else:
            cache.delete(f"room-disconnect:{cls.pk}")
        return redirect("classes:detail", code=code)


def _is_json_request(request) -> bool:
    return request.headers.get(
        "x-requested-with"
    ) == "XMLHttpRequest" or "application/json" in request.headers.get("accept", "")


class ClassDeleteView(TeacherRequiredMixin, View):
    """POST: Delete a class before it starts."""

    @transaction.atomic
    def post(self, request, code):  # type: ignore[override]
        cls = get_object_or_404(
            LabClass.objects.select_for_update(), code=code, teacher=request.user,
        )
        batch = cls.batch
        if cls.status == ClassStatus.PENDING:
            notify(event_channel("class", cls.pk))
            cls.delete()
            if _is_json_request(request):
                return JsonResponse({"status": "ok", "action": "delete", "code": code})
        elif _is_json_request(request):
            return JsonResponse(
                {"status": "error", "message": "Only unstarted classes can be deleted."},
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
    from exams.tasks import disconnect_guest

    disconnect_guest.delay(attendance_id=attendance.pk)
    return True


class UnbanStudentView(TeacherRequiredMixin, View):
    """POST: lift a ban on this student's roll number and restore attendance."""

    def post(self, request, code, attendance_id):  # type: ignore[override]
        cls = _teacher_class(request, code)
        attendance = get_object_or_404(cls.attendance, pk=attendance_id)
        with transaction.atomic():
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


class ClassStudentEvents(View):
    """Subscribe a roster member to class state, including a ban being lifted."""

    def get(self, request, code):
        cls = get_object_or_404(LabClass, code=code)
        student = student_memberships(request).filter(batch_id=cls.batch_id).first()
        if not student:
            return HttpResponse(status=403)
        return authorize_events(
            event_channel("class", cls.pk),
            event_channel("batch", cls.batch_id, f"student-{student.pk}"),
            event_channel("account", student.account_id),
            session_event(request.session.session_key),
        )


class ClassMonitorEvents(TeacherRequiredMixin, View):
    """Subscribe the class owner to roster and result changes."""

    def get(self, request, code):
        cls = _teacher_class(request, code)
        return authorize_events(event_channel("class", cls.pk, "teacher"))


class ClassStatusAPI(View):
    """GET: Current class state for students."""

    def get(self, request, code):  # type: ignore[override]
        cls = get_object_or_404(LabClass, code=code)
        if request.GET.get("member") == "1" and not current_account(request):
            return JsonResponse({"error": "Unauthorized session."}, status=403)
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
        if "student_status" not in data and request.session.get(ACCOUNT_SESSION_KEY):
            if not room_membership(request, cls):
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


@method_decorator(never_cache, name="dispatch")
class ClassJoinView(View):
    """Render a waiting room or broadcast for a signed-in roster student."""

    template_name = "classes/join.html"

    def get(self, request, code):
        if not current_account(request):
            return student_login_redirect(request)
        cls = LabClass.objects.filter(code=code).first()
        if cls is None:
            return redirect("exams:workspace", code=get_object_or_404(Exam, code=code).code)
        student = room_membership(request, cls)
        if not student:
            return HttpResponse("This class is unavailable to your account.", status=403)
        if cls.status == ClassStatus.ENDED:
            return redirect("students:class-history", code=cls.code)

        attendance = None
        if cls.status == ClassStatus.ACTIVE:
            with transaction.atomic():
                cls = get_object_or_404(LabClass.objects.select_for_update(), pk=cls.pk)
                if cls.status == ClassStatus.ENDED:
                    return redirect("students:class-history", code=cls.code)
                attendance, created = Attendance.objects.select_for_update().get_or_create(
                    lab_class=cls, student=student,
                    defaults={"roll_number": student.roll_number, "name": student.name},
                )
                if attendance.is_kicked or BannedRoll.is_banned(
                    cls.batch_id, attendance.roll_number,
                ):
                    return HttpResponse("This class is unavailable to your account.", status=403)
                if attendance.left_at is not None:
                    attendance.mark_rejoined()
                elif created:
                    notify(event_channel("class", cls.pk, "teacher"))
            remember_room(request, SESSION_KEY, cls.code, attendance.pk)

        state = "joined" if attendance else "pending"
        session = request.session.get(SESSION_KEY, {})
        join_token = session.get("join_token")
        context: dict[str, Any] = {
            "lab_class": cls,
            "state": state,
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
                q_data = {**student_challenge(active_q)}
                if sub:
                    q_data["has_submitted"] = True
                    q_data["verdict"] = sub.verdict if sub.legacy_feedback else Verdict.PENDING
                    q_data["browser_check"] = sub.browser_check
                    q_data["submitted_code"] = sub.code
                    q_data["submitted_language"] = sub.language
                context["active_question_data"] = q_data
            else:
                context["active_question_data"] = None
            context["allowed_languages"] = LANGUAGES
        response = render(request, self.template_name, context)
        if state == "joined":
            response["Cross-Origin-Opener-Policy"] = "same-origin"
            response["Cross-Origin-Embedder-Policy"] = "require-corp"
        return response


class ClassLeaveView(View):
    """Leave the class until the student rejoins."""

    def post(self, request, code):  # type: ignore[override]
        cls = get_object_or_404(LabClass, code=code)
        attendance = _current_student(request, cls)
        if attendance is not None:
            attendance.leave()
        session = request.session.get(SESSION_KEY) or {}
        if session.get("class") == cls.code:
            del request.session[SESSION_KEY]
        return redirect("students:dashboard")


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
            serialize_class_question(q, include_hidden=True)
            for q in cls.questions.all().prefetch_related("test_cases")
        ]
        return JsonResponse({"status": "ok", "questions": questions})

    def post(self, request, code):  # type: ignore[override]
        cls = _teacher_class(request, code)
        try:
            payload = json_object(request)
        except ValueError:
            return JsonResponse({"status": "error", "error": "Invalid JSON"}, status=400)

        if cls.status == ClassStatus.ENDED:
            return JsonResponse({"error": "This class has ended."}, status=409)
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
            cls = LabClass.objects.select_for_update().get(pk=cls.pk)
            if cls.status == ClassStatus.ENDED:
                return JsonResponse({"error": "This class has ended."}, status=409)
            if q_id:
                q = get_object_or_404(
                    ClassQuestion.objects.select_for_update(), lab_class=cls, pk=q_id,
                )
                if q.published_at or cls.status == ClassStatus.ENDED:
                    return JsonResponse(
                        {"error": "Published challenges are kept in class history."}, status=409,
                    )
                if q.definition is not None:
                    return JsonResponse({"error": "Use the practice question builder."}, status=409)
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
                "question": serialize_class_question(q, include_hidden=True),
            }
        )

    @transaction.atomic
    def delete(self, request, code):  # type: ignore[override]
        cls = get_object_or_404(
            LabClass.objects.select_for_update(), code=code, teacher=request.user,
        )
        try:
            payload = json_object(request)
        except ValueError:
            return JsonResponse({"status": "error", "error": "Invalid JSON"}, status=400)
        q_id = payload.get("id")
        if type(q_id) is not int or not 0 < q_id < 2**63:
            return JsonResponse({"status": "error", "error": "Missing id"}, status=400)
        q = get_object_or_404(
            ClassQuestion.objects.select_for_update(), lab_class=cls, pk=q_id,
        )
        if q.published_at:
            return JsonResponse(
                {"error": "Published challenges are kept in class history."}, status=409,
            )
        if q.definition is not None:
            return JsonResponse({"error": "Use the practice question builder."}, status=409)
        q.delete()
        return JsonResponse({"status": "ok"})


class ClassQuestionPublishAPI(TeacherRequiredMixin, View):
    """Teacher API: publish a live question to all students."""

    def post(self, request, code, pk):  # type: ignore[override]
        with transaction.atomic():
            cls = get_object_or_404(
                LabClass.objects.select_for_update(), code=code, teacher=request.user,
            )
            if cls.status != ClassStatus.ACTIVE:
                return JsonResponse({"error": "Start the class before publishing."}, status=409)
            q = get_object_or_404(ClassQuestion.objects.select_for_update(), lab_class=cls, pk=pk)
            if q.definition is not None and q.published_at is None:
                return JsonResponse({"error": "Use the practice question builder."}, status=409)
            pending = publish_challenge(cls, q)

        return JsonResponse(
            {
                "status": "ok",
                "question": student_challenge(q),
                "delivery_pending": pending[0],
            }
        )


class ClassQuestionWithdrawAPI(TeacherRequiredMixin, View):
    """Teacher API: withdraw active live question."""

    def post(self, request, code, pk):  # type: ignore[override]
        pending = [False]
        with transaction.atomic():
            cls = get_object_or_404(
                LabClass.objects.select_for_update(), code=code, teacher=request.user,
            )
            q = get_object_or_404(cls.questions, pk=pk)
            if q.is_published:
                q.is_published = False
                q.save(update_fields=["is_published"])
                cls.challenge_revision += 1
                cls.save(update_fields=["challenge_revision"])
                transaction.on_commit(lambda: deliver_challenge(cls.pk, pending))
        return JsonResponse({"status": "ok", "delivery_pending": pending[0]})


class ClassQuestionResultsAPI(TeacherRequiredMixin, View):
    """Show latest live attempts with code available on demand."""

    def get(self, request, code, pk):
        cls = _teacher_class(request, code)
        question = get_object_or_404(cls.questions, pk=pk)
        live = question.submissions.filter(
            origin=ClassQuestionSubmission.Origin.LIVE, attendance__isnull=False,
        )
        target = request.GET.get("roll", "").strip()
        if target:
            attempts = live.filter(attendance__roll_number=target).select_related("attendance")
            submission = attempts.first()
            if submission is None:
                return JsonResponse({"error": "Submission not found."}, status=404)
            return JsonResponse({
                "status": "ok", **self.row(submission),
                "code": submission.code, "test_results": submission.test_results,
                "history": [self.row(item) for item in attempts.defer("code", "test_results")],
            })
        latest = live.filter(attendance_id=OuterRef("attendance_id")).values("pk")[:1]
        submissions = live.filter(pk=Subquery(latest)).select_related("attendance")
        summary = request.GET.get("summary") == "1"
        if summary:
            submissions = submissions.defer("code", "test_results")
        rows = [self.row(submission) if summary else {
            **self.row(submission), "code": submission.code,
            "test_results": submission.test_results,
        } for submission in submissions]
        return JsonResponse({
            "status": "ok", "question_id": question.pk,
            "total_joined": cls.attendance.filter(left_at__isnull=True).count(),
            "submitted_count": len(rows),
            "correct_count": sum(row["verdict"] == Verdict.CORRECT for row in rows),
            "submissions": rows,
        })

    @staticmethod
    def row(submission):
        return {
            "id": submission.pk, "roll_number": submission.attendance.roll_number,
            "name": submission.attendance.name, "language": submission.language,
            "verdict": submission.verdict, "verdict_label": submission.get_verdict_display(),
            "browser_check": submission.get_browser_check_display(),
            "submitted_at": timezone.localtime(submission.submitted_at).strftime("%H:%M:%S"),
            "review_url": reverse(
                "challenge-review", args=[submission.pk],
                query={"question": submission.question_id},
            ),
        }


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
            return JsonResponse({"active": False, "revision": cls.challenge_revision})

        sub = ClassQuestionSubmission.objects.filter(
            attendance=attendance, question=active_q
        ).first()
        q_data = student_challenge(active_q)
        return JsonResponse(
            {
                "active": True,
                "revision": cls.challenge_revision,
                "question": q_data,
                "submission": {
                    "verdict": sub.verdict if sub.legacy_feedback else Verdict.PENDING,
                    "browser_check": sub.browser_check,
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
        with transaction.atomic():
            cls = get_object_or_404(LabClass.objects.select_for_update(), code=code)
            attendance = _current_student(request, cls)
            if (
                attendance is None or not attendance.is_present
                or cls.status != ClassStatus.ACTIVE
                or BannedRoll.is_banned(cls.batch_id, attendance.roll_number)
            ):
                return JsonResponse({"error": "Forbidden"}, status=403)
            q = get_object_or_404(
                ClassQuestion.objects.select_for_update(), lab_class=cls, pk=pk, is_published=True,
            )
            return record_attempt(request, q, attendance.student, attendance)
