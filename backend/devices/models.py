# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
# SPDX-FileCopyrightText: 2026 DEV_Faizan <238895052+faizanfatmi@users.noreply.github.com>
import hashlib
import logging
import secrets
from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone

logger = logging.getLogger(__name__)


class DeviceStatus(models.TextChoices):
    PENDING = "PENDING", "Pending approval"
    APPROVED = "APPROVED", "Approved"
    REJECTED = "REJECTED", "Rejected"
    BLOCKED = "BLOCKED", "Temporarily blocked"
    REVOKED = "REVOKED", "Revoked"


class DeviceRole(models.TextChoices):
    STUDENT = "STUDENT", "Student device"
    TEACHER = "TEACHER", "Teacher device"


class Device(models.Model):
    """
    A machine that joins classes. Identity is the PAT cookie; the IP is only
    consulted on first contact to match a teacher-enrolled lab device (or to
    register a teacher device). A Device carries no persistent person — students
    provide name/roll/machine/OS on join (Attendance), and the last-known values
    are cached here purely to pre-fill the next join form.
    """

    hostname = models.CharField(max_length=100, blank=True, default="")
    last_seen_ip = models.GenericIPAddressField(
        protocol="both",
        db_index=True,
        blank=True,
        null=True,
        help_text="IP the device was first (or last) seen from. Not used as identity.",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="teacher_devices",
        help_text="Teacher account linked to this device at registration.",
    )
    role = models.CharField(
        max_length=10,
        choices=DeviceRole.choices,
        default=DeviceRole.STUDENT,
        db_index=True,
    )
    status = models.CharField(
        max_length=10,
        choices=DeviceStatus.choices,
        default=DeviceStatus.PENDING,
        db_index=True,
    )
    # Anti-spam tiering: a teacher-enrolled lab device auto-unblocks at midnight
    # after an anti-spam block; an unknown device's block persists.
    is_known_lab = models.BooleanField(default=False)
    # Last-known identity, cached for pre-fill on join. Never authoritative.
    name = models.CharField(max_length=200, blank=True, default="")
    roll_number = models.CharField(max_length=50, blank=True, default="")
    machine_number = models.CharField(max_length=50, blank=True, default="")
    os = models.CharField(max_length=32, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        label = self.hostname or self.last_seen_ip or f"device-{self.pk}"
        return f"{label} [{self.status}]"

    @property
    def is_authorized(self) -> bool:
        return self.status == DeviceStatus.APPROVED

    def cache_identity(self, name: str, roll: str, machine: str, os: str) -> None:
        """Store last-known identity so the next join form can be pre-filled."""
        self.name = name
        self.roll_number = roll
        self.machine_number = machine
        self.os = os
        self.save(update_fields=["name", "roll_number", "machine_number", "os"])

    def clear_identity(self) -> None:
        """Drop cached identity (used on reject so the next ask is entered fresh)."""
        self.name = ""
        self.roll_number = ""
        self.machine_number = ""
        self.os = ""
        self.save(update_fields=["name", "roll_number", "machine_number", "os"])


def hash_pat(raw_token: str) -> str:
    """
    SHA-256 digest of a PAT — the only form the database ever holds.

    Plain SHA-256, not a password KDF: the input is a 256-bit CSPRNG value, so
    there is no guessable keyspace for stretching to defend.
    """
    return hashlib.sha256(raw_token.encode()).hexdigest()


class DeviceToken(models.Model):
    """
    A PAT — the long-term identity of a *device*, never of a person.

    The raw token exists only in the client's cookie; the database keeps its
    SHA-256 digest. A valid PAT *identifies* a device; it does not authorize it —
    callers still owe the device-status, block and class-permission checks.

    Unlike the old design, the PAT is not hard-locked to one IP: a student's own
    device may roam (DHCP), so identity is the PAT, not the address. `ip_address`
    is recorded for audit but is NOT enforced in `validate()`.
    """

    device = models.ForeignKey(Device, on_delete=models.CASCADE, related_name="tokens")
    token_hash = models.CharField(max_length=64, unique=True)
    ip_address = models.GenericIPAddressField(
        protocol="both",
        null=True,
        blank=True,
        help_text="IP the token was first issued for (audit only, not enforced).",
    )
    issued_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-issued_at"]

    def __str__(self) -> str:
        state = "active" if self.is_active else "inactive"
        return f"PAT {self.device_id} [{state}]"

    @property
    def is_active(self) -> bool:
        return self.revoked_at is None and self.expires_at > timezone.now()

    def revoke(self) -> None:
        if self.revoked_at is None:
            self.revoked_at = timezone.now()
            self.save(update_fields=["revoked_at"])

    @classmethod
    def revoke_for(cls, device: Device) -> int:
        """Kill every live PAT the device holds. Returns how many were revoked."""
        return cls.objects.filter(device=device, revoked_at__isnull=True).update(
            revoked_at=timezone.now()
        )

    @classmethod
    def issue(cls, device: Device, ip_address: str | None = None) -> str:
        """
        Mint a PAT for a device, replacing any it already holds.

        Returns the raw token — the one moment it exists server-side. The caller
        must put it straight into the response cookie and keep no other copy.
        """
        cls.revoke_for(device)
        raw_token = secrets.token_urlsafe(32)
        cls.objects.create(
            device=device,
            token_hash=hash_pat(raw_token),
            ip_address=ip_address,
            expires_at=timezone.now() + timedelta(days=settings.PAT_LIFETIME_DAYS),
        )
        return raw_token

    @classmethod
    def validate(cls, raw_token: str) -> "DeviceToken | None":
        """Return the live PAT matching raw_token, else None.

        IP is deliberately not compared — identity is the PAT, so a device may
        move networks and stay the same machine.
        """
        if not raw_token:
            return None
        digest = hash_pat(raw_token)
        token = cls.objects.select_related("device").filter(token_hash=digest).first()
        if token is None:
            return None
        if not secrets.compare_digest(token.token_hash, digest):
            return None
        if not token.is_active:
            return None
        return token


class AccessRequestStatus(models.TextChoices):
    PENDING = "PENDING", "Pending"
    APPROVED = "APPROVED", "Approved"
    REJECTED = "REJECTED", "Rejected"
    BLOCKED = "BLOCKED", "Blocked"
    EXPIRED = "EXPIRED", "Expired"


class AccessRequest(models.Model):
    """
    An 'Ask To Join' from a device for a specific class. One live request per
    device per class. Identity is stored on the Device, not here.
    """

    device = models.ForeignKey(Device, on_delete=models.CASCADE, related_name="access_requests")
    lab_class = models.ForeignKey(
        "classes.LabClass",
        on_delete=models.CASCADE,
        related_name="access_requests",
    )
    ip_address = models.GenericIPAddressField(protocol="both", null=True, blank=True)
    status = models.CharField(
        max_length=10,
        choices=AccessRequestStatus.choices,
        default=AccessRequestStatus.PENDING,
        db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="resolved_requests",
    )

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Request {self.device_id} -> {self.lab_class_id} [{self.status}]"

    def approve(self, teacher) -> None:
        self.status = AccessRequestStatus.APPROVED
        self.resolved_at = timezone.now()
        self.resolved_by = teacher
        self.save(update_fields=["status", "resolved_at", "resolved_by"])
        self.device.status = DeviceStatus.APPROVED
        self.device.save(update_fields=["status"])

    def reject(self, teacher) -> None:
        """Deny this request but let the device ask again: back to PENDING,
        cached identity cleared so the next ask is entered fresh."""
        self.status = AccessRequestStatus.REJECTED
        self.resolved_at = timezone.now()
        self.resolved_by = teacher
        self.save(update_fields=["status", "resolved_at", "resolved_by"])
        if self.device.status != DeviceStatus.BLOCKED:
            self.device.status = DeviceStatus.PENDING
            self.device.save(update_fields=["status"])
        self.device.clear_identity()
