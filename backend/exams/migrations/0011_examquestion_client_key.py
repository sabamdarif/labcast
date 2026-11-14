# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Remember draft creation keys so a lost response cannot duplicate a question."""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('exams', '0010_examquestion_revision_examsubmission_verified_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='examquestion',
            name='client_key',
            field=models.UUIDField(blank=True, editable=False, null=True, unique=True),
        ),
    ]
