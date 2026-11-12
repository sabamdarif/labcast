# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""
Exam views for teacher question authoring, live monitoring, and student exam taking.
"""

import csv
import json
import uuid
from datetime import timedelta
from typing import Any

from django.contrib import messages
from django.db import transaction
from django.db.models import Count, Q
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.generic import DetailView, View

from accounts.views import TeacherRequiredMixin
from classes.models import Batch
from classes.views import format_away_duration

from .forms import ExamCreateForm
from .models import (
    Exam,
    ExamInfraction,
    ExamParticipant,
    ExamQuestion,
    ExamStatus,
    ExamSubmission,
    InfractionType,
    ParticipantStatus,
    QuestionTestCase,
)

EXAM_SESSION_KEY = "labcast_exam"


def _teacher_exam(request: HttpRequest, pk: int) -> Exam:
    return get_object_or_404(Exam, pk=pk, teacher=request.user)


def _current_participant(request: HttpRequest, exam: Exam) -> ExamParticipant | None:
    session = request.session.get(EXAM_SESSION_KEY) or {}
    if session.get("exam") != exam.code:
        return None
    participant_id = session.get("participant_id")
    if not participant_id:
        return None
    return exam.participants.filter(pk=participant_id).first()


class ExamCreateView(TeacherRequiredMixin, View):
    """POST: create a draft exam inside a batch and open builder."""

    def post(self, request: HttpRequest, batch_pk: int) -> HttpResponse:
        batch = get_object_or_404(Batch, pk=batch_pk, teacher=request.user)
        form = ExamCreateForm(request.POST)
        if not form.is_valid():
            err = (
                str(next(iter(form.errors.values()))[0])
                if form.errors
                else "Select at least one allowed programming language."
            )
            messages.error(request, err)
            return redirect("batch-detail", pk=batch.pk)

        exam = form.save(commit=False)
        exam.teacher = request.user  # type: ignore[assignment]
        exam.batch = batch
        if not exam.semester:
            struct = batch.get_academic_structure()
            exam.semester = struct["current_semester"]
            exam.academic_year = struct["current_year"]
        else:
            exam.academic_year = (exam.semester + 1) // 2
        exam.save()
        return redirect("exams:builder", pk=exam.pk)


class ExamBuilderView(TeacherRequiredMixin, DetailView):
    """Teacher surface to author questions in Markdown and add test cases."""

    template_name = "exams/builder.html"
    context_object_name = "exam"

    def get_object(self, queryset=None):  # type: ignore[override]
        return _teacher_exam(self.request, self.kwargs["pk"])

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        exam = self.object
        questions = exam.questions.prefetch_related("test_cases").all()
        ctx["questions"] = questions
        ctx["allowed_languages"] = exam.allowed_languages
        ctx["allowed_languages_json"] = json.dumps(exam.allowed_languages)
        ctx["questions_json"] = json.dumps(
            [
                {
                    "id": q.pk,
                    "order": q.order,
                    "title": q.title,
                    "description_markdown": q.description_markdown,
                    "function_name": q.function_name,
                    "return_type": q.return_type,
                    "takes_input": q.takes_input,
                    "parameters": q.parameters,
                    "starter_code": q.starter_code,
                    "test_cases": [
                        {
                            "id": tc.pk,
                            "order": tc.order,
                            "input_params": tc.input_params,
                            "input_data": tc.input_data,
                            "expected_output": tc.expected_output,
                            "is_hidden": tc.is_hidden,
                        }
                        for tc in q.test_cases.all()
                    ],
                }
                for q in questions
            ]
        )
        return ctx


class ExamQuestionSaveAPI(TeacherRequiredMixin, View):
    """POST/PUT: save or update question with test cases via JSON."""

    def post(self, request: HttpRequest, pk: int) -> JsonResponse:
        exam = _teacher_exam(request, pk)
        if exam.status == ExamStatus.ENDED:
            return JsonResponse({"error": "Ended exams cannot be edited."}, status=400)

        try:
            data = json.loads(request.body.decode("utf-8"))
        except Exception:
            return JsonResponse({"error": "Invalid JSON payload."}, status=400)

        q_id = data.get("id")
        title = (data.get("title") or "").strip()
        markdown = (data.get("description_markdown") or "").strip()
        function_name = (data.get("function_name") or "solve").strip()
        return_type = (data.get("return_type") or "void").strip()
        takes_input = bool(data.get("takes_input", True))
        parameters = data.get("parameters", []) if takes_input else []
        starter_code = data.get("starter_code", {}) or {}
        test_cases_data = data.get("test_cases", [])

        if not title:
            return JsonResponse({"error": "Question title is required."}, status=400)

        with transaction.atomic():
            if q_id:
                question = get_object_or_404(ExamQuestion, pk=q_id, exam=exam)
                question.title = title
                question.description_markdown = markdown
                question.function_name = function_name
                question.return_type = return_type
                question.takes_input = takes_input
                question.parameters = parameters
                question.starter_code = starter_code
                question.save()
            else:
                next_order = exam.questions.count() + 1
                question = ExamQuestion.objects.create(
                    exam=exam,
                    order=next_order,
                    title=title,
                    description_markdown=markdown,
                    function_name=function_name,
                    return_type=return_type,
                    takes_input=takes_input,
                    parameters=parameters,
                    starter_code=starter_code,
                )

            question.test_cases.all().delete()
            for idx, tc_data in enumerate(test_cases_data, start=1):
                expected = (tc_data.get("expected_output") or "").strip()
                if not expected:
                    continue
                QuestionTestCase.objects.create(
                    question=question,
                    order=idx,
                    input_params=tc_data.get("input_params", {}) if takes_input else {},
                    input_data=tc_data.get("input_data", ""),
                    expected_output=expected,
                    is_hidden=bool(tc_data.get("is_hidden", False)),
                )

        return JsonResponse(
            {
                "status": "ok",
                "question": {
                    "id": question.pk,
                    "order": question.order,
                    "title": question.title,
                    "description_markdown": question.description_markdown,
                    "function_name": question.function_name,
                    "return_type": question.return_type,
                    "takes_input": question.takes_input,
                    "parameters": question.parameters,
                    "starter_code": question.starter_code,
                    "test_cases": [
                        {
                            "id": tc.pk,
                            "order": tc.order,
                            "input_params": tc.input_params,
                            "input_data": tc.input_data,
                            "expected_output": tc.expected_output,
                            "is_hidden": tc.is_hidden,
                        }
                        for tc in question.test_cases.all()
                    ],
                },
            }
        )

    def delete(self, request: HttpRequest, pk: int) -> JsonResponse:
        exam = _teacher_exam(request, pk)
        try:
            data = json.loads(request.body.decode("utf-8"))
            q_id = data.get("id")
        except Exception:
            return JsonResponse({"error": "Invalid request body."}, status=400)

        question = get_object_or_404(ExamQuestion, pk=q_id, exam=exam)
        question.delete()

        for idx, q in enumerate(exam.questions.order_by("order", "id"), start=1):
            if q.order != idx:
                q.order = idx
                q.save(update_fields=["order"])

        return JsonResponse({"status": "ok"})


class ExamPublishView(TeacherRequiredMixin, View):
    """POST: validate questions and publish exam so students can join."""

    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        exam = _teacher_exam(request, pk)
        questions = exam.questions.all()
        if not questions.exists():
            messages.error(request, "Add at least one question before publishing.")
            return redirect("exams:builder", pk=exam.pk)

        for q in questions:
            if not q.test_cases.exists():
                messages.error(
                    request,
                    f"Question “{q.title}” has no test cases. "
                    "Each question must have at least one test case.",
                )
                return redirect("exams:builder", pk=exam.pk)

        exam.publish_and_start()
        messages.success(request, f"Exam “{exam.title}” is now live! PIN: {exam.code}")
        return redirect("exams:monitor", pk=exam.pk)


class ExamMonitorView(TeacherRequiredMixin, DetailView):
    """Live teacher monitoring surface for active and ended exams."""

    template_name = "exams/monitor.html"
    context_object_name = "exam"

    def get_object(self, queryset=None):  # type: ignore[override]
        return _teacher_exam(self.request, self.kwargs["pk"])

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        exam = self.object
        participants = list(
            exam.participants.select_related("student")
            .prefetch_related("submissions__question", "infractions")
            .annotate(
                solved_count=Count(
                    "submissions", filter=Q(submissions__passed=True), distinct=True
                ),
                infraction_count=Count("infractions", distinct=True),
            )
            .order_by("roll_number")
        )
        now = timezone.now()
        for p in participants:
            is_left = p.left_at is not None and p.status != ParticipantStatus.SUBMITTED
            away_sec = p.total_away_seconds
            if is_left and p.left_at is not None:
                away_sec += max(int((now - p.left_at).total_seconds()), 0)
            setattr(p, "is_left", is_left)
            setattr(p, "away_display", format_away_duration(away_sec) if away_sec > 0 else "")
        total_questions = exam.questions.count()
        ctx["total_questions"] = total_questions
        ctx["participants"] = participants
        ctx["joined_count"] = len(participants)
        ctx["submitted_count"] = sum(
            1 for p in participants if p.status == ParticipantStatus.SUBMITTED
        )
        ctx["total_roster"] = exam.batch.students.count()
        ctx["join_url"] = self.request.build_absolute_uri(
            reverse("classes:join", kwargs={"code": exam.code})
        )
        return ctx


class ExamSubmissionsAPI(TeacherRequiredMixin, View):
    """GET: JSON payload of student attendance, solved counts, and infractions for live polling."""

    def get(self, request: HttpRequest, pk: int) -> JsonResponse:
        exam = _teacher_exam(request, pk)
        participants = (
            exam.participants.select_related("student")
            .prefetch_related("submissions", "infractions")
            .annotate(
                solved_count=Count(
                    "submissions", filter=Q(submissions__passed=True), distinct=True
                ),
                infraction_count=Count("infractions", distinct=True),
            )
            .order_by("roll_number")
        )
        total_questions = exam.questions.count()
        now = timezone.now()
        rows = []
        for p in participants:
            is_left = p.left_at is not None and p.status != ParticipantStatus.SUBMITTED
            away_sec = p.total_away_seconds
            if is_left and p.left_at is not None:
                away_sec += max(int((now - p.left_at).total_seconds()), 0)
            away_display = format_away_duration(away_sec) if away_sec > 0 else ""
            rows.append(
                {
                    "id": p.pk,
                    "roll_number": p.roll_number,
                    "name": p.name,
                    "status": p.status,
                    "status_display": p.get_status_display(),
                    "is_locked": p.is_locked,
                    "lock_reason": p.lock_reason,
                    "is_left": is_left,
                    "total_away_seconds": away_sec,
                    "away_display": away_display,
                    "joined_at": p.joined_at.strftime("%H:%M"),
                    "submitted_at": p.submitted_at.strftime("%H:%M") if p.submitted_at else "-",
                    "solved_count": getattr(p, "solved_count", 0),
                    "total_questions": total_questions,
                    "infraction_count": getattr(p, "infraction_count", 0),
                }
            )
        return JsonResponse(
            {
                "joined_count": len(rows),
                "submitted_count": sum(
                    1 for p in participants if p.status == ParticipantStatus.SUBMITTED
                ),
                "participants": rows,
            }
        )


class ExamStudentInfractionsAPI(TeacherRequiredMixin, View):
    """GET: JSON payload of one student's recorded infractions for teacher review."""

    def get(self, request: HttpRequest, pk: int, participant_id: int) -> JsonResponse:
        exam = _teacher_exam(request, pk)
        participant = get_object_or_404(exam.participants, pk=participant_id)
        infractions = [
            {
                "id": inf.pk,
                "event_type": inf.event_type,
                "detail": inf.detail,
                "created_at": inf.created_at.strftime("%H:%M:%S"),
            }
            for inf in participant.infractions.all()
        ]
        return JsonResponse(
            {
                "roll_number": participant.roll_number,
                "name": participant.name,
                "is_locked": participant.is_locked,
                "lock_reason": participant.lock_reason,
                "infraction_count": len(infractions),
                "infractions": infractions,
            }
        )


