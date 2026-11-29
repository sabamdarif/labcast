# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Keep exam publication state and line feedback."""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("exams", "0014_exam_authoring")]
    operations = [
        migrations.AddField(
            model_name="examparticipant", name="review_revision",
            field=models.PositiveIntegerField(default=0),
        ),
        migrations.AddField(
            model_name="examparticipant", name="review_published",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="examsubmission", name="line_comments",
            field=models.JSONField(blank=True, default=list),
        ),
    ]
