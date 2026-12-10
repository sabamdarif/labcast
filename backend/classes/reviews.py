# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Group submissions and authorize teacher reviews and student results."""

from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Exists, F, Max, OuterRef, Q, Subquery
from django.db.models.functions import Coalesce
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.crypto import salted_hmac
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.cache import never_cache

from accounts.student_auth import current_account, student_login_redirect
from accounts.views import TeacherRequiredMixin
from config.room_events import event_channel, notify
from exams.contracts import bounded_string, validate
from exams.models import Exam, ExamStatus, ParticipantStatus

from .admission import room_membership
from .challenges import LANGUAGES, practice_languages
from .feedback import Verdict
from .models import ClassQuestionSubmission, ClassStatus, ClassSubmissionReview, LabClass

Origin = ClassQuestionSubmission.Origin


def class_attempts():
    return ClassQuestionSubmission.objects.annotate(
        student_key=Coalesce("student_id", "attendance__student_id", -F("attendance_id")),
    ).exclude(student_key__isnull=True).exclude(code="")


def latest_class_attempts(attempts):
    latest = class_attempts().filter(
        question_id=OuterRef("question_id"), student_key=OuterRef("student_key"),
        origin=OuterRef("origin"),
    )
    return attempts.filter(pk=Subquery(latest.values("pk")[:1]))


def visible_class_feedback(attempts):
    published = ClassSubmissionReview.objects.filter(
        lab_class_id=OuterRef("question__lab_class_id"), student_key=OuterRef("student_id"),
        origin=OuterRef("origin"), published=True,
    )
    newer = ClassQuestionSubmission.objects.filter(
        question_id=OuterRef("question_id"), student_id=OuterRef("student_id"),
        origin=OuterRef("origin"),
    ).filter(
        Q(submitted_at__gt=OuterRef("submitted_at"))
        | Q(submitted_at=OuterRef("submitted_at"), pk__gt=OuterRef("pk")),
    ).exclude(code="")
    return attempts.annotate(
        feedback_visible=Q(legacy_feedback=True) | (Exists(published) & ~Exists(newer)),
    )


def class_questions(room):
    return room.questions.filter(published_at__isnull=False)


def exam_marks_rows(participants):
    answered = ~Q(submissions__code="")
    return participants.annotate(
        answered=Count("submissions", filter=answered),
        pending=Count("submissions", filter=answered & Q(submissions__verdict=Verdict.PENDING)),
        correct=Count("submissions", filter=answered & Q(submissions__verdict=Verdict.CORRECT)),
    )


def marks(answered, pending, correct, total, *, visible=True):
    if not answered:
        return "Not submitted"
    return "Pending" if pending or not visible else f"{correct} / {total}"


def _filtered(rows, status):
    if status == "pending":
        return rows.filter(pending__gt=0)
    if status == "reviewed":
        return rows.filter(pending=0)
    return rows


def _filter_id(value):
    return value.isascii() and value.isdigit() and len(value) <= 18


