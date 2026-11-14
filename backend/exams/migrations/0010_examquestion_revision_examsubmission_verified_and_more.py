# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Update the exams schema for private rooms and verified exams."""

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('classes', '0004_guestadmission'),
        ('exams', '0009_examparticipant_leave_count_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='examquestion',
            name='revision',
            field=models.PositiveIntegerField(default=1),
        ),
        migrations.AddField(
            model_name='examsubmission',
            name='verified',
            field=models.BooleanField(default=False),
        ),
        migrations.AlterField(
            model_name='examparticipant',
            name='student',
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='exam_participations', to='classes.batchstudent'),
        ),
        migrations.CreateModel(
            name='ExamDraft',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('language', models.CharField(max_length=20)),
                ('code', models.TextField()),
                ('participant', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='drafts', to='exams.examparticipant')),
                ('question', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to='exams.examquestion')),
            ],
            options={
                'constraints': [models.UniqueConstraint(fields=('participant', 'question'), name='unique_exam_draft')],
            },
        ),
        migrations.CreateModel(
            name='GradeAttempt',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('request_id', models.UUIDField(editable=False, unique=True)),
                ('language', models.CharField(max_length=20)),
                ('code', models.TextField()),
                ('samples_only', models.BooleanField(default=False)),
                ('status', models.CharField(choices=[('queued', 'Queued'), ('running', 'Running'), ('graded', 'Graded'), ('error', 'Grader unavailable')], default='queued', max_length=12)),
                ('results', models.JSONField(default=list)),
                ('passed', models.BooleanField(default=False)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('participant', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to='exams.examparticipant')),
                ('question', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to='exams.examquestion')),
            ],
            options={
                'indexes': [models.Index(fields=['participant', 'question', '-id'], name='exams_grade_partici_3e3072_idx')],
            },
        ),
    ]
