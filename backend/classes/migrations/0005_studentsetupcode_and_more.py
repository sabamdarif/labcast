# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Add roster activation, attendance snapshots, and historical challenge attempts."""


import django.db.models.deletion
import django.utils.timezone
from django.db import migrations, models


def migrate_attempts(apps, schema_editor):
    database = schema_editor.connection.alias
    submissions = apps.get_model("classes", "ClassQuestionSubmission").objects.using(database)
    attendance = apps.get_model("attendance", "Attendance").objects.using(database)
    submissions.update(
        student_id=models.Subquery(
            attendance.filter(pk=models.OuterRef("attendance_id")).values("student_id")[:1],
        ),
        browser_check=models.Case(
            models.When(passed=True, then=models.Value("passed")),
            default=models.Value("failed"),
        ),
    )
    questions = apps.get_model("classes", "ClassQuestion").objects.using(database)
    first_submission = submissions.filter(question_id=models.OuterRef("pk")).order_by(
        "submitted_at",
    ).values("submitted_at")[:1]
    questions.filter(published_at__isnull=True, submissions__isnull=False).update(
        published_at=models.Subquery(first_submission),
    )


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0006_studentaccount'),
        ('attendance', '0003_alter_attendance_leave_history_and_more'),
        ('classes', '0004_guestadmission'),
    ]

    operations = [
        migrations.CreateModel(
            name='StudentSetupCode',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('digest', models.CharField(max_length=64)),
                ('expires_at', models.DateTimeField()),
                ('attempts', models.PositiveSmallIntegerField(default=0)),
            ],
        ),
        migrations.AlterModelOptions(
            name='classquestionsubmission',
            options={'ordering': ['-submitted_at', '-pk']},
        ),
        migrations.RemoveConstraint(
            model_name='classquestionsubmission',
            name='unique_class_question_submission',
        ),
        migrations.AddField(
            model_name='batch',
            name='setup_token',
            field=models.CharField(blank=True, max_length=48, null=True, unique=True),
        ),
        migrations.AddField(
            model_name='batchstudent',
            name='account',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='enrollments', to='accounts.studentaccount'),
        ),
        migrations.AddField(
            model_name='batchstudent',
            name='email',
            field=models.EmailField(blank=True, default='', max_length=254),
        ),
        migrations.AddField(
            model_name='batchstudent',
            name='is_enrolled',
            field=models.BooleanField(default=True),
        ),
        migrations.AddField(
            model_name='classquestionsubmission',
            name='browser_check',
            field=models.CharField(choices=[('unchecked', 'Unchecked'), ('passed', 'All passed'), ('failed', 'Some failed'), ('error', 'Couldn’t run'), ('no_cases', 'No visible tests')], default='unchecked', max_length=12),
        ),
        migrations.AddField(
            model_name='classquestionsubmission',
            name='origin',
            field=models.CharField(choices=[('live', 'Live'), ('after_class', 'After class')], default='live', max_length=12),
        ),
        migrations.AddField(
            model_name='classquestionsubmission',
            name='request_id',
            field=models.UUIDField(null=True),
        ),
        migrations.AddField(
            model_name='classquestionsubmission',
            name='student',
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, related_name='challenge_attempts', to='classes.batchstudent'),
        ),
        migrations.AddField(
            model_name='classquestionsubmission',
            name='verdict',
            field=models.CharField(choices=[('pending', 'Pending review'), ('correct', 'Correct'), ('incorrect', 'Incorrect')], default='pending', max_length=10),
        ),
        migrations.AddField(
            model_name='labclass',
            name='enrolled_students',
            field=models.ManyToManyField(related_name='class_enrollments', to='classes.batchstudent'),
        ),
        migrations.AddField(
            model_name='labclass',
            name='roster_recorded',
            field=models.BooleanField(default=False),
        ),
        migrations.AlterField(
            model_name='classquestionsubmission',
            name='attendance',
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='question_submissions', to='attendance.attendance'),
        ),
        migrations.AlterField(
            model_name='classquestionsubmission',
            name='submitted_at',
            field=models.DateTimeField(default=django.utils.timezone.now),
        ),
        migrations.AddIndex(
            model_name='classquestionsubmission',
            index=models.Index(fields=['origin', '-submitted_at'], name='classes_cla_origin_c48ef1_idx'),
        ),
        migrations.AddConstraint(
            model_name='batchstudent',
            constraint=models.UniqueConstraint(condition=models.Q(('email', ''), _negated=True), fields=('batch', 'email'), name='unique_email_per_batch'),
        ),
        migrations.AddConstraint(
            model_name='classquestionsubmission',
            constraint=models.UniqueConstraint(fields=('student', 'question', 'request_id'), name='unique_challenge_attempt_request'),
        ),
        migrations.AddField(
            model_name='studentsetupcode',
            name='student',
            field=models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, to='classes.batchstudent'),
        ),
        migrations.RunPython(migrate_attempts),
        migrations.RemoveField(
            model_name='classquestionsubmission',
            name='passed',
        ),
    ]