@method_decorator(never_cache, name="dispatch")
class SubmissionListView(TeacherRequiredMixin, View):
    """List grouped class attempts or finalized exam answers."""

    def get(self, request, class_id=None, exam_id=None):
        batch_value = request.GET.get("batch", "")
        class_value = request.GET.get("class", "")
        status = request.GET.get("verdict", "")
        page_number = request.GET.get("page")
        context = {"verdict_filter": status}
        if exam_id is not None:
            exam = get_object_or_404(
                Exam, pk=exam_id, teacher=request.user, status=ExamStatus.ENDED,
            )
            total = exam.questions.count()
            groups = exam_marks_rows(exam.participants.filter(status=ParticipantStatus.SUBMITTED))
            page = Paginator(
                _filtered(groups.filter(answered__gt=0), status).order_by("roll_number", "pk"), 30,
            ).get_page(page_number)
            rows = [
                {
                    "student": participant, "room": exam, "room_label": exam.title,
                    "marks": marks(participant.answered, participant.pending,
                                   participant.correct, total),
                    "url": reverse("exams:student-review", args=[exam.pk, participant.pk]),
                }
                for participant in page
            ]
            context.update(title="Exam submissions", parent=exam.title,
                           parent_url=reverse("exams:monitor", args=[exam.pk]))
        else:
            classes = LabClass.objects.filter(teacher=request.user, status=ClassStatus.ENDED)
            origin = Origin.LIVE if class_id is not None else Origin.AFTER_CLASS
            attempts = class_attempts().filter(
                question__lab_class__teacher=request.user, origin=origin,
                question__published_at__isnull=False,
            )
            if class_id is not None:
                room = get_object_or_404(LabClass, pk=class_id, teacher=request.user)
                attempts = attempts.filter(question__lab_class=room)
                context.update(title="Live submissions", parent=room.name,
                               parent_url=reverse("classes:detail", args=[room.code]))
            else:
                attempts = attempts.filter(question__lab_class__status=ClassStatus.ENDED)
                if _filter_id(batch_value):
                    classes = classes.filter(batch_id=batch_value)
                    attempts = attempts.filter(question__lab_class__batch_id=batch_value)
                if _filter_id(class_value):
                    attempts = attempts.filter(question__lab_class_id=class_value)
                context.update(
                    title="After-class submissions", after_class=True, classes=classes,
                    batches=request.user.batches.all(), batch_filter=batch_value,
                    class_filter=class_value,
                )
            groups = latest_class_attempts(attempts).order_by().values(
                "question__lab_class_id", "student_key",
            ).annotate(
                anchor=Max("pk"), newest=Max("submitted_at"), answered=Count("pk"),
                pending=Count("pk", filter=Q(verdict=Verdict.PENDING)),
                correct=Count("pk", filter=Q(verdict=Verdict.CORRECT)),
            )
            page = Paginator(
                _filtered(groups, status).order_by("-newest", "-anchor"), 30,
            ).get_page(page_number)
            anchors = ClassQuestionSubmission.objects.select_related(
                "attendance", "student", "question__lab_class",
            ).only(
                "attendance__name", "attendance__roll_number", "student__name",
                "student__roll_number", "question__lab_class__name",
                "question__lab_class__started_at",
            ).in_bulk(
                [group["anchor"] for group in page],
            )
            totals = dict(LabClass.objects.filter(
                pk__in={anchor.question.lab_class_id for anchor in anchors.values()},
            ).annotate(total=Count("questions", filter=Q(questions__published_at__isnull=False)))
                          .values_list("pk", "total"))
            rows = []
            for group in page:
                anchor = anchors.get(group["anchor"])
                if anchor is not None:
                    room = anchor.question.lab_class
                    rows.append({
                        "student": anchor.attendance or anchor.student, "room": room,
                        "room_label": room.name,
                        "marks": marks(group["answered"], group["pending"], group["correct"],
                                       totals[room.pk]),
                        "url": reverse("challenge-review", args=[anchor.pk]),
                    })
        return render(request, "dashboard/submission_list.html", {
            **context, "rows": rows, "submissions": page,
        })


def _case_config(question, room, language):
    languages = room.allowed_languages if isinstance(room, Exam) else practice_languages(question)
    if language not in LANGUAGES or language not in languages:
        return None
    if question.definition is not None:
        errors, definition = validate(question, [language])
        if errors:
            return None
        if definition["mode"] == "tested":
            config = definition["languages"].get(language)
            return {"config": config} if config else None
        return {}
    tests = list(question.test_cases.filter(is_hidden=False))
    if tests and question.parameters and question.function_name != "main":
        return None
    return {"consoleCases": [
        {"stdin": test.input_data, "expected": test.expected_output} for test in tests
    ]} if tests else {}


def _runner(question, room, answer):
    return _case_config(question, room, answer.language)


def _visible_cases(question, room, answer):
    if question is None:
        return None
    if answer is not None:
        cases = _case_config(question, room, answer.language)
        if cases is not None:
            return cases
    languages = room.allowed_languages if isinstance(room, Exam) else practice_languages(question)
    for lang in languages:
        cases = _case_config(question, room, lang)
        if cases is not None:
            return cases
    return None


