# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Student dashboards, class history, and after-class practice."""

from collections import Counter
from datetime import timedelta

from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Exists, Min, OuterRef, Q, Subquery
from django.http import HttpResponse, HttpResponseNotAllowed, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.cache import never_cache

from accounts.student_auth import current_account, student_login_redirect, student_memberships
from attendance.models import Attendance
from exams.models import Exam, ExamParticipant, ExamQuestion, ExamStatus, ParticipantStatus
from security.models import BannedRoll

from .admission import room_membership
from .challenges import LANGUAGES, student_challenge
from .feedback import Verdict
from .models import ClassQuestionSubmission, ClassStatus, LabClass
from .reviews import Origin, class_result_marks, exam_marks_rows, marks, visible_class_feedback
from .submissions import record_attempt


def _available_memberships(request):
    return student_memberships(request).filter(~Exists(BannedRoll.objects.filter(
        batch_id=OuterRef("batch_id"), roll_number=OuterRef("roll_number"),
    )))


def _heatmap(memberships):
    today = timezone.localdate()
    year_ago = today.replace(year=today.year - 1, day=28) if (
        today.month == 2 and today.day == 29
    ) else today.replace(year=today.year - 1)
    start = year_ago + timedelta(days=1)
    solved = visible_class_feedback(ClassQuestionSubmission.objects.filter(
        student__in=memberships, verdict=Verdict.CORRECT,
    )).filter(feedback_visible=True).order_by().values("question_id").annotate(
        first=Min("submitted_at"),
    )
    counts = Counter(timezone.localdate(row["first"]) for row in solved)
    days = []
    months = []
    last_label_week = -3
    for offset in range((today - start).days + 1):
        day = start + timedelta(days=offset)
        count = counts[day]
        if offset == 0 or day.day == 1:
            week = (start.weekday() + offset) // 7 + 1
            if week - last_label_week > 2:
                last_label_week = week
                months.append({"week": week, "date": day})
        days.append({"day": day, "count": count, "level": min(count, 4)})
    return {
        "days": days, "months": months, "leading_days": range(start.weekday()),
        "total": sum(day["count"] for day in days),
    }


@method_decorator(never_cache, name="dispatch")
class StudentDashboardView(View):
    """Show eligible rooms, attendance history, and confirmed daily solves."""

    def get(self, request):
        if not current_account(request):
            return student_login_redirect(request)
        memberships = _available_memberships(request).select_related("batch", "account")
        batches = memberships.values("batch_id")
        rooms = LabClass.objects.filter(batch_id__in=batches).select_related("batch")
        enrolled = LabClass.enrolled_students.through.objects.filter(
            labclass_id=OuterRef("pk"), batchstudent__in=memberships,
        )
        attended = Attendance.objects.filter(lab_class_id=OuterRef("pk"), student__in=memberships)
        past = (
            rooms.filter(status=ClassStatus.ENDED)
            .annotate(attended=Exists(attended), enrolled=Exists(enrolled))
            .filter(Q(roster_recorded=False) | Q(attended=True) | Q(enrolled=True))
            .order_by("-started_at", "-pk")
        )
        attendance_filter = request.GET.get("attendance", "all")
        if attendance_filter == "attended":
            past = past.filter(attended=True)
        elif attendance_filter == "missed":
            past = past.filter(attended=False, enrolled=True)
        else:
            attendance_filter = "all"
        history = "exams" if request.GET.get("history") == "exams" else "classes"
        exam_rows = []
        if history == "exams":
            totals = ExamQuestion.objects.filter(exam_id=OuterRef("exam_id")).order_by().values(
                "exam_id",
            ).annotate(total=Count("pk")).values("total")
            participants = exam_marks_rows(ExamParticipant.objects.filter(
                student__in=memberships, exam__status=ExamStatus.ENDED,
                status=ParticipantStatus.SUBMITTED,
            )).select_related("exam").annotate(total=Subquery(totals)).order_by(
                "-exam__started_at", "-exam_id",
            )
            page = Paginator(participants, 25).get_page(request.GET.get("page"))
            exam_rows = [
                (item.exam, marks(item.answered, item.pending, item.correct, item.total,
                                  visible=item.review_published))
                for item in page
            ]
        else:
            page = Paginator(past, 25).get_page(request.GET.get("page"))
        history_context = {
            "past": page, "history": history, "exam_rows": exam_rows,
            "attendance_filter": attendance_filter,
        }
        if request.headers.get("X-History-Partial") == "1":
            return render(request, "students/_history_section.html", history_context)
        return render(request, "students/dashboard.html", {
            "student_profile": memberships.first(),
            "active_classes": rooms.filter(status=ClassStatus.ACTIVE),
            "active_exams": Exam.objects.filter(
                batch_id__in=batches, status=ExamStatus.ACTIVE,
            ).select_related("batch"),
            **history_context,
            "heatmap": _heatmap(memberships),
        })


