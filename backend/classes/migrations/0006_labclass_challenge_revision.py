# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Track the last committed Live Challenge change for each class."""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('classes', '0005_studentsetupcode_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='labclass',
            name='challenge_revision',
            field=models.PositiveBigIntegerField(default=0),
        ),
    ]