class ReviewGroup:
    def __init__(self, room, questions, attempts, student, state=None, *, all_attempts=None):
        self.room = room
        self.question_query = questions
        self.questions = list(questions.only("title"))
        self.attempts = attempts
        self.all_attempts = all_attempts
        self.student = student
        self.state = state
        self.is_exam = isinstance(room, Exam)
        self.ended = room.status == (ExamStatus.ENDED if self.is_exam else ClassStatus.ENDED)
        self.revision_field = "review_revision" if self.is_exam else "revision"
        self.published_field = "review_published" if self.is_exam else "published"
        self.revision = getattr(state, self.revision_field, 0)
        self.published = getattr(state, self.published_field, False)
        fields = ["pk", "question_id", "verdict"]
        if not self.is_exam:
            fields.append("legacy_feedback")
        self.answers = {row["question_id"]: row for row in attempts.values(*fields)}
        self._sync_summary()
        self.token = self._build_token()

    def _sync_summary(self):
        self.pending = sum(row["verdict"] == Verdict.PENDING for row in self.answers.values())
        self.correct = sum(row["verdict"] == Verdict.CORRECT for row in self.answers.values())
        self.first_pending_question_id = next(
            (
                question.pk for question in self.questions
                if question.pk in self.answers
                and self.answers[question.pk]["verdict"] == Verdict.PENDING
            ),
            None,
        )
        self.ready = self.ended and bool(self.answers) and not self.pending

    def set_verdict(self, question_id, verdict):
        row = self.answers[question_id]
        row["verdict"] = verdict
        if not self.is_exam:
            row["legacy_feedback"] = False
        self._sync_summary()

    def _build_token(self):
        return salted_hmac("submission-review", str((
            self.room._meta.label, self.room.pk, self.room.status, self.revision, sorted(
                (row["pk"], row["verdict"]) for row in self.answers.values()
            ), [question.pk for question in self.questions],
        )), algorithm="sha256").hexdigest()

    def selected(self, question_id):
        default = next(
            (question for question in self.questions if question.pk in self.answers),
            next(iter(self.questions), None),
        )
        if not question_id:
            return default
        return next((question for question in self.questions if str(question.pk) == question_id),
                    None)

    def set_publication(self, published):
        assert self.state is not None
        self.revision += 1
        self.published = published
        setattr(self.state, self.revision_field, self.revision)
        setattr(self.state, self.published_field, published)
        if self.state.pk:
            self.state.save(update_fields=[self.revision_field, self.published_field])
        else:
            self.state.save()
        self.token = self._build_token()

    def state_unchanged(self):
        if self.state is None:
            return False
        return type(self.state).objects.filter(
            pk=self.state.pk, **{self.revision_field: self.revision},
        ).exists()

    def verdict_label(self, row, teacher):
        if row is None:
            return "Not submitted"
        if teacher or self.published or row.get("legacy_feedback"):
            return "Pending" if row["verdict"] == Verdict.PENDING else Verdict(row["verdict"]).label
        return "Pending"


def _class_group(room, student_key, origin, student, *, write=False):
    questions = class_questions(room)
    attempts = class_attempts().filter(
        origin=origin, student_key=student_key, question__in=questions,
    )
    state_query = ClassSubmissionReview.objects.filter(
        lab_class=room, student_key=student_key, origin=origin,
    )
    state = state_query.first()
    if state is None and write:
        state = ClassSubmissionReview(
            lab_class=room, student_key=student_key, origin=origin,
        )
    return ReviewGroup(
        room, questions, latest_class_attempts(attempts), student, state, all_attempts=attempts,
    )


def class_result_marks(room, student, origin):
    group = _class_group(room, student.pk, origin, student)
    return marks(
        len(group.answers), group.pending, group.correct, len(group.questions),
        visible=group.published,
    )


def _exam_group(exam, participant):
    questions = exam.questions.all()
    return ReviewGroup(
        exam, questions, participant.submissions.filter(question__in=questions).exclude(code=""),
        participant, participant,
    )


def _source(group, question):
    row = group.answers.get(question.pk) if question else None
    return group.attempts.filter(pk=row["pk"]).first() if row else None


