# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Create the first verified operator from an interactive management session."""

from getpass import getpass

from allauth.account.models import EmailAddress
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email
from django.db import transaction

from accounts.models import User


class Command(BaseCommand):
    help = "Create the first operator who can send teacher invitations."

    def add_arguments(self, parser):
        parser.add_argument("--email", required=True)

    def handle(self, *args, **options):
        email = options["email"].strip().lower()
        try:
            validate_email(email)
            password = getpass("Operator password: ")
            if password != getpass("Confirm password: "):
                raise CommandError("The passwords differ.")
            validate_password(password)
        except ValidationError as error:
            raise CommandError("; ".join(error.messages)) from error

        with transaction.atomic():
            if User.objects.filter(is_superuser=True).exists():
                raise CommandError("An operator already exists.")
            if User.objects.filter(email__iexact=email).exists():
                raise CommandError("This email is already in use.")
            user = User.objects.create_superuser(
                username="labcast-operator", email=email, password=password, is_teacher=True,
            )
            EmailAddress.objects.create(user=user, email=email, primary=True, verified=True)
        self.stdout.write("Operator created. Sign in with the verified email to send invitations.")
