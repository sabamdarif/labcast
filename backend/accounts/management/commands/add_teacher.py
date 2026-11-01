# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
from django.core.management.base import BaseCommand, CommandError

from accounts.models import User


class Command(BaseCommand):
    help = "Create or update a teacher account."

    def add_arguments(self, parser):
        parser.add_argument("--username", required=True, help="Teacher's login username.")
        parser.add_argument("--password", required=True, help="Teacher's password.")

    def handle(self, *args, **options):
        username = options["username"].strip()
        password = options["password"]

        if not username:
            raise CommandError("--username must not be empty.")
        if not password:
            raise CommandError("--password must not be empty.")

        user, created = User.objects.get_or_create(username=username)
        user.is_teacher = True
        user.set_password(password)
        user.save(update_fields=["is_teacher", "password"])

        verb = "Created" if created else "Updated"
        self.stdout.write(self.style.SUCCESS(f"{verb} teacher account: {username}"))
        self.stdout.write("  Sign in at /accounts/login/ with the teacher tab.")
