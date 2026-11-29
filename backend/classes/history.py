# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Student dashboards and after-class practice and review."""

from collections import Counter, defaultdict
from datetime import timedelta

from django.core.paginator import Paginator
from django.db.models import Exists, Min, OuterRef, Q
from django.http import HttpResponse, HttpResponseNotAllowed, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.cache import never_cache

from accounts.student_auth import current_account, student_login_redirect, student_memberships
from accounts.views import TeacherRequiredMixin
from attendance.models import Attendance
from config.room_events import event_channel, notify
from exams.models import Exam, ExamStatus
from security.models import BannedRoll

from .admission import room_membership
from .challenges import LANGUAGES, student_challenge
from .feedback import Verdict
from .models import ClassQuestionSubmission, ClassStatus, LabClass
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
    solved = ClassQuestionSubmission.objects.filter(
        student__in=memberships, verdict=Verdict.CORRECT,
    ).order_by().values("question_id").annotate(first=Min("submitted_at"))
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
        return render(request, "students/dashboard.html", {
            "student_profile": memberships.first(),
            "active_classes": rooms.filter(status=ClassStatus.ACTIVE),
            "active_exams": Exam.objects.filter(
                batch_id__in=batches, status=ExamStatus.ACTIVE,
            ).select_related("batch"),
            "past": Paginator(past, 25).get_page(request.GET.get("page")),
            "attendance_filter": attendance_filter, "heatmap": _heatmap(memberships),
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
        grouped = defaultdict(list)
        for attempt in attempts.defer("test_results"):
            grouped[attempt.question_id].append(attempt)
        rows = [(question, grouped[question.pk]) for question in questions]
        attempted = sum(bool(items) for _, items in rows)
        return render(request, "students/class_history.html", {
            "student_profile": student, "lab_class": room, "rows": rows,
            "attendance": "Attended" if attended else "Missed" if enrolled else "Unknown",
            "attempted": attempted, "unanswered": len(rows) - attempted,
            "solved": sum(any(item.verdict == Verdict.CORRECT for item in items)
                          for _, items in rows),
        })

    def post(self, request, code, question_id=None):
        if question_id is None:
            return HttpResponseNotAllowed(["GET"])
        room = get_object_or_404(LabClass, code=code, status=ClassStatus.ENDED)
        student = room_membership(request, room)
        if student is None or (
            room.roster_recorded and not room.enrolled_students.filter(pk=student.pk).exists()
            and not room.attendance.filter(student=student).exists()
        ):
            return JsonResponse({"error": "This challenge is unavailable."}, status=403)
        question = get_object_or_404(room.questions, pk=question_id, published_at__isnull=False)
        return record_attempt(request, question, student)


class AfterClassSubmissionsView(TeacherRequiredMixin, View):
    """List a teacher's after-class submissions and their review status."""

    def get(self, request, class_id=None):
        room = get_object_or_404(LabClass, pk=class_id, teacher=request.user) if class_id else None
        origin = (
            ClassQuestionSubmission.Origin.LIVE if room
            else ClassQuestionSubmission.Origin.AFTER_CLASS
        )
        submissions = ClassQuestionSubmission.objects.filter(
            question__lab_class__teacher=request.user, origin=origin,
        ).select_related(
            "student", "attendance", "question__lab_class",
        ).defer("code", "test_results")
        classes = LabClass.objects.filter(teacher=request.user, status=ClassStatus.ENDED)
        batch = request.GET.get("batch", "")
        class_filter = request.GET.get("class", "")
        verdict = request.GET.get("verdict", "")
        if room:
            submissions = submissions.filter(question__lab_class=room)
        elif batch.isascii() and batch.isdigit() and len(batch) <= 18:
            classes = classes.filter(batch_id=batch)
            submissions = submissions.filter(question__lab_class__batch_id=batch)
        if (
            not room and class_filter.isascii() and class_filter.isdigit()
            and len(class_filter) <= 18
        ):
            submissions = submissions.filter(question__lab_class_id=class_filter)
        if verdict in Verdict.values:
            submissions = submissions.filter(verdict=verdict)
        return render(request, "dashboard/after_class.html", {
            "live_class": room, "batches": request.user.batches.all(), "classes": classes,
            "verdicts": Verdict.choices, "submissions": Paginator(submissions, 30).get_page(
                request.GET.get("page"),
            ),
            "batch_filter": batch, "class_filter": class_filter, "verdict_filter": verdict,
        })


class ChallengeReviewView(TeacherRequiredMixin, View):
    """Read or mark one exact attempt from a class owned by the teacher."""

    def get(self, request, pk):
        submission = get_object_or_404(
            ClassQuestionSubmission.objects.select_related(
                "question__lab_class", "student", "attendance",
            ),
            pk=pk, question__lab_class__teacher=request.user,
        )
        return render(request, "dashboard/challenge_review.html", {
            "submission": submission, "student_record": submission.student or submission.attendance,
        })

    def post(self, request, pk):
        verdict = request.POST.get("verdict")
        if verdict not in (Verdict.CORRECT, Verdict.INCORRECT):
            return JsonResponse({"error": "Choose Correct or Incorrect."}, status=400)
        submission = get_object_or_404(
            ClassQuestionSubmission.objects.select_related("question"),
            pk=pk, question__lab_class__teacher=request.user,
        )
        if submission.verdict != verdict:
            submission.verdict = verdict
            submission.save(update_fields=["verdict"])
            if submission.attendance_id:
                notify(event_channel("class", submission.question.lab_class_id, "teacher"))
        if request.headers.get("Accept") == "application/json":
            return JsonResponse({"verdict": verdict, "verdict_label": Verdict(verdict).label})
        return redirect("challenge-review", pk=pk)
