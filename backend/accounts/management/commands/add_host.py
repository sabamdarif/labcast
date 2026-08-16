# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
from django.core.management.base import BaseCommand, CommandError

from accounts.models import User


class Command(BaseCommand):
    help = "Create or update a host (superuser) account for the LabCast admin panel."

    def add_arguments(self, parser):
        parser.add_argument("--username", required=True, help="Host's login username.")
        parser.add_argument("--password", required=True, help="Host's password.")
        parser.add_argument("--email", default="", metavar="EMAIL", help="Optional email address.")

    def handle(self, *args, **options):
        username = options["username"].strip()
        password = options["password"]
        email = options["email"].strip()

        if not username:
            raise CommandError("--username must not be empty.")
        if not password:
            raise CommandError("--password must not be empty.")

        user, created = User.objects.get_or_create(username=username)
        user.is_superuser = True
        user.is_staff = True
        user.set_password(password)
        if email:
            user.email = email
        user.save(update_fields=["is_superuser", "is_staff", "password", "email"])

        verb = "Created" if created else "Updated"
        self.stdout.write(self.style.SUCCESS(f"{verb} host account: {username}"))

