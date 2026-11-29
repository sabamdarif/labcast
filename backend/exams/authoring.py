# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Save versioned question drafts and publish exams under the parent lock."""

import uuid

from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.views import View

from accounts.views import TeacherRequiredMixin
from security.payloads import json_object

from .contracts import VERSION, bounded_string, draft_language, empty_definition, validate
from .models import Exam, ExamStatus


def _exam(request, pk):
    return get_object_or_404(Exam.objects.select_for_update(), pk=pk, teacher=request.user)


def _uneditable(exam):
    return exam.authoring_version != VERSION or exam.status != ExamStatus.DRAFT


def save_question(request, questions, languages, *, drafts_only=False):
    try:
        data = json_object(request, limit=1024 * 1024)
        key = uuid.UUID(data["key"])
        revision = data["revision"]
        patch = data["patch"]
        if type(revision) is not int or not isinstance(patch, dict):
            raise ValueError
        fields = {"title", "description_markdown", "mode", "language"}
        if drafts_only:
            fields.add("allowed_languages")
        if not patch or patch.keys() - fields:
            raise ValueError
        if "allowed_languages" in patch:
            selected = patch["allowed_languages"]
            if (not isinstance(selected, list) or not selected
                    or any(item not in languages for item in selected)
                    or len(set(selected)) != len(selected)):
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
            if language not in languages or not draft_language(config):
                raise ValueError
    except (KeyError, ValueError, TypeError, AttributeError):
        return JsonResponse({"error": "This edit is invalid or too large."}, status=400)

    question = questions.filter(client_key=key).first()
    created = question is None
    if question is None:
        if revision != 0 or questions.model.objects.filter(client_key=key).exists():
            return JsonResponse(
                {"error": "This question changed. Reload the draft."}, status=409,
            )
        order = questions.order_by("-order").values_list("order", flat=True).first() or 0
        question = questions.model(
            client_key=key, order=order + 1, revision=0, definition=empty_definition(),
        )
    if drafts_only and question.published_at is not None:
        return JsonResponse(
            {"error": "Published challenges are kept in class history."}, status=409,
        )
    if question.definition is not None and question.revision == revision + 1:
        saved = {"title": question.title, "description_markdown": question.description_markdown,
                 "mode": question.definition["mode"],
                 "allowed_languages": question.definition.get("allowed_languages")}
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
    if "allowed_languages" in patch:
        question.definition["allowed_languages"] = selected
    if "language" in patch:
        question.definition["languages"][language] = config
    question.revision += 1
    if created:
        try:
            with transaction.atomic():
                questions.add(question, bulk=False)
        except IntegrityError:
            return JsonResponse({"error": "This question changed. Reload the draft."}, status=409)
    else:
        question.save(update_fields=["title", "description_markdown", "definition", "revision"])
    return JsonResponse({"id": question.pk, "revision": question.revision, "key": key})


def delete_question(request, questions):
    try:
        data = json_object(request)
        key = uuid.UUID(data["key"])
    except (KeyError, ValueError, TypeError, AttributeError):
        return JsonResponse({"error": "Invalid question key."}, status=400)
    question = get_object_or_404(questions, client_key=key)
    if question.revision != data.get("revision"):
        return JsonResponse({"error": "This question changed. Reload the draft."}, status=409)
    question.delete()
    return JsonResponse({"status": "ok"})


def authoring_question(question):
    return {
        "id": question.pk,
        "key": str(question.client_key),
        "revision": question.revision,
        "title": question.title,
        "description_markdown": question.description_markdown,
        "definition": question.definition,
    }


class SaveDefinitionView(TeacherRequiredMixin, View):
    @transaction.atomic
    def post(self, request, pk):
        exam = _exam(request, pk)
        if _uneditable(exam):
            return JsonResponse({"error": "This exam draft is closed."}, status=409)
        return save_question(request, exam.questions, exam.allowed_languages)

    @transaction.atomic
    def delete(self, request, pk):
        exam = _exam(request, pk)
        if _uneditable(exam):
            return JsonResponse({"error": "This exam draft is closed."}, status=409)
        return delete_question(request, exam.questions)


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
