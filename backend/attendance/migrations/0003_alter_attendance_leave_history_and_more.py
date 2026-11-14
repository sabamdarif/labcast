# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Update the attendance schema for private rooms and verified exams."""

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('attendance', '0002_attendance_is_kicked_attendance_leave_count_and_more'),
        ('classes', '0003_classquestion_classtestcase_classquestionsubmission'),
    ]

    operations = [
        migrations.AlterField(
            model_name='attendance',
            name='leave_history',
            field=models.JSONField(blank=True, default=list, help_text='Chronological list of leave periods with ISO timestamps and durations.'),
        ),
        migrations.AlterField(
            model_name='attendance',
            name='student',
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='attendance', to='classes.batchstudent'),
        ),
    ]