class ExamUnlockStudentAPI(TeacherRequiredMixin, View):
    """POST: teacher unlocks a locked student session allowing them to resume."""

    def post(self, request: HttpRequest, pk: int, participant_id: int) -> JsonResponse:
        exam = _teacher_exam(request, pk)
        participant = get_object_or_404(exam.participants, pk=participant_id)
        participant.unlock_session()
        return JsonResponse(
            {
                "status": "ok",
                "is_locked": participant.is_locked,
                "participant_id": participant.pk,
            }
        )


class ExamForceSubmitStudentAPI(TeacherRequiredMixin, View):
    """POST: teacher force-submits a student exam, auto-submitting attempted and blank questions."""

    def post(self, request: HttpRequest, pk: int, participant_id: int) -> JsonResponse:
        exam = _teacher_exam(request, pk)
        participant = get_object_or_404(exam.participants, pk=participant_id)
        if participant.status != ParticipantStatus.SUBMITTED:
            participant.auto_submit_all()
        return JsonResponse(
            {
                "status": "ok",
                "participant_status": participant.status,
                "participant_id": participant.pk,
            }
        )


class ExamStudentSubmissionDetailAPI(TeacherRequiredMixin, View):
    """GET: JSON payload of one student's code and test case outputs for review."""

    def get(self, request: HttpRequest, pk: int, participant_id: int) -> JsonResponse:
        exam = _teacher_exam(request, pk)
        participant = get_object_or_404(exam.participants, pk=participant_id)
        submissions = {s.question_id: s for s in participant.submissions.all()}

        questions_detail = []
        for q in exam.questions.order_by("order", "id"):
            sub = submissions.get(q.pk)
            questions_detail.append(
                {
                    "question_id": q.pk,
                    "order": q.order,
                    "title": q.title,
                    "passed": sub.passed if sub else False,
                    "language": sub.language if sub else "-",
                    "code": sub.code if sub else "",
                    "test_results": sub.test_results if sub else [],
                    "submitted_at": sub.submitted_at.strftime("%H:%M:%S") if sub else "-",
                }
            )

        return JsonResponse(
            {
                "roll_number": participant.roll_number,
                "name": participant.name,
                "status": participant.status,
                "questions": questions_detail,
            }
        )


