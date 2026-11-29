# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Send the committed student-visible challenge to the class room."""

import json
import logging
from typing import Any, cast

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone
from redis import Redis

from broadcast.token import update_room_metadata
from exams.contracts import CAPABILITIES, validate

from .models import ClassQuestion, ClassStatus, LabClass

logger = logging.getLogger(__name__)

INLINE_CHALLENGE_BYTES = 16 * 1024
LANGUAGES = tuple(CAPABILITIES["languages"])


def practice_languages(question: ClassQuestion) -> list[str]:
    return list((question.definition or {}).get("allowed_languages", LANGUAGES))


def serialize_class_question(q: ClassQuestion, include_hidden: bool = False) -> dict[str, Any]:
    summary = {
        "id": q.pk,
        "order": q.order,
        "title": q.title,
        "description_markdown": q.description_markdown,
        "is_published": q.is_published,
        "published_at": q.published_at.isoformat() if q.published_at else None,
    }
    if q.definition is not None:
        if include_hidden:
            return {**summary, "versioned": True}
        languages = practice_languages(q)
        return {
            **summary, "allowed_languages": languages, "definition": validate(q, languages)[1],
        }
    test_cases = []
    for tc in q.test_cases.all():
        if tc.is_hidden and not include_hidden:
            continue
        test_cases.append(
            {
                "id": tc.pk,
                "order": tc.order,
                "input_params": tc.input_params,
                "input_data": tc.input_data,
                "expected_output": tc.expected_output,
                "is_hidden": tc.is_hidden,
            }
        )
    return {
        **summary,
        "function_name": q.function_name,
        "return_type": q.return_type,
        "takes_input": q.takes_input,
        "parameters": q.parameters,
        "starter_code": q.starter_code,
        "test_cases": test_cases,
    }


def student_challenge(question: ClassQuestion) -> dict[str, Any]:
    cached = cache.get_or_set(
        f"published-challenge:{question.pk}",
        lambda: serialize_class_question(question),
        timeout=3600,
    )
    return cast(dict[str, Any], cached)


def publish_challenge(cls: LabClass, question: ClassQuestion) -> list[bool]:
    cls.questions.exclude(pk=question.pk).filter(is_published=True).update(is_published=False)
    question.is_published = True
    question.published_at = question.published_at or timezone.now()
    question.save(update_fields=["is_published", "published_at"])
    cls.challenge_revision += 1
    cls.save(update_fields=["challenge_revision"])
    pending = [False]
    transaction.on_commit(lambda: deliver_challenge(cls.pk, pending))
    return pending


def sync_challenge(class_id: int) -> None:
    with Redis.from_url(settings.REDIS_URL, socket_timeout=2) as redis, redis.lock(
        f"labcast:challenge-sync:{class_id}", timeout=20, blocking_timeout=1,
    ):
        cls = LabClass.objects.filter(pk=class_id, status=ClassStatus.ACTIVE).first()
        if cls is None:
            return
        question = cls.questions.filter(is_published=True).order_by("-published_at", "-id").first()
        state = {
            "revision": cls.challenge_revision, "question_id": question.pk if question else None,
        }
        metadata = json.dumps(
            {**state, "question": student_challenge(question) if question else None},
            ensure_ascii=False, separators=(",", ":"),
        )
        if len(metadata.encode()) > INLINE_CHALLENGE_BYTES:
            metadata = json.dumps(state, separators=(",", ":"))
        update_room_metadata(str(cls.room_id), metadata)


def deliver_challenge(class_id: int, pending: list[bool]) -> None:
    try:
        sync_challenge(class_id)
    except Exception:
        pending[0] = True
        logger.warning("Live Challenge delivery failed for class %s", class_id, exc_info=True)
        from exams.tasks import retry_challenge

        try:
            retry_challenge.delay(class_id)
        except Exception:
            logger.exception("Unable to queue Live Challenge delivery for class %s", class_id)
