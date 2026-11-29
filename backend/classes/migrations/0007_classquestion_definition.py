# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Store versioned practice definitions alongside existing class questions."""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('classes', '0006_labclass_challenge_revision'),
    ]

    operations = [
        migrations.AddField(
            model_name='classquestion',
            name='client_key',
            field=models.UUIDField(blank=True, editable=False, null=True, unique=True),
        ),
        migrations.AddField(
            model_name='classquestion',
            name='definition',
            field=models.JSONField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='classquestion',
            name='revision',
            field=models.PositiveIntegerField(default=1),
        ),
    ]