class ExamEndView(TeacherRequiredMixin, View):
    """POST: conclude an active exam and auto-submit any in-progress participants."""

    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        exam = _teacher_exam(request, pk)
        exam.end()
        for p in exam.participants.filter(status=ParticipantStatus.IN_PROGRESS):
            p.auto_submit_all()
        messages.success(request, f"Exam “{exam.title}” ended.")
        return redirect("exams:monitor", pk=exam.pk)


class ExamDeleteView(TeacherRequiredMixin, View):
    """POST: remove a draft or ended exam."""

    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        exam = _teacher_exam(request, pk)
        batch = exam.batch
        if exam.status != ExamStatus.ACTIVE:
            exam.delete()
            messages.success(request, "Exam deleted.")
        return redirect("batch-detail", pk=batch.pk)


class ExamExportCSVView(TeacherRequiredMixin, View):
    """GET: download CSV report of all student results."""

    def get(self, request: HttpRequest, pk: int) -> HttpResponse:
        exam = _teacher_exam(request, pk)
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = f'attachment; filename="exam_{exam.code}_results.csv"'

        writer = csv.writer(response)
        writer.writerow(
            [
                "Roll Number",
                "Student Name",
                "Status",
                "Questions Solved",
                "Total Questions",
                "Flags",
                "Away Time",
                "Joined At",
                "Submitted At",
            ]
        )

        total_q = exam.questions.count()
        for p in (
            exam.participants.prefetch_related("submissions", "infractions")
            .annotate(
                solved_count=Count(
                    "submissions", filter=Q(submissions__passed=True), distinct=True
                ),
                infraction_count=Count("infractions", distinct=True),
            )
            .order_by("roll_number")
        ):
            writer.writerow(
                [
                    p.roll_number,
                    p.name,
                    p.get_status_display(),
                    getattr(p, "solved_count", 0),
                    total_q,
                    getattr(p, "infraction_count", 0),
                    (
                        format_away_duration(p.total_away_seconds)
                        if p.total_away_seconds > 0
                        else "0s"
                    ),
                    p.joined_at.strftime("%Y-%m-%d %H:%M:%S"),
                    p.submitted_at.strftime("%Y-%m-%d %H:%M:%S")
                    if p.submitted_at
                    else "Not Submitted",
                ]
            )
        return response


