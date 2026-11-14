# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Update the classes schema for private rooms and verified exams."""

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('classes', '0003_classquestion_classtestcase_classquestionsubmission'),
        ('exams', '0009_examparticipant_leave_count_and_more'),
    ]

    operations = [
        migrations.CreateModel(
            name='GuestAdmission',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('digest', models.CharField(max_length=64, unique=True)),
                ('owner', models.CharField(blank=True, max_length=64)),
                ('exam', models.ForeignKey(null=True, on_delete=django.db.models.deletion.CASCADE, to='exams.exam')),
                ('lab_class', models.ForeignKey(null=True, on_delete=django.db.models.deletion.CASCADE, to='classes.labclass')),
                ('student', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to='classes.batchstudent')),
            ],
            options={
                'constraints': [models.CheckConstraint(condition=models.Q(models.Q(('exam__isnull', True), ('lab_class__isnull', False)), models.Q(('exam__isnull', False), ('lab_class__isnull', True)), _connector='OR'), name='guest_admission_one_room'), models.UniqueConstraint(fields=('lab_class', 'student'), name='guest_admission_one_class_student'), models.UniqueConstraint(fields=('exam', 'student'), name='guest_admission_one_exam_student')],
            },
        ),
    ]
