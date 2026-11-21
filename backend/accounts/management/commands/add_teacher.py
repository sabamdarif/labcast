# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Reject the retired verification-bypassing provisioning command."""

from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Retired: use public signup or an operator invitation."

    def handle(self, *args, **options):
        raise CommandError(
            "Use /accounts/signup/ or an operator invitation to verify email ownership."
        )