class ExamWorkspaceView(View):
    """Student exam taking workspace."""

    template_name = "exams/workspace.html"

    def get(self, request: HttpRequest, code: str) -> HttpResponse:
        exam = get_object_or_404(Exam, code=code)
        participant = _current_participant(request, exam)

        if not participant:
            messages.info(request, "Enter your roll number to access the exam.")
            return redirect(f"/accounts/login/?role=student&code={code}")

        session = request.session.get(EXAM_SESSION_KEY) or {}
        join_token = session.get("join_token")
        if not join_token:
            join_token = uuid.uuid4().hex
            session["join_token"] = join_token
            request.session[EXAM_SESSION_KEY] = session

        if participant.left_at is not None:
            participant.mark_rejoined()

        if exam.status == ExamStatus.DRAFT:
            return render(
                request,
                "exams/waiting.html",
                {"exam": exam, "participant": participant},
            )

        if exam.status == ExamStatus.ENDED and participant.status != ParticipantStatus.SUBMITTED:
            participant.auto_submit_all()

        if participant.status == ParticipantStatus.SUBMITTED:
            submissions = {s.question_id: s for s in participant.submissions.all()}
            questions_data = []
            for q in exam.questions.all():
                sub = submissions.get(q.pk)
                questions_data.append(
                    {
                        "question": q,
                        "submission": sub,
                    }
                )
            return render(
                request,
                "exams/submitted.html",
                {
                    "exam": exam,
                    "participant": participant,
                    "questions_data": questions_data,
                },
            )

        questions = exam.questions.prefetch_related("test_cases").all()
        submissions = {s.question_id: s for s in participant.submissions.all()}

        questions_list = []
        for q in questions:
            sub = submissions.get(q.pk)
            questions_list.append(
                {
                    "id": q.pk,
                    "order": q.order,
                    "title": q.title,
                    "description_markdown": q.description_markdown,
                    "function_name": q.function_name,
                    "return_type": q.return_type,
                    "takes_input": q.takes_input,
                    "parameters": q.parameters,
                    "starter_code": q.starter_code,
                    "passed": sub.passed if sub else False,
                    "submitted_code": sub.code if sub else "",
                    "submitted_language": sub.language if sub else "",
                    "test_cases": [
                        {
                            "id": tc.pk,
                            "order": tc.order,
                            "input_params": tc.input_params,
                            "input_data": tc.input_data,
                            "expected_output": tc.expected_output,
                            "is_hidden": tc.is_hidden,
                        }
                        for tc in q.test_cases.all()
                    ],
                }
            )

        infraction_count = participant.infractions.count()
        return render(
            request,
            self.template_name,
            {
                "exam": exam,
                "participant": participant,
                "questions": questions,
                "questions_json": json.dumps(questions_list),
                "allowed_languages": exam.allowed_languages,
                "allowed_languages_json": json.dumps(exam.allowed_languages),
                "has_infractions": infraction_count > 0,
                "infraction_count": infraction_count,
                "is_locked": participant.is_locked,
                "lock_reason": participant.lock_reason,
                "join_token": join_token,
            },
        )


