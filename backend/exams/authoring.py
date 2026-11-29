# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Save and publish versioned exam definitions under the parent exam lock."""

import uuid

from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.views import View

from accounts.views import TeacherRequiredMixin
from security.payloads import json_object

from .contracts import VERSION, bounded_string, draft_language, empty_definition, validate
from .models import Exam, ExamQuestion, ExamStatus


def _exam(request, pk):
    return get_object_or_404(Exam.objects.select_for_update(), pk=pk, teacher=request.user)


def _uneditable(exam):
    return exam.authoring_version != VERSION or exam.status != ExamStatus.DRAFT


class SaveDefinitionView(TeacherRequiredMixin, View):
    @transaction.atomic
    def post(self, request, pk):
        exam = _exam(request, pk)
        if _uneditable(exam):
            return JsonResponse({"error": "This exam draft is closed."}, status=409)

        try:
            data = json_object(request, limit=1024 * 1024)
            key = uuid.UUID(data["key"])
            revision = data["revision"]
            patch = data["patch"]
            if type(revision) is not int or not isinstance(patch, dict):
                raise ValueError
            if not patch or patch.keys() - {"title", "description_markdown", "mode", "language"}:
                raise ValueError
            for field, limit in (("title", 255), ("description_markdown", 16000)):
                if field in patch and not bounded_string(patch[field], limit):
                    raise ValueError
            if "mode" in patch and patch["mode"] not in ("", "simple", "tested"):
                raise ValueError
            if "language" in patch:
                if not isinstance(patch["language"], list):
                    raise ValueError
                language, config = patch["language"]
                if language not in exam.allowed_languages or not draft_language(config):
                    raise ValueError
        except (KeyError, ValueError, TypeError, AttributeError):
            return JsonResponse({"error": "This edit is invalid or too large."}, status=400)

        question = exam.questions.filter(client_key=key).first()
        if question is None:
            if revision != 0 or ExamQuestion.objects.filter(client_key=key).exists():
                return JsonResponse(
                    {"error": "This question changed. Reload the draft."}, status=409,
                )
            order = exam.questions.order_by("-order").values_list("order", flat=True).first() or 0
            question = ExamQuestion(
                exam=exam, client_key=key, order=order + 1, revision=0,
                definition=empty_definition(),
            )
        if question.definition is not None and question.revision == revision + 1:
            saved = {"title": question.title, "description_markdown": question.description_markdown,
                     "mode": question.definition["mode"]}
            if "language" in patch:
                saved["language"] = [language, question.definition["languages"].get(language)]
            if all(saved[field] == value for field, value in patch.items()):
                return JsonResponse({"id": question.pk, "revision": question.revision, "key": key})
        if question.definition is None or question.revision != revision:
            return JsonResponse({"error": "This question changed. Reload the draft."}, status=409)
        for field in ("title", "description_markdown"):
            if field in patch:
                setattr(question, field, patch[field])
        if "mode" in patch:
            question.definition["mode"] = patch["mode"]
            question.definition.pop("imported", None)
        if "language" in patch:
            question.definition["languages"][language] = config
        question.revision += 1
        question.save()
        return JsonResponse({"id": question.pk, "revision": question.revision, "key": key})

    @transaction.atomic
    def delete(self, request, pk):
        exam = _exam(request, pk)
        if _uneditable(exam):
            return JsonResponse({"error": "This exam draft is closed."}, status=409)
        try:
            data = json_object(request)
            key = uuid.UUID(data["key"])
        except (KeyError, ValueError, TypeError, AttributeError):
            return JsonResponse({"error": "Invalid question key."}, status=400)
        question = get_object_or_404(exam.questions, client_key=key)
        if question.revision != data.get("revision"):
            return JsonResponse({"error": "This question changed. Reload the draft."}, status=409)
        question.delete()
        return JsonResponse({"status": "ok"})


class PublishDefinitionView(TeacherRequiredMixin, View):
    @transaction.atomic
    def post(self, request, pk):
        exam = _exam(request, pk)
        if _uneditable(exam):
            return JsonResponse({"error": "This exam draft is closed."}, status=409)
        try:
            data = json_object(request)
        except ValueError:
            return JsonResponse({"error": "Invalid exam snapshot."}, status=400)
        questions = list(exam.questions.all())
        revisions = [[question.pk, question.revision] for question in questions]
        if data.get("questions") != revisions or data.get("languages") != exam.allowed_languages:
            return JsonResponse({"error": "The exam changed. Reload the draft."}, status=409)
        if not questions:
            return JsonResponse({"errors": [
                {"question": None, "language": "", "field": "add", "message": "Add a question."},
            ]}, status=422)
        errors = [
            error for question in questions
            for error in validate(question, exam.allowed_languages)[0]
        ]
        if errors:
            return JsonResponse({"errors": errors}, status=422)
        if data.get("validate_only") is True:
            return JsonResponse({"status": "valid"})
        for question in questions:
            if question.definition["mode"] == "simple" and question.definition["languages"]:
                question.definition["languages"] = {}
                question.save(update_fields=["definition"])
        exam.publish_and_start()
        return JsonResponse({"redirect": reverse("exams:monitor", args=[exam.pk])})