def _render_review(request, group, back, *, teacher):
    question = group.selected(request.GET.get("question"))
    if question is None and request.GET.get("question"):
        raise Http404
    answer = _source(group, question)
    historical = False
    history = []
    if question:
        question = get_object_or_404(group.question_query, pk=question.pk)
        if teacher and answer and group.all_attempts is not None:
            older = group.all_attempts.filter(question=question).exclude(pk=answer.pk)
            history = older.values("pk", "submitted_at")
            attempt_id = request.GET.get("attempt")
            if attempt_id:
                if not _filter_id(attempt_id):
                    raise Http404
                answer = get_object_or_404(older, pk=attempt_id)
                historical = True
    if not teacher and group.published and not group.state_unchanged():
        return HttpResponse("This review changed. Reload to see current results.", status=409)
    rows = [
        {"question": item, "label": group.verdict_label(group.answers.get(item.pk), teacher)}
        for item in group.questions
    ]
    response = render(request, "dashboard/submission_review.html", {
        "rows": rows, "question": question, "answer": answer, "student": group.student,
        "room_label": group.room.title if group.is_exam else group.room.name,
        "teacher_review": teacher, "back_url": back,
        "selected_status": group.verdict_label(group.answers.get(question.pk), teacher)
        if question and not historical else "Earlier attempt",
        "historical": historical, "history": history,
        "token": group.token, "published": group.published, "ready": group.ready,
        "ended": group.ended,
        "first_pending_question_id": group.first_pending_question_id,
        "practice_url": (
            reverse("students:practice-submit", args=[group.room.code, question.pk])
            if not teacher and not group.is_exam and question else ""
        ),
        "marks": marks(len(group.answers), group.pending, group.correct, len(rows),
                       visible=teacher or group.published),
        "editor_data": {
            "code": answer.code, "language": answer.language,
            "comments": answer.line_comments if teacher or group.published else [],
            "runner": _runner(question, group.room, answer) if teacher else None,
        } if answer else None,
        "cases_data": _visible_cases(question, group.room, answer),
    })
    response["Cross-Origin-Opener-Policy"] = "same-origin"
    response["Cross-Origin-Embedder-Policy"] = "require-corp"
    return response


def _save_error(message, status, *, wants_json):
    if wants_json:
        return JsonResponse({"error": message}, status=status)
    return HttpResponse(message, status=status)


def _save_comment_action(request, group, answer, action, *, wants_json):
    if action == "comment":
        line = request.POST.get("line", "")
        body = request.POST.get("comment", "").strip()
        line_count = answer.code.replace("\r\n", "\n").replace("\r", "\n").count("\n") + 1
        if (
            not _filter_id(line) or not 1 <= int(line) <= line_count
            or not body or not bounded_string(body, 2000) or len(answer.line_comments) >= 100
        ):
            return _save_error("Enter a valid line and comment (up to 2,000 characters).",
                               400, wants_json=wants_json)
        answer.line_comments.append({"line": int(line), "text": body})
    else:
        index = request.POST.get("index", "")
        if not _filter_id(index) or int(index) >= len(answer.line_comments):
            return _save_error("Comment no longer exists. Reload to see current comments.",
                               400, wants_json=wants_json)
        idx = int(index)
        if action == "edit_comment":
            body = request.POST.get("comment", "").strip()
            if not body or not bounded_string(body, 2000):
                return _save_error("Enter a valid comment (up to 2,000 characters).",
                                   400, wants_json=wants_json)
            answer.line_comments[idx] = {**answer.line_comments[idx], "text": body}
        else:
            answer.line_comments.pop(idx)
    answer.save(update_fields=["line_comments"])
    group.set_publication(False)
    if wants_json:
        return JsonResponse({
            "comments": answer.line_comments,
            "token": group.token,
            "published": group.published,
            "ready": group.ready,
            "ended": group.ended,
            "first_pending_question_id": group.first_pending_question_id,
        })
    return redirect(request.get_full_path())


