# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Report legacy email problems without changing account or classroom data."""

from allauth.account.models import EmailAddress
from django.core.management.base import BaseCommand
from django.db.models import Count
from django.db.models.functions import Lower

from accounts.models import User


class Command(BaseCommand):
    help = "Report missing, duplicate, and unverified teacher emails without changing data."

    def handle(self, *args, **options):
        teachers = User.objects.filter(is_teacher=True)
        for user in teachers.order_by("pk"):
            if not user.email:
                self.stdout.write(f"missing_email user_id={user.pk}")
            elif not EmailAddress.objects.filter(
                user=user, email__iexact=user.email, verified=True,
            ).exists():
                self.stdout.write(f"unverified_email user_id={user.pk}")
        for entry in User.objects.exclude(email="").values(email_lower=Lower("email")).annotate(
            count=Count("pk"),
        ).filter(count__gt=1):
            self.stdout.write(f"duplicate_email {entry['email_lower']} accounts={entry['count']}")
        self.stdout.write("Verification provenance is not recorded. No accounts changed.")
