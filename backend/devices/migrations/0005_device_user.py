# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("devices", "0004_devicetoken"),
    ]

    operations = [
        migrations.AddField(
            model_name="device",
            name="user",
            field=models.ForeignKey(
                blank=True,
                help_text="Teacher account linked to this device at registration.",
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="teacher_devices",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
    ]
