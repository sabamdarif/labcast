# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Add versioned authoring alongside historical exam questions."""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("exams", "0013_examdraft_browser_check_examsubmission_browser_check_and_more")]

    operations = [
        migrations.AddField(
            model_name="exam",
            name="authoring_version",
            field=models.PositiveSmallIntegerField(default=1),
        ),
        migrations.AddField(
            model_name="examquestion",
            name="definition",
            field=models.JSONField(blank=True, null=True),
        ),
    ]