class ExamInfractionLogAPI(View):
    """POST: record student anti-cheat infractions with client-flood throttling."""

    def post(self, request: HttpRequest, code: str) -> JsonResponse:
        exam = get_object_or_404(Exam, code=code)
        if exam.status != ExamStatus.ACTIVE:
            return JsonResponse({"error": "Exam is not active."}, status=400)

        participant = _current_participant(request, exam)
        if not participant:
            return JsonResponse({"error": "Unauthorized session."}, status=401)

        if participant.status == ParticipantStatus.SUBMITTED:
            return JsonResponse({"error": "Exam already submitted."}, status=400)

        try:
            data = json.loads(request.body.decode("utf-8"))
        except Exception:
            return JsonResponse({"error": "Invalid JSON."}, status=400)

        event_type = (data.get("event_type") or "").strip()
        detail = (data.get("detail") or "").strip()[:255]

        if not event_type:
            return JsonResponse({"error": "Event type is required."}, status=400)

        if event_type not in InfractionType.values:
            return JsonResponse({"error": "Invalid event type."}, status=400)

        if event_type in [
            InfractionType.FULLSCREEN_EXIT,
            InfractionType.TAB_SWITCH,
            InfractionType.FOCUS_LOST,
        ]:
            participant.lock_session(detail or event_type)

        drafts = data.get("drafts")
        if isinstance(drafts, dict):
            for q in exam.questions.all():
                q_draft = drafts.get(str(q.pk)) or drafts.get(q.pk)
                if isinstance(q_draft, dict):
                    code_str = q_draft.get("code", "")
                    lang_str = q_draft.get("language") or "python"
                    if code_str:
                        ExamSubmission.objects.update_or_create(
                            participant=participant,
                            question=q,
                            defaults={
                                "code": code_str,
                                "language": lang_str,
                            },
                        )

        global_threshold = timezone.now() - timedelta(seconds=1)
        if participant.infractions.filter(created_at__gte=global_threshold).exists():
            return JsonResponse(
                {
                    "status": "ok",
                    "infraction_count": participant.infractions.count(),
                    "is_locked": participant.is_locked,
                    "lock_reason": participant.lock_reason,
                }
            )

        recent_threshold = timezone.now() - timedelta(seconds=3)
        if not participant.infractions.filter(
            event_type=event_type, created_at__gte=recent_threshold
        ).exists():
            ExamInfraction.objects.create(
                participant=participant,
                event_type=event_type,
                detail=detail,
            )

        return JsonResponse(
            {
                "status": "ok",
                "infraction_count": participant.infractions.count(),
                "is_locked": participant.is_locked,
                "lock_reason": participant.lock_reason,
            }
        )


