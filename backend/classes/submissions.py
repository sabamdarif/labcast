# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Validate and record Live Challenge attempts in both workspaces."""

from uuid import UUID

from django.db.models import F
from django.http import JsonResponse

from config.room_events import event_channel, notify
from security.payloads import json_object

from .challenges import practice_languages
from .feedback import BrowserCheck, Verdict
from .models import ClassQuestionSubmission, ClassSubmissionReview


def record_attempt(request, question, student, attendance=None):
    try:
        payload = json_object(request, limit=80 * 1024)
        language = payload["language"]
        code = payload["code"]
        check = payload["browser_check"]
        request_id = UUID(payload["request_id"])
        results = payload.get("test_results", [])
        if (
            language not in practice_languages(question) or not isinstance(code, str)
            or not code.strip()
            or len(code.encode("utf-8")) > 64 * 1024 or check not in BrowserCheck.values
            or not isinstance(results, list) or len(results) > 20
            or not all(isinstance(case, dict) and type(case.get("passed")) is bool
                       for case in results)
        ):
            raise ValueError
    except (ValueError, TypeError, AttributeError, KeyError):
        return JsonResponse({"error": "Enter valid code in an allowed language."}, status=400)
    origin = (
        ClassQuestionSubmission.Origin.LIVE if attendance
        else ClassQuestionSubmission.Origin.AFTER_CLASS
    )
    submission, created = ClassQuestionSubmission.objects.get_or_create(
        student=student, question=question, request_id=request_id,
        defaults={
            "attendance": attendance, "origin": origin, "language": language, "code": code,
            "browser_check": check,
            "test_results": [{"passed": case["passed"]} for case in results],
        },
    )
    if not created and (submission.code != code or submission.language != language
                        or submission.origin != origin):
        return JsonResponse({"error": "This submission request was already used."}, status=409)
    if created and attendance:
        notify(event_channel("class", attendance.lab_class_id, "teacher"))
    if created and origin == ClassQuestionSubmission.Origin.AFTER_CLASS and student is not None:
        ClassSubmissionReview.objects.filter(
            lab_class_id=question.lab_class_id, student_key=student.pk, origin=origin,
        ).update(published=False, revision=F("revision") + 1)
    return JsonResponse({
        "status": "ok", "id": submission.pk,
        "verdict": submission.verdict if submission.legacy_feedback else Verdict.PENDING,
    })
