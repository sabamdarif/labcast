# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
# SPDX-FileCopyrightText: 2026 DEV_Faizan <238895052+faizanfatmi@users.noreply.github.com>
"""
Yearly PAT lifecycle job (R9). Scheduled from cron in Phase 13.

Cleanup *is* the rotation. Deleting a dead PAT is all this has to do, because an
approved device with no usable PAT is issued a fresh one by
`DeviceDetectionMiddleware` on its next request. Nothing here has to mint, and nothing
has to watch the clock between runs — expiry is evaluated on read, matching the lazy
stance the block list takes in master_plan.md §4.
"""

from typing import Any

from django.core.management.base import BaseCommand
from django.db.models import Q
from django.utils import timezone

from devices.models import DeviceToken


class Command(BaseCommand):
    help = "Delete expired and revoked PATs. Approved devices re-mint on next request."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Report what would be deleted and delete nothing.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        dead = DeviceToken.objects.filter(
            Q(expires_at__lte=timezone.now()) | Q(revoked_at__isnull=False)
        )
        count = dead.count()
        if options["dry_run"]:
            self.stdout.write(f"{count} dead PAT(s) would be deleted.")
            return
        dead.delete()
        self.stdout.write(self.style.SUCCESS(f"Deleted {count} dead PAT(s)."))
