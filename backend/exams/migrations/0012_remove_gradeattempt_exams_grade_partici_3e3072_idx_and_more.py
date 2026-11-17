# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Remove grading attempts and test result flags from exam submissions."""

from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('exams', '0011_examquestion_client_key'),
    ]

    operations = [
        migrations.RemoveIndex(
            model_name='gradeattempt',
            name='exams_grade_partici_3e3072_idx',
        ),
        migrations.RemoveField(
            model_name='examsubmission',
            name='passed',
        ),
        migrations.RemoveField(
            model_name='examsubmission',
            name='test_results',
        ),
        migrations.RemoveField(
            model_name='examsubmission',
            name='verified',
        ),
        migrations.DeleteModel(
            name='GradeAttempt',
        ),
    ]
