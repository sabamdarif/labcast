# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Create a verified account for local development."""

from allauth.account.models import EmailAddress
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email
from django.db import transaction

from accounts.models import User


class Command(BaseCommand):
    help = "Create or update a local test teacher account (DEBUG only)."

    def add_arguments(self, parser):
        parser.add_argument("--username", required=True, help="Teacher's login username.")
        parser.add_argument("--email", required=True, help="Teacher's sign-in email.")
        parser.add_argument("--password", required=True, help="Teacher's password.")

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("Use an operator invitation outside local development.")
        username = options["username"].strip()
        password = options["password"]
        email = options["email"].strip().lower()

        if not username:
            raise CommandError("--username must not be empty.")
        if not password:
            raise CommandError("--password must not be empty.")
        try:
            validate_email(email)
        except ValidationError as error:
            raise CommandError("Enter a valid email address.") from error
        if User.objects.filter(email__iexact=email).exclude(username=username).exists():
            raise CommandError("That email belongs to another user.")

        user, created = User.objects.get_or_create(username=username)
        user.is_teacher = True
        user.email = email
        user.set_password(password)
        user.save(update_fields=["is_teacher", "password", "email"])
        EmailAddress.objects.filter(user=user).exclude(email=email).delete()
        EmailAddress.objects.update_or_create(
            user=user, email=email, defaults={"primary": True, "verified": True},
        )

        verb = "Created" if created else "Updated"
        self.stdout.write(self.style.SUCCESS(f"{verb} teacher account: {username}"))
        self.stdout.write("  Use the email address to sign in on the teacher tab.")
