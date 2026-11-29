# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Save and publish practice definitions under the parent class lock."""

from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views import View

from accounts.views import TeacherRequiredMixin
from exams.authoring import delete_question, save_question
from exams.contracts import validate
from security.payloads import json_object

from .challenges import LANGUAGES, practice_languages, publish_challenge, serialize_class_question
from .models import ClassStatus, LabClass


def _classroom(request, code):
    return get_object_or_404(
        LabClass.objects.select_for_update(), code=code, teacher=request.user,
    )


class SavePracticeDefinitionView(TeacherRequiredMixin, View):
    @transaction.atomic
    def post(self, request, code):
        room = _classroom(request, code)
        if room.status != ClassStatus.ACTIVE:
            return JsonResponse({"error": "Start the class before editing practice."}, status=409)
        return save_question(request, room.questions, LANGUAGES, drafts_only=True)

    @transaction.atomic
    def delete(self, request, code):
        room = _classroom(request, code)
        if room.status != ClassStatus.ACTIVE:
            return JsonResponse({"error": "Start the class before editing practice."}, status=409)
        return delete_question(
            request, room.questions.filter(published_at__isnull=True, definition__isnull=False),
        )


class PublishPracticeDefinitionView(TeacherRequiredMixin, View):
    def post(self, request, code):
        with transaction.atomic():
            room = _classroom(request, code)
            if room.status != ClassStatus.ACTIVE:
                return JsonResponse({"error": "Start the class before publishing."}, status=409)
            try:
                data = json_object(request)
                (pk, revision), = data["questions"]
                if type(pk) is not int or not 0 < pk < 2**63 or type(revision) is not int:
                    raise ValueError
            except (KeyError, ValueError, TypeError):
                return JsonResponse({"error": "Invalid practice snapshot."}, status=400)
            question = get_object_or_404(room.questions, pk=pk, definition__isnull=False)
            languages = practice_languages(question)
            if (question.published_at or question.revision != revision
                    or data.get("languages") != languages):
                return JsonResponse(
                    {"error": "This question changed. Reload the draft."}, status=409,
                )
            errors, runnable = validate(question, languages)
            if errors:
                return JsonResponse({"errors": errors}, status=422)
            if data.get("validate_only") is True:
                return JsonResponse({"status": "valid"})
            if runnable["mode"] == "simple" and question.definition["languages"]:
                question.definition["languages"] = {}
                question.save(update_fields=["definition"])
            pending = publish_challenge(room, question)
        return JsonResponse({
            "status": "ok", "question": serialize_class_question(question, include_hidden=True),
            "delivery_pending": pending[0],
        })
