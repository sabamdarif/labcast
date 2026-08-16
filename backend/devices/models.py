# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
# SPDX-FileCopyrightText: 2026 DEV_Faizan <238895052+faizanfatmi@users.noreply.github.com>
import hashlib
import logging
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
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
    A student computer. Identity established by MAC + IP at enrollment.
    Status drives the entire authorization chain.

    A Device has no persistent owner. Students use whatever machine is free, so
    name/roll/machine are collected per-join on Attendance (Phase 9), never here.
    """

    hostname = models.CharField(
        max_length=100,
        blank=True,
        default="",
        help_text="Reported hostname or user-supplied label.",
    )
    mac_address = models.CharField(
        max_length=17,
        blank=True,
        default="",
        db_index=True,
        help_text="MAC address in XX:XX:XX:XX:XX:XX format. Empty until captured at enrollment.",
    )
    last_seen_ip = models.GenericIPAddressField(
        protocol="both",
        db_index=True,
        help_text="Most recent IP seen by Django. Updated on every request.",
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
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        label = self.hostname or self.last_seen_ip
        return f"{label} [{self.status}]"

    @property
    def is_authorized(self) -> bool:
        return self.status == DeviceStatus.APPROVED


def hash_pat(raw_token: str) -> str:
    """
    SHA-256 digest of a PAT — the only form the database ever holds.

    Plain SHA-256, not a password KDF: the input is a 256-bit CSPRNG value, so there
    is no guessable keyspace for stretching to defend (master_plan.md §9).
    """
    return hashlib.sha256(raw_token.encode()).hexdigest()


class DeviceToken(models.Model):
    """
    A PAT — the long-term identity of a *device*, never of a person (R8).

    The raw token exists only in the client's cookie; the database keeps its SHA-256
    digest, so a database leak yields nothing replayable. Not a LiveKit token: that
    one is short-lived per-session media permission (master_plan.md §4).
    """

    device = models.ForeignKey(Device, on_delete=models.CASCADE, related_name="tokens")
    token_hash = models.CharField(
        max_length=64,
        unique=True,
        help_text="SHA-256 hex digest of the token. The raw value is never stored.",
    )
    ip_address = models.GenericIPAddressField(
        protocol="both",
        help_text="Address the token is bound to. Presented from any other, it is rejected.",
    )
    issued_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-issued_at"]

    def __str__(self) -> str:
        state = "active" if self.is_active else "inactive"
        return f"PAT {self.ip_address} [{state}]"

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
    def issue(cls, device: Device, ip_address: str) -> str:
        """
        Mint a PAT for a device, bound to ip_address, replacing any it already holds.

        Returns the raw token — the one moment it exists server-side. The caller must
        put it straight into the response cookie and keep no other copy.
        """
        cls.revoke_for(device)
        raw_token = secrets.token_urlsafe(32)  # 32 bytes = 256 bits, CSPRNG
        cls.objects.create(
            device=device,
            token_hash=hash_pat(raw_token),
            ip_address=ip_address,
            expires_at=timezone.now() + timedelta(days=settings.PAT_LIFETIME_DAYS),
        )
        return raw_token

    @classmethod
    def validate(cls, raw_token: str, ip_address: str) -> "DeviceToken | None":
        """
        Return the live PAT matching raw_token at ip_address, else None.

        Token-level checks only. A valid PAT *identifies* a device; it does not
        authorize it — callers still owe the device-status, block and class-permission
        checks (master_plan.md §5). Keeping status out of here is deliberate: Phase 6
        has to be able to identify a blocked device in order to show the teacher whose
        it is.
        """
        if not raw_token:
            return None
        digest = hash_pat(raw_token)
        token = cls.objects.select_related("device").filter(token_hash=digest).first()
        if token is None:
            return None
        # The indexed column holds the digest, not the secret, so the lookup above
        # leaks nothing usable; this is the timing-safe comparison R16 requires.
        if not secrets.compare_digest(token.token_hash, digest):
            return None
        if not token.is_active:
            return None
        if token.ip_address != ip_address:
            logger.warning(
                "PAT for device %s presented from %s, bound to %s — rejected.",
                token.device.pk,  # already loaded by select_related, so this is free
                ip_address,
                token.ip_address,
            )
            # Local import: security.models imports this module, so a top-level
            # import here would cycle the two apps.
            from security.events import log_event

            log_event("pat_ip_mismatch", ip_address, token.device, f"bound to {token.ip_address}")
            return None
        return token


class RegisteredIP(models.Model):
    """
    Teacher-maintained list of known lab machines. Drives tiered block expiry
    (Phase 6): registered IPs auto-unblock at midnight; unregistered ones persist.
    """

    ip_address = models.GenericIPAddressField(protocol="both", unique=True)
    label = models.CharField(
        max_length=100,
        blank=True,
        default="",
        help_text="Optional label, e.g. 'Lab 3 Row 2 Seat 4'.",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="registered_ips",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["ip_address"]

    def __str__(self) -> str:
        return self.ip_address


class AccessRequestStatus(models.TextChoices):
    PENDING = "PENDING", "Pending"
    APPROVED = "APPROVED", "Approved"
    REJECTED = "REJECTED", "Rejected"
    BLOCKED = "BLOCKED", "Blocked"
    EXPIRED = "EXPIRED", "Expired"
    REVOKED = "REVOKED", "Revoked"


class AccessRequest(models.Model):
    """
    Enrollment request from a device seeking LAN access approval.
    One active request per device at a time — duplicates are blocked in the view.
    """

    device = models.ForeignKey(Device, on_delete=models.CASCADE, related_name="access_requests")
    ip_address = models.GenericIPAddressField(protocol="both")
    status = models.CharField(
        max_length=10,
        choices=AccessRequestStatus.choices,
        default=AccessRequestStatus.PENDING,
        db_index=True,
    )
    notes = models.TextField(blank=True, default="")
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
        return f"Request {self.ip_address} [{self.status}]"

    def approve(self, teacher: "get_user_model()") -> None:  # type: ignore[valid-type]
        self.status = AccessRequestStatus.APPROVED
        self.resolved_at = timezone.now()
        self.resolved_by = teacher  # type: ignore[assignment]
        self.save(update_fields=["status", "resolved_at", "resolved_by"])
        self.device.status = DeviceStatus.APPROVED
        self.device.save(update_fields=["status"])

    def reject(self, teacher: "get_user_model()") -> None:  # type: ignore[valid-type]
        self.status = AccessRequestStatus.REJECTED
        self.resolved_at = timezone.now()
        self.resolved_by = teacher  # type: ignore[assignment]
        self.save(update_fields=["status", "resolved_at", "resolved_by"])
        self.device.status = DeviceStatus.REJECTED
        self.device.save(update_fields=["status"])
        # A rejection has to take the identity away, not just the status. `validate()`
        # deliberately ignores device status, so a PAT left live here would keep
        # identifying the device — and would still be live if the device is later
        # re-approved, defeating the fresh mint that approval is supposed to trigger.
        DeviceToken.revoke_for(self.device)
