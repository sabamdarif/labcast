# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""
Exam views for teacher question authoring, live monitoring, and student exam taking.
"""

import csv
import json
import re
import uuid
from datetime import timedelta
from typing import Any

from django.contrib import messages
from django.db import transaction
from django.db.models import Count, IntegerField, OuterRef, Prefetch, Q, Subquery
from django.db.models.functions import Coalesce
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.generic import DetailView, View

from accounts.views import TeacherRequiredMixin
from classes.guest import admission_owned, request_limited
from classes.models import Batch
from classes.views import format_away_duration
from security.models import BannedRoll
from security.payloads import csv_text, json_object

from .forms import ExamCreateForm
from .grading import finalize, grader_ready, grading_enabled, queue_grade
from .models import (
    Exam,
    ExamDraft,
    ExamInfraction,
    ExamParticipant,
    ExamQuestion,
    ExamStatus,
    ExamSubmission,
    GradeAttempt,
    GradeStatus,
    InfractionType,
    ParticipantStatus,
    QuestionTestCase,
)

EXAM_SESSION_KEY = "labcast_exam"


FUNCTION_TYPES = {"int", "float", "str", "bool", "list[int]", "list[str]", "list[list[int]]"}
IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,99}")


def valid_case_value(value, field_type):
    if field_type == "str":
        return isinstance(value, str)
    try:
        if isinstance(value, str):
            value = json.loads(value)
    except (ValueError, RecursionError):
        return False
    if field_type.startswith("list["):
        return isinstance(value, list) and len(value) <= 256 and all(
            valid_case_value(item, field_type[5:-1]) for item in value
        )
    if field_type == "int":
        return type(value) is int and -(2**31) <= value < 2**31
    if field_type == "bool":
        return type(value) is bool
    return type(value) in (int, float) and -1e100 <= value <= 1e100


def _teacher_exam(request: HttpRequest, pk: int) -> Exam:
    return get_object_or_404(Exam, pk=pk, teacher=request.user)


def _current_participant(request: HttpRequest, exam: Exam) -> ExamParticipant | None:
    session = request.session.get(EXAM_SESSION_KEY) or {}
    if session.get("exam") != exam.code:
        return None
    participant_id = session.get("participant_id")
    if not participant_id:
        return None
    participant = exam.participants.filter(pk=participant_id).first()
    if (
        participant
        and admission_owned(session, exam, participant.student_id)
        and not BannedRoll.is_banned(exam.batch_id, participant.roll_number)
    ):
        return participant
    return None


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

    def get(self, request, *args, **kwargs):
        exam = self.get_object()
        if exam.status != ExamStatus.DRAFT:
            return redirect("exams:monitor", pk=exam.pk)
        return super().get(request, *args, **kwargs)

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        exam = self.object
        questions = exam.questions.prefetch_related("test_cases").all()
        ctx["questions"] = questions
        ctx["allowed_languages"] = exam.allowed_languages
        ctx["questions_data"] = [
            {
                "id": q.pk,
                "revision": q.revision,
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
        return ctx


class ExamQuestionSaveAPI(TeacherRequiredMixin, View):
    """POST/PUT: save or update question with test cases via JSON."""

    @transaction.atomic
    def post(self, request: HttpRequest, pk: int) -> JsonResponse:
        exam = get_object_or_404(Exam.objects.select_for_update(), pk=pk, teacher=request.user)
        if exam.status != ExamStatus.DRAFT:
            return JsonResponse({"error": "Only drafts can be edited."}, status=400)

        try:
            data = json_object(request)
        except ValueError:
            return JsonResponse({"error": "Invalid JSON payload."}, status=400)

        for key in ("title", "description_markdown", "function_name", "return_type"):
            if key in data and not isinstance(data[key], str):
                return JsonResponse({"error": "Invalid question field."}, status=400)
        q_id = data.get("id")
        if q_id is not None and (type(q_id) is not int or not 0 < q_id < 2**63):
            return JsonResponse({"error": "Invalid question ID."}, status=400)
        client_key = None
        if "client_key" in data and q_id is None:
            try:
                client_key = uuid.UUID(data["client_key"])
            except (ValueError, TypeError, AttributeError):
                return JsonResponse({"error": "Invalid draft question key."}, status=400)
        title = (data.get("title") or "").strip()
        markdown = (data.get("description_markdown") or "").strip()
        function_name = (data.get("function_name") or "solve").strip()
        return_type = (data.get("return_type") or "void").strip()
        takes_input = bool(data.get("takes_input", True))
        parameters = data.get("parameters", []) if takes_input else []
        starter_code = data.get("starter_code", {}) or {}
        test_cases_data = data.get("test_cases", [])

        if (
            not isinstance(parameters, list) or len(parameters) > 12
            or not isinstance(starter_code, dict)
            or not isinstance(test_cases_data, list) or len(test_cases_data) > 20
            or not all(
                isinstance(case, dict)
                and isinstance(case.get("expected_output", ""), str)
                and isinstance(case.get("input_data", ""), str)
                and isinstance(case.get("input_params", {}), dict)
                and len(case.get("expected_output", "")) <= 8192
                and len(case.get("input_data", "")) <= 8192
                for case in test_cases_data
            )
            or len(markdown) > 16000 or len(title) > 255 or len(function_name) > 100
            or not IDENTIFIER.fullmatch(function_name or "")
            or return_type not in (FUNCTION_TYPES | {"void"})
            or not all(
                isinstance(param, dict) and isinstance(param.get("name"), str)
                and IDENTIFIER.fullmatch(param["name"])
                and isinstance(param.get("type"), str) and param["type"] in FUNCTION_TYPES
                for param in parameters
            )
            or not all(
                key in exam.allowed_languages and isinstance(value, str)
                and len(value) <= 64 * 1024 for key, value in starter_code.items()
            )
        ):
            return JsonResponse({"error": "Invalid question or test case."}, status=400)
        if not title:
            return JsonResponse({"error": "Question title is required."}, status=400)

        with transaction.atomic():
            question = None
            if q_id is not None:
                question = get_object_or_404(exam.questions, pk=q_id)
            elif client_key:
                question = ExamQuestion.objects.filter(client_key=client_key).first()
                if question and question.exam_id != exam.pk:
                    return JsonResponse({"error": "This draft key is already in use."}, status=409)
            if question is not None:
                revision = data.get("revision") if q_id else 1
                if revision != question.revision:
                    return JsonResponse(
                        {"error": "This question changed. Reload before editing it."}, status=409
                    )
                question.revision += 1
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
                    client_key=client_key,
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
                    "revision": question.revision,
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

    @transaction.atomic
    def delete(self, request: HttpRequest, pk: int) -> JsonResponse:
        exam = get_object_or_404(Exam.objects.select_for_update(), pk=pk, teacher=request.user)
        if exam.status != ExamStatus.DRAFT:
            return JsonResponse({"error": "Only drafts can be edited."}, status=409)
        try:
            data = json_object(request)
            q_id = data.get("id")
        except ValueError:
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

    @transaction.atomic
    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        exam = get_object_or_404(Exam.objects.select_for_update(), pk=pk, teacher=request.user)
        if exam.status != ExamStatus.DRAFT:
            return redirect("batch-detail", pk=exam.batch_id)
        if not grading_enabled():
            messages.error(request, "Connect the grading server before starting an exam.")
            return redirect("exams:builder", pk=exam.pk)
        questions = exam.questions.prefetch_related("test_cases")
        if not questions.exists():
            messages.error(request, "Add at least one question before publishing.")
            return redirect("exams:builder", pk=exam.pk)

        for q in questions:
            if not q.description_markdown or not any(
                not case.is_hidden for case in q.test_cases.all()
            ):
                messages.error(
                    request,
                    f"Question “{q.title}” needs a prompt and a visible sample case.",
                )
                return redirect("exams:builder", pk=exam.pk)

            if q.function_name != "main":
                if "c" in exam.allowed_languages and q.return_type.startswith("list["):
                    messages.error(request, f"For C, set “{q.title}” to print its array output.")
                    return redirect("exams:builder", pk=exam.pk)
                for case in q.test_cases.all():
                    if not all(
                        isinstance(param, dict)
                        and param.get("type") in FUNCTION_TYPES
                        and param.get("name") in case.input_params
                        and valid_case_value(case.input_params[param["name"]], param["type"])
                        for param in q.parameters
                    ):
                        messages.error(request, f"Check the function inputs for “{q.title}”.")
                        return redirect("exams:builder", pk=exam.pk)
        if not grader_ready():
            messages.error(request, "The grading server is unavailable. Try again later.")
            return redirect("exams:builder", pk=exam.pk)
        exam.publish_and_start()
        messages.success(request, f"Exam “{exam.title}” is now live! PIN: {exam.code}")
        return redirect("exams:monitor", pk=exam.pk)


class ExamDuplicateView(TeacherRequiredMixin, View):
    """Copy an exam and its questions into an editable draft."""

    @transaction.atomic
    def post(self, request, pk):
        source = get_object_or_404(Exam.objects.select_for_update(), pk=pk, teacher=request.user)
        draft = Exam.objects.create(
            teacher=source.teacher, batch=source.batch, title=f"Copy of {source.title}"[:200],
            semester=source.semester, academic_year=source.academic_year,
            description=source.description, allowed_languages=source.allowed_languages,
        )
        for original in source.questions.prefetch_related("test_cases"):
            question = ExamQuestion.objects.create(
                exam=draft, order=original.order, title=original.title,
                description_markdown=original.description_markdown,
                function_name=original.function_name, return_type=original.return_type,
                takes_input=original.takes_input, parameters=original.parameters,
                starter_code=original.starter_code,
            )
            QuestionTestCase.objects.bulk_create([
                QuestionTestCase(
                    question=question, order=case.order, input_params=case.input_params,
                    input_data=case.input_data, expected_output=case.expected_output,
                    is_hidden=case.is_hidden,
                )
                for case in original.test_cases.all()
            ])
        return redirect("exams:builder", pk=draft.pk)


class ExamLockStudentAPI(TeacherRequiredMixin, View):
    """Lock one active participant until a teacher releases the session."""

    @transaction.atomic
    def post(self, request, pk, participant_id):
        exam = get_object_or_404(Exam.objects.select_for_update(), pk=pk, teacher=request.user)
        participant = get_object_or_404(
            exam.participants.select_for_update(), pk=participant_id,
            status=ParticipantStatus.IN_PROGRESS,
        )
        if exam.status != ExamStatus.ACTIVE:
            return JsonResponse({"error": "The exam has ended."}, status=409)
        participant.lock_session("Locked by your teacher.")
        return JsonResponse({"status": "ok", "participant_id": participant.pk})


def _monitor_participants(exam):
    solved = ExamSubmission.objects.filter(
        participant=OuterRef("pk"), verified=True, passed=True,
    ).order_by().values("participant").annotate(total=Count("pk")).values("total")
    flags = ExamInfraction.objects.filter(participant=OuterRef("pk")).order_by().values(
        "participant",
    ).annotate(total=Count("pk")).values("total")
    return exam.participants.annotate(
        solved_count=Coalesce(Subquery(solved, output_field=IntegerField()), 0),
        infraction_count=Coalesce(Subquery(flags, output_field=IntegerField()), 0),
    ).order_by("roll_number")


class ExamMonitorView(TeacherRequiredMixin, DetailView):
    """Live teacher monitoring surface for active and ended exams."""

    template_name = "exams/monitor.html"
    context_object_name = "exam"

    def get_object(self, queryset=None):  # type: ignore[override]
        return _teacher_exam(self.request, self.kwargs["pk"])

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        ctx = super().get_context_data(**kwargs)
        exam = self.object
        participants = list(_monitor_participants(exam))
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
        teacher_code = exam.teacher.private_code if exam.teacher else ""
        if teacher_code and exam.code:
            ctx["join_url"] = self.request.build_absolute_uri(
                reverse("classes:direct-link", kwargs={"passcode": teacher_code, "code": exam.code})
            )
        else:
            ctx["join_url"] = self.request.build_absolute_uri(
                reverse("classes:join", kwargs={"code": exam.code})
            )
        ctx["teacher_passcode"] = teacher_code
        return ctx


class ExamSubmissionsAPI(TeacherRequiredMixin, View):
    """GET: JSON payload of student attendance, solved counts, and infractions for live polling."""

    def get(self, request: HttpRequest, pk: int) -> JsonResponse:
        exam = _teacher_exam(request, pk)
        participants = _monitor_participants(exam)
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

    @transaction.atomic
    def post(self, request: HttpRequest, pk: int, participant_id: int) -> JsonResponse:
        exam = get_object_or_404(Exam.objects.select_for_update(), pk=pk, teacher=request.user)
        participant = get_object_or_404(exam.participants.select_for_update(), pk=participant_id)
        if participant.status != ParticipantStatus.SUBMITTED:
            finalize(participant)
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
                    "verified": sub.verified if sub else False,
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

    @transaction.atomic
    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        exam = get_object_or_404(Exam.objects.select_for_update(), pk=pk, teacher=request.user)
        exam.end()
        for p in exam.participants.select_for_update().filter(
            status=ParticipantStatus.IN_PROGRESS
        ).order_by("pk"):
            finalize(p)
        messages.success(request, f"Exam “{exam.title}” ended.")
        return redirect("exams:monitor", pk=exam.pk)


class ExamDeleteView(TeacherRequiredMixin, View):
    """POST: remove a draft or ended exam."""

    @transaction.atomic
    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        exam = get_object_or_404(Exam.objects.select_for_update(), pk=pk, teacher=request.user)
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
            exam.participants.all()
            .annotate(
                solved_count=Count(
                    "submissions",
                    filter=Q(submissions__passed=True, submissions__verified=True),
                    distinct=True,
                ),
                infraction_count=Count("infractions", distinct=True),
            )
            .order_by("roll_number")
        ):
            writer.writerow(
                [
                    csv_text(p.roll_number),
                    csv_text(p.name),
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
            teacher_code = exam.teacher.private_code if exam.teacher else ""
            passcode_arg = f"&passcode={teacher_code}" if teacher_code else ""
            messages.info(request, "Enter your roll number to join the exam.")
            return redirect(f"/accounts/login/?role=student&code={code}{passcode_arg}")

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


        if participant.status == ParticipantStatus.SUBMITTED:
            submissions = {s.question_id: s for s in participant.submissions.all()}
            drafts = {d.question_id: d for d in participant.drafts.all()}
            attempts = {
                attempt.question_id: attempt for attempt in
                GradeAttempt.objects.filter(participant=participant, samples_only=False)
                .order_by("pk").defer("code", "results")
            }
            questions_data = []
            for q in exam.questions.all():
                sub = submissions.get(q.pk)
                questions_data.append(
                    {
                        "question": q,
                        "submission": sub,
                        "source": drafts.get(q.pk) or sub,
                        "attempt": attempts.get(q.pk),
                    }
                )
            return render(
                request,
                "exams/submitted.html",
                {
                    "exam": exam,
                    "participant": participant,
                    "questions_data": questions_data,
                    "grading_pending": any(
                        attempt.status in (GradeStatus.QUEUED, GradeStatus.RUNNING)
                        for attempt in attempts.values()
                    ),
                },
            )

        questions = exam.questions.prefetch_related(Prefetch(
            "test_cases", queryset=QuestionTestCase.objects.filter(is_hidden=False),
        ))
        submissions = {s.question_id: s for s in participant.submissions.all()}

        drafts = {draft.question_id: draft for draft in participant.drafts.all()}
        questions_list = []
        for q in questions:
            sub = submissions.get(q.pk)
            source = drafts.get(q.pk) or sub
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
                    "verified": sub.verified if sub else False,
                    "submitted_code": source.code if source else "",
                    "submitted_language": source.language if source else "",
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
                "questions_data": questions_list,
                "allowed_languages": exam.allowed_languages,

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
            data = json_object(request, limit=4096)
        except ValueError:
            return JsonResponse({"error": "Invalid JSON."}, status=400)
        event_type = data.get("event_type")
        detail = data.get("detail", "")
        if event_type not in InfractionType.values or not isinstance(detail, str):
            return JsonResponse({"error": "Invalid event."}, status=400)
        detail = detail.strip()[:255]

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
    """Save source and optionally enqueue an authenticated grading attempt."""

    @transaction.atomic
    def post(self, request: HttpRequest, code: str) -> JsonResponse:
        if request_limited(request, "exam-source", 6000):
            return JsonResponse({"error": "Try again shortly."}, status=429)
        exam = get_object_or_404(Exam, code=code)
        participant = _current_participant(request, exam)
        if not participant:
            return JsonResponse({"error": "Unauthorized session."}, status=401)
        participant = exam.participants.select_for_update().get(pk=participant.pk)
        exam.refresh_from_db(fields=["status"])
        if (
            exam.status != ExamStatus.ACTIVE
            or participant.status == ParticipantStatus.SUBMITTED
            or participant.is_locked
        ):
            return JsonResponse({"error": "This attempt is closed or locked."}, status=409)
        try:
            data = json_object(request, limit=80 * 1024)
            action = data.get("action", "submit")
            question_id = data.get("question_id")
            source = data.get("code")
            language = data.get("language")
            if (
                action not in ("draft", "samples", "submit")
                or type(question_id) is not int
                or not isinstance(source, str)
                or len(source.encode("utf-8")) > 64 * 1024
                or not isinstance(language, str)
                or language not in exam.allowed_languages
                or (action != "draft" and not source.strip())
            ):
                raise ValueError
            request_id = uuid.UUID(data["request_id"]) if action != "draft" else None
        except (ValueError, KeyError, TypeError, AttributeError):
            return JsonResponse({"error": "Enter valid code in an allowed language."}, status=400)
        question = get_object_or_404(exam.questions, pk=question_id)
        attempt = None
        changed = True
        if action != "draft":
            if not grading_enabled():
                return JsonResponse({"error": "Grading is unavailable."}, status=503)
            if request_id is not None and not GradeAttempt.objects.filter(
                request_id=request_id,
            ).exists():
                active = GradeAttempt.objects.filter(
                    participant=participant,
                    status__in=(GradeStatus.QUEUED, GradeStatus.RUNNING),
                )
                if active.count() >= 5:
                    return JsonResponse(
                        {"error": "Wait for the queued runs to finish."}, status=429,
                    )
            try:
                attempt, changed = queue_grade(
                    participant, question, language, source,
                    request_id=request_id, samples_only=action == "samples",
                )
            except ValueError as error:
                return JsonResponse({"error": str(error)}, status=409)
        if changed:
            ExamDraft.objects.update_or_create(
                participant=participant, question=question,
                defaults={"language": language, "code": source if source.strip() else ""},
            )
        if attempt:
            return JsonResponse({"id": attempt.pk, "status": attempt.status}, status=202)
        return JsonResponse({"status": "saved"})


class ExamFinishView(View):
    """Turn in the latest saved work, including incomplete answers."""

    @transaction.atomic
    def post(self, request: HttpRequest, code: str) -> HttpResponse:
        exam = get_object_or_404(Exam, code=code)
        participant = _current_participant(request, exam)
        if not participant:
            return redirect(f"/accounts/login/?role=student&code={code}")
        participant = exam.participants.select_for_update().get(pk=participant.pk)
        exam.refresh_from_db(fields=["status"])
        if exam.status == ExamStatus.ACTIVE and not participant.is_locked:
            finalize(participant)
            messages.success(request, "Exam turned in. Grades may still be processing.")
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
        if not _current_participant(request, exam):
            return JsonResponse({"error": "Unauthorized session."}, status=401)
        return JsonResponse({"status": exam.status}, headers={"Cache-Control": "no-store"})


class ExamStudentSessionStatusAPI(View):
    """GET: check current participant lock status and exam progress."""

    def get(self, request: HttpRequest, code: str) -> JsonResponse:
        exam = get_object_or_404(Exam, code=code)
        participant = _current_participant(request, exam)
        if not participant:
            return JsonResponse({"error": "Unauthorized session."}, status=401)


        attempts = GradeAttempt.objects.filter(participant=participant)
        attempt_id = request.GET.get("attempt", "")
        if 0 < len(attempt_id) <= 18 and attempt_id.isascii() and attempt_id.isdigit():
            attempts = attempts.filter(pk=attempt_id)
        else:
            attempts = attempts.none()
        return JsonResponse(
            {
                "is_locked": participant.is_locked,
                "lock_reason": participant.lock_reason,
                "status": participant.status,
                "exam_status": exam.status,
                "attempts": list(attempts.values("id", "status", "passed", "results")),
                "solved_count": participant.submissions.filter(verified=True, passed=True).count(),
            }
        )
