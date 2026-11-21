# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Record browser feedback and manual verdicts on exam answers."""


from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('exams', '0012_remove_gradeattempt_exams_grade_partici_3e3072_idx_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='examdraft',
            name='browser_check',
            field=models.CharField(choices=[('unchecked', 'Unchecked'), ('passed', 'All passed'), ('failed', 'Some failed'), ('error', 'Couldn’t run'), ('no_cases', 'No visible tests')], default='unchecked', max_length=12),
        ),
        migrations.AddField(
            model_name='examsubmission',
            name='browser_check',
            field=models.CharField(choices=[('unchecked', 'Unchecked'), ('passed', 'All passed'), ('failed', 'Some failed'), ('error', 'Couldn’t run'), ('no_cases', 'No visible tests')], default='unchecked', max_length=12),
        ),
        migrations.AddField(
            model_name='examsubmission',
            name='verdict',
            field=models.CharField(choices=[('pending', 'Pending review'), ('correct', 'Correct'), ('incorrect', 'Incorrect')], default='pending', max_length=10),
        ),
    ]
