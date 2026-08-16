# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
from django.core.management.base import BaseCommand, CommandError

from accounts.models import User


class Command(BaseCommand):
    help = "Create or update a teacher account, optionally registering their device IP."

    def add_arguments(self, parser):
        parser.add_argument("--username", required=True, help="Teacher's login username.")
        parser.add_argument("--password", required=True, help="Teacher's password.")
        parser.add_argument(
            "--ip",
            default="",
            metavar="IP",
            help="Teacher's device IP address. If provided, registers it as a teacher device.",
        )
        parser.add_argument(
            "--label",
            default="",
            metavar="LABEL",
            help="Optional device label (used only when --ip is given).",
        )

    def handle(self, *args, **options):
        username = options["username"].strip()
        password = options["password"]
        ip = options["ip"].strip()
        label = options["label"].strip()

        # An empty username or password would create an account nobody can use.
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

        if ip:
            from devices.models import Device, DeviceRole, DeviceStatus

            device, dev_created = Device.objects.get_or_create(
                last_seen_ip=ip,
                defaults={"hostname": label, "status": DeviceStatus.APPROVED},
            )
            device.role = DeviceRole.TEACHER
            device.status = DeviceStatus.APPROVED
            device.user = user
            if label:
                device.hostname = label
            device.save(update_fields=["role", "status", "hostname", "user"])

            dev_verb = "Registered" if dev_created else "Updated"
            self.stdout.write(self.style.SUCCESS(f"{dev_verb} teacher device: {ip}"))
        else:
            self.stdout.write(
                "Tip: pass --ip <address> to also register the teacher's device at the same time."
            )
