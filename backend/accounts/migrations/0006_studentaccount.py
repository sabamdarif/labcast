# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Add credentials for email-verified roster students."""


from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0005_alter_user_private_code'),
    ]

    operations = [
        migrations.CreateModel(
            name='StudentAccount',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('email', models.EmailField(max_length=254, unique=True)),
                ('password', models.CharField(max_length=128)),
                ('session_version', models.PositiveIntegerField(default=1)),
                ('reset_digest', models.CharField(blank=True, default='', max_length=64)),
                ('reset_expires_at', models.DateTimeField(blank=True, null=True)),
            ],
        ),
    ]