def _save_review(request, group):
    wants_json = "application/json" in request.headers.get("Accept", "")
    if request.POST.get("token") != group.token:
        return _save_error("This review changed. Reload before saving.", 409,
                           wants_json=wants_json)
    action = request.POST.get("action")
    if action == "publish":
        if not group.ready:
            return _save_error(
                "End the session and mark every submitted answer first.", 409,
                wants_json=wants_json,
            )
        if not group.published:
            group.set_publication(True)
        return redirect(request.get_full_path())
    if request.GET.get("attempt"):
        return _save_error("Earlier attempts are read-only.", 409, wants_json=wants_json)
    question = group.selected(request.GET.get("question"))
    answer = _source(group, question)
    if answer is None or str(answer.pk) != request.POST.get("answer"):
        return _save_error("This answer changed. Reload before saving.", 409,
                           wants_json=wants_json)
    if action in (Verdict.CORRECT, Verdict.INCORRECT):
        if answer.verdict != action:
            answer.verdict = action
            fields = ["verdict"]
            if isinstance(answer, ClassQuestionSubmission):
                answer.legacy_feedback = False
                fields.append("legacy_feedback")
            answer.save(update_fields=fields)
            group.set_verdict(question.pk, action)
            group.set_publication(False)
            kind = "exam" if group.is_exam else "class"
            notify(event_channel(kind, group.room.pk, "teacher"))
        if wants_json:
            return JsonResponse({
                "verdict": action,
                "verdict_label": Verdict(action).label,
                "marks": marks(
                    len(group.answers), group.pending, group.correct, len(group.questions),
                    visible=True,
                ),
                "token": group.token,
                "published": group.published,
                "ready": group.ready,
                "ended": group.ended,
                "first_pending_question_id": group.first_pending_question_id,
            })
    elif action in ("comment", "edit_comment", "delete_comment"):
        return _save_comment_action(request, group, answer, action, wants_json=wants_json)
    else:
        return _save_error("Choose a review action.", 400, wants_json=wants_json)
    return redirect(request.get_full_path())


@method_decorator(never_cache, name="dispatch")
class TeacherSubmissionReviewView(TeacherRequiredMixin, View):
    def _group(self, request, pk=None, exam_id=None, participant_id=None, *, write=False):
        if exam_id is not None:
            exams = Exam.objects.select_for_update() if write else Exam.objects
            exam = get_object_or_404(
                exams, pk=exam_id, teacher=request.user, status=ExamStatus.ENDED,
            )
            participant = get_object_or_404(
                exam.participants, pk=participant_id, status=ParticipantStatus.SUBMITTED,
            )
            return _exam_group(exam, participant), reverse("exams:submission-list", args=[exam.pk])
        anchor = get_object_or_404(
            class_attempts().select_related("attendance", "student").defer(
                "code", "line_comments", "test_results",
            ), pk=pk, question__lab_class__teacher=request.user,
        )
        rooms = LabClass.objects.select_for_update() if write else LabClass.objects
        room = get_object_or_404(rooms, questions=anchor.question_id, teacher=request.user)
        if anchor.origin == Origin.AFTER_CLASS and room.status != ClassStatus.ENDED:
            raise Http404
        back = (reverse("live-class-submissions", args=[room.pk]) if anchor.origin == Origin.LIVE
                else reverse("after-class-submissions"))
        return _class_group(
            room, anchor.student_key, anchor.origin, anchor.attendance or anchor.student,
            write=write,
        ), back

    def get(self, request, **kwargs):
        group, back = self._group(request, **kwargs)
        if not group.answers:
            raise Http404
        return _render_review(request, group, back, teacher=True)

    @transaction.atomic
    def post(self, request, **kwargs):
        group, _ = self._group(request, write=True, **kwargs)
        return _save_review(request, group)


@method_decorator(never_cache, name="dispatch")
class StudentSubmissionResultView(View):
    def get(self, request, code, origin=None):
        if not current_account(request):
            return student_login_redirect(request)
        if origin is None:
            exam = get_object_or_404(Exam, code=code, status=ExamStatus.ENDED)
            student = room_membership(request, exam)
            if student is None:
                raise Http404
            participant = get_object_or_404(
                exam.participants, student=student, status=ParticipantStatus.SUBMITTED,
            )
            return _render_review(
                request, _exam_group(exam, participant),
                reverse("students:dashboard", query={"history": "exams"}), teacher=False,
            )
        if origin not in Origin.values:
            raise Http404
        room = get_object_or_404(LabClass, code=code, status=ClassStatus.ENDED)
        student = room_membership(request, room)
        if student is None or (room.roster_recorded and not (
            room.enrolled_students.filter(pk=student.pk).exists()
            or room.attendance.filter(student=student).exists()
        )):
            raise Http404
        group = _class_group(room, student.pk, origin, student)
        if not group.questions:
            raise Http404
        return _render_review(
            request, group, reverse("students:class-history", args=[code]), teacher=False,
        )