@method_decorator(never_cache, name="dispatch")
class StudentClassHistoryView(View):
    """Show published challenges or open one in the existing practice workspace."""

    def get(self, request, code, question_id=None):
        if not current_account(request):
            return student_login_redirect(request)
        room = get_object_or_404(LabClass, code=code, status=ClassStatus.ENDED)
        student = room_membership(request, room)
        if student is None:
            return HttpResponse(status=403)
        attended = room.attendance.filter(student=student).exists()
        enrolled = room.enrolled_students.filter(pk=student.pk).exists()
        if room.roster_recorded and not (attended or enrolled):
            return HttpResponse(status=403)
        questions = room.questions.filter(published_at__isnull=False)
        attempts = ClassQuestionSubmission.objects.filter(
            question__lab_class=room, student=student,
        )
        if question_id is not None:
            question = get_object_or_404(questions, pk=question_id)
            previous = attempts.filter(question=question).first()
            data = {**student_challenge(question)}
            data["submit_url"] = reverse("students:practice-submit", args=[code, question_id])
            if previous:
                data["submitted_code"] = previous.code
                data["submitted_language"] = previous.language
                data["browser_check"] = previous.browser_check
                data["has_submitted"] = True
            response = render(request, "classes/join.html", {
                "state": "joined", "practice": True, "lab_class": room,
                "student_profile": student, "active_question_data": data,
                "allowed_languages": LANGUAGES,
            })
            response["Cross-Origin-Opener-Policy"] = "same-origin"
            response["Cross-Origin-Embedder-Policy"] = "require-corp"
            return response
        question_ids = set(questions.values_list("pk", flat=True))
        attempted_ids = set()
        solved_ids = set()
        origins = set()
        for attempt in visible_class_feedback(
            attempts.filter(question_id__in=question_ids)
        ).only("question_id", "origin", "verdict", "legacy_feedback", "code"):
            attempted_ids.add(attempt.question_id)
            if attempt.code:
                origins.add(attempt.origin)
            if getattr(attempt, "feedback_visible", False) and attempt.verdict == Verdict.CORRECT:
                solved_ids.add(attempt.question_id)
        if not question_ids:
            result_cards = []
        elif not origins:
            result_cards = [{"origin": Origin.LIVE, "label": "", "marks": "Not submitted"}]
        else:
            ordered = [origin for origin in (Origin.LIVE, Origin.AFTER_CLASS) if origin in origins]
            labeled = len(ordered) > 1
            result_cards = [
                {
                    "origin": origin,
                    "label": Origin(origin).label if labeled else "",
                    "marks": class_result_marks(room, student, origin),
                }
                for origin in ordered
            ]
        assigned = len(question_ids)
        attempted = len(attempted_ids)
        return render(request, "students/class_history.html", {
            "student_profile": student, "lab_class": room, "result_cards": result_cards,
            "attendance": "Attended" if attended else "Missed" if enrolled else "Unknown",
            "assigned": assigned, "attempted": attempted, "unanswered": assigned - attempted,
            "solved": len(solved_ids),
        })

    @transaction.atomic
    def post(self, request, code, question_id=None):
        if question_id is None:
            return HttpResponseNotAllowed(["GET"])
        room = get_object_or_404(
            LabClass.objects.select_for_update(), code=code, status=ClassStatus.ENDED,
        )
        student = room_membership(request, room)
        if student is None or (
            room.roster_recorded and not room.enrolled_students.filter(pk=student.pk).exists()
            and not room.attendance.filter(student=student).exists()
        ):
            return JsonResponse({"error": "This challenge is unavailable."}, status=403)
        question = get_object_or_404(room.questions, pk=question_id, published_at__isnull=False)
        return record_attempt(request, question, student)
