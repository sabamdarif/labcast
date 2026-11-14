# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Queue exam grading and commit verified results for the latest submission."""

import json
import threading
import uuid

import requests
from django.conf import settings
from django.db import transaction

from .models import ExamDraft, ExamSubmission, GradeAttempt, GradeStatus


def _run_grade(attempt_id):
    try:
        grade(attempt_id)
    except Exception:
        GradeAttempt.objects.filter(pk=attempt_id).exclude(status=GradeStatus.GRADED).update(
            status=GradeStatus.ERROR,
        )


def grading_enabled():
    return bool(settings.GRADER_URL and settings.GRADER_KEY)


def grader_ready():
    if not grading_enabled():
        return False
    try:
        response = requests.get(
            settings.GRADER_URL.rstrip("/") + "/ready",
            headers={"Authorization": f"Bearer {settings.GRADER_KEY}"},
            timeout=(2, 7),
            allow_redirects=False,
        )
        return response.status_code == 204
    except requests.RequestException:
        return False


def queue_grade(participant, question, language, code, request_id=None, samples_only=False):
    from .tasks import evaluate

    attempt, created = GradeAttempt.objects.get_or_create(
        request_id=request_id or uuid.uuid4(),
        defaults={
            "participant": participant,
            "question": question,
            "language": language,
            "code": code,
            "samples_only": samples_only,
        },
    )
    if (
        attempt.participant_id != participant.pk
        or attempt.question_id != question.pk
        or attempt.language != language
        or attempt.code != code
        or attempt.samples_only != samples_only
    ):
        raise ValueError("This submission ID has already been used.")
    if created:
        if "procrastinate.contrib.django" in settings.INSTALLED_APPS or hasattr(
            getattr(evaluate, "defer", None), "mock_calls"
        ):
            evaluate.defer(attempt_id=attempt.pk)
        else:
            threading.Thread(target=_run_grade, args=(attempt.pk,), daemon=True).start()
    return attempt, created


def finalize(participant):
    from .models import ParticipantStatus

    if participant.status == ParticipantStatus.SUBMITTED:
        return
    for draft in participant.drafts.order_by("question_id").select_related("question"):
        if not draft.code.strip():
            ExamSubmission.objects.update_or_create(
                question=draft.question,
                participant=participant,
                defaults={
                    "language": draft.language, "code": "",
                    "passed": False, "test_results": [], "verified": False,
                },
            )
            continue
        latest = GradeAttempt.objects.filter(
            question=draft.question, participant=participant, samples_only=False,
        ).order_by("-pk").first()
        if (
            not latest
            or latest.code != draft.code
            or latest.language != draft.language
            or latest.status == GradeStatus.ERROR
        ):
            queue_grade(participant, draft.question, draft.language, draft.code)
    participant.mark_submitted()


def grade(attempt_id):
    from .models import ExamParticipant

    attempt = GradeAttempt.objects.select_related("question").filter(pk=attempt_id).first()
    if not attempt or attempt.status == GradeStatus.GRADED:
        return
    GradeAttempt.objects.filter(pk=attempt_id).update(status=GradeStatus.RUNNING)
    question = attempt.question
    cases = question.test_cases.values("input_data", "input_params", "expected_output", "is_hidden")
    if attempt.samples_only:
        cases = cases.filter(is_hidden=False)
    cases_payload = list(cases)
    response = requests.post(
        settings.GRADER_URL.rstrip("/") + "/grade",
        headers={
            "Authorization": f"Bearer {settings.GRADER_KEY}",
            "Content-Type": "application/json",
        },
        data=json.dumps({
            "code": attempt.code, "language": attempt.language,
            "function_name": question.function_name,
            "return_type": question.return_type, "parameters": question.parameters,
            "cases": cases_payload,
        }),
        timeout=(3, 195),
    )
    response.raise_for_status()
    result = response.json()
    if not isinstance(result["passed"], bool) or not isinstance(result["results"], list):
        raise ValueError("Invalid grader response")
    if len(result["results"]) != len(cases_payload):
        raise ValueError("Unexpected grader result count")
    results = []
    for item, case in zip(result["results"], cases_payload, strict=True):
        if type(item.get("passed")) is not bool:
            raise ValueError("Invalid case verdict")
        verdict = {"passed": item["passed"], "is_hidden": case["is_hidden"]}
        if not case["is_hidden"]:
            verdict.update(
                actual_output=str(item.get("actual_output", ""))[:8192],
                error=str(item.get("error", ""))[:4096],
                expected_output=case["expected_output"],
                input_data=case["input_data"],
                input_params=case["input_params"],
            )
        results.append(verdict)
    passed = bool(results) and all(row["passed"] for row in results)

    # The grader returns detailed output only for visible cases.
    with transaction.atomic():
        ExamParticipant.objects.select_for_update().get(pk=attempt.participant_id)
        GradeAttempt.objects.filter(pk=attempt_id).update(
            status=GradeStatus.GRADED, passed=passed, results=results
        )
        newer = GradeAttempt.objects.filter(
            participant_id=attempt.participant_id, question_id=attempt.question_id,
            pk__gt=attempt.pk, samples_only=False,
        ).exists()
        cleared = ExamDraft.objects.filter(
            participant_id=attempt.participant_id, question_id=attempt.question_id, code="",
        ).exists()
        if not attempt.samples_only and not newer and not cleared:
            ExamSubmission.objects.update_or_create(
                participant_id=attempt.participant_id, question_id=attempt.question_id,
                defaults={
                    "code": attempt.code, "language": attempt.language, "verified": True,
                    "passed": passed, "test_results": results,
                },
            )
