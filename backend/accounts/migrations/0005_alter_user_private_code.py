# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Restore teacher private passcode help text for student access."""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0004_alter_user_private_code'),
    ]

    operations = [
        migrations.AlterField(
            model_name='user',
            name='private_code',
            field=models.CharField(
                blank=True,
                db_index=True,
                default='',
                help_text='6-character teacher passcode for student access.',
                max_length=8,
            ),
        ),
    ]