class ExamSubmitQuestionAPI(View):
    """POST: record test case pass status and submitted code for a question."""

    def post(self, request: HttpRequest, code: str) -> JsonResponse:
        exam = get_object_or_404(Exam, code=code)
        if exam.status != ExamStatus.ACTIVE:
            return JsonResponse({"error": "Exam is not active."}, status=400)

        participant = _current_participant(request, exam)
        if not participant:
            return JsonResponse({"error": "Unauthorized session."}, status=401)

        if participant.status == ParticipantStatus.SUBMITTED:
            return JsonResponse({"error": "Exam already submitted."}, status=400)

        if participant.is_locked:
            return JsonResponse(
                {"error": "Exam session is locked. Await teacher approval."},
                status=403,
            )

        try:
            data = json.loads(request.body.decode("utf-8"))
        except Exception:
            return JsonResponse({"error": "Invalid JSON."}, status=400)

        q_id = data.get("question_id")
        code_text = data.get("code", "")
        language = data.get("language", "")
        passed = bool(data.get("passed", False))
        test_results = data.get("test_results", [])

        question = get_object_or_404(ExamQuestion, pk=q_id, exam=exam)

        submission, _ = ExamSubmission.objects.update_or_create(
            participant=participant,
            question=question,
            defaults={
                "code": code_text,
                "language": language,
                "passed": passed,
                "test_results": test_results,
            },
        )

        all_questions = exam.questions.count()
        solved_count = participant.submissions.filter(passed=True).count()

        return JsonResponse(
            {
                "status": "ok",
                "passed": submission.passed,
                "solved_count": solved_count,
                "total_questions": all_questions,
                "all_passed": solved_count == all_questions,
            }
        )


