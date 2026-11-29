# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Keep class review publication and preserve previously visible verdicts."""

from django.db import migrations, models


def preserve_feedback(apps, schema_editor):
    attempts = apps.get_model("classes", "ClassQuestionSubmission")
    attempts.objects.using(schema_editor.connection.alias).exclude(verdict="pending").update(
        legacy_feedback=True,
    )


class Migration(migrations.Migration):
    dependencies = [("classes", "0007_classquestion_definition")]
    operations = [
        migrations.AddField(
            model_name="classquestionsubmission", name="line_comments",
            field=models.JSONField(blank=True, default=list),
        ),
        migrations.AddField(
            model_name="classquestionsubmission", name="legacy_feedback",
            field=models.BooleanField(default=False),
        ),
        migrations.CreateModel(
            name="ClassSubmissionReview",
            fields=[
                ("id", models.BigAutoField(
                    auto_created=True, primary_key=True, serialize=False, verbose_name="ID",
                )),
                ("student_key", models.BigIntegerField()),
                ("origin", models.CharField(
                    choices=[("live", "Live"), ("after_class", "After class")], max_length=12,
                )),
                ("revision", models.PositiveIntegerField(default=0)),
                ("published", models.BooleanField(default=False)),
                ("lab_class", models.ForeignKey(on_delete=models.CASCADE, to="classes.labclass")),
            ],
            options={"constraints": [
                models.UniqueConstraint(
                    fields=("lab_class", "student_key", "origin"), name="unique_class_review",
                ),
            ]},
        ),
        migrations.RunPython(preserve_feedback, migrations.RunPython.noop),
    ]
