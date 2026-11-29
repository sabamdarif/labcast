# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Remove legacy draft exam questions from a local development database."""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from exams.contracts import VERSION
from exams.models import Exam, ExamDraft, ExamQuestion, ExamStatus, ExamSubmission, QuestionTestCase


class Command(BaseCommand):
    help = "Count legacy draft questions and dependent rows. Pass --apply to clear them locally."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true")

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.LOCAL_TESTING or connection.vendor != "sqlite":
            raise CommandError("Run this command against the local development SQLite database.")
        exams = Exam.objects.filter(status=ExamStatus.DRAFT, authoring_version=1)
        exam_ids = list(exams.select_for_update().values_list("pk", flat=True))
        questions = ExamQuestion.objects.filter(exam_id__in=exam_ids, definition__isnull=True)
        for label, rows in (
            ("questions", questions),
            ("test cases", QuestionTestCase.objects.filter(question__in=questions)),
            ("student drafts", ExamDraft.objects.filter(question__in=questions)),
            ("submissions", ExamSubmission.objects.filter(question__in=questions)),
        ):
            self.stdout.write(f"{label}: {rows.count()}")
        if options["apply"]:
            deleted, _ = questions.delete()
            switched = exams.filter(pk__in=exam_ids).update(authoring_version=VERSION)
            self.stdout.write(f"Deleted {deleted} rows. Switched {switched} draft exams.")