class ExamFinishView(View):
    """POST: mark student exam as completed."""

    def post(self, request: HttpRequest, code: str) -> HttpResponse:
        exam = get_object_or_404(Exam, code=code)
        participant = _current_participant(request, exam)
        if not participant:
            return redirect(f"/accounts/login/?role=student&code={code}")

        total_questions = exam.questions.count()
        solved_count = participant.submissions.filter(passed=True).count()
        if solved_count < total_questions:
            messages.error(
                request,
                f"You have only passed {solved_count} of {total_questions} questions. "
                "All test cases must pass before submitting.",
            )
            return redirect("exams:workspace", code=code)

        participant.mark_submitted()
        messages.success(request, "Exam submitted successfully!")
        return redirect("exams:workspace", code=code)


class ExamLeaveView(View):
    """POST: leave the exam session."""

    def post(self, request: HttpRequest, code: str) -> HttpResponse:
        session = request.session.get(EXAM_SESSION_KEY) or {}
        if session.get("exam") == code:
            exam = Exam.objects.filter(code=code).first()
            if exam:
                participant = _current_participant(request, exam)
                if (
                    participant
                    and participant.left_at is None
                    and participant.status != ParticipantStatus.SUBMITTED
                ):
                    participant.mark_left()
            del request.session[EXAM_SESSION_KEY]
        return redirect("accounts:login")


class ExamBeaconLeaveView(View):
    """POST beacon sent via navigator.sendBeacon when student leaves exam workspace."""

    def post(self, request: HttpRequest, code: str) -> HttpResponse:
        exam = Exam.objects.filter(code=code).first()
        if not exam or exam.status == ExamStatus.ENDED:
            return HttpResponse(status=204)
        session = request.session.get(EXAM_SESSION_KEY) or {}
        if session.get("exam") != exam.code:
            return HttpResponse(status=204)
        token = request.POST.get("join_token") or request.headers.get("X-Join-Token")
        if not token or token != session.get("join_token"):
            return HttpResponse(status=204)
        participant = _current_participant(request, exam)
        if (
            participant
            and participant.left_at is None
            and participant.status != ParticipantStatus.SUBMITTED
        ):
            participant.mark_left()
        return HttpResponse(status=204)


class ExamStatusAPI(View):
    """GET: JSON exam status for waiting room polling."""

    def get(self, request: HttpRequest, code: str) -> JsonResponse:
        exam = get_object_or_404(Exam, code=code)
        return JsonResponse({"status": exam.status, "title": exam.title})


class ExamStudentSessionStatusAPI(View):
    """GET: check current participant lock status and exam progress."""

    def get(self, request: HttpRequest, code: str) -> JsonResponse:
        exam = get_object_or_404(Exam, code=code)
        participant = _current_participant(request, exam)
        if not participant:
            return JsonResponse({"error": "Unauthorized session."}, status=401)

        if exam.status == ExamStatus.ENDED and participant.status != ParticipantStatus.SUBMITTED:
            participant.auto_submit_all()

        return JsonResponse(
            {
                "is_locked": participant.is_locked,
                "lock_reason": participant.lock_reason,
                "status": participant.status,
                "exam_status": exam.status,
            }
        )
