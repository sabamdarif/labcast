# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
from datetime import datetime, time, timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone

from devices.models import (
    AccessRequest,
    AccessRequestStatus,
    Device,
    DeviceStatus,
    DeviceToken,
)
from security.events import log_event


def _next_local_midnight() -> datetime:
    """Next 00:00 server-local — the daily auto-unblock moment for known-lab devices."""
    return timezone.make_aware(datetime.combine(timezone.localdate() + timedelta(days=1), time.min))


class BlockRecord(models.Model):
    """
    A temporary block on a device. Expiry is tiered: an anti-spam block on a
    teacher-enrolled lab device lifts at the next server-local midnight; any other
    block stays until a teacher lifts it. A block is active while `expires_at` is
    NULL or in the future.
    """

    device = models.ForeignKey(Device, on_delete=models.CASCADE, related_name="blocks")
    ip_address = models.GenericIPAddressField(
        protocol="both", null=True, blank=True, help_text="Address at time of block (audit)."
    )
    reason = models.CharField(max_length=200, blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="issued_blocks",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    # NULL = indefinite (manual block, or anti-spam on an unknown device).
    expires_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        expiry = self.expires_at if self.expires_at else "indefinite"
        return f"Block {self.device_id} [{expiry}]"

    @classmethod
    def block(cls, device, ip_address, reason, created_by=None, tiered=True):
        """
        Block a device: status BLOCKED, PAT revoked, live requests marked BLOCKED.
        `tiered` marks this as an anti-spam block; known-lab devices auto-unblock
        at midnight, unknown ones persist until a teacher lifts them.
        """
        device.status = DeviceStatus.BLOCKED
        device.save(update_fields=["status"])
        DeviceToken.revoke_for(device)
        AccessRequest.objects.filter(
            device=device,
            status__in=[AccessRequestStatus.PENDING, AccessRequestStatus.APPROVED],
        ).update(status=AccessRequestStatus.BLOCKED)
        expires_at = _next_local_midnight() if (tiered and device.is_known_lab) else None
        record = cls.objects.create(
            device=device,
            ip_address=ip_address,
            reason=reason,
            created_by=created_by,
            expires_at=expires_at,
        )
        log_event("device_blocked", ip_address, device, reason)
        return record

    @classmethod
    def active_for(cls, device):
        """The device's current block, or None. Expiry is lazy — the first read
        after `expires_at` passes lifts the block (no scheduled job)."""
        record = cls.objects.filter(device=device).first()
        if record is None:
            return None
        if record.expires_at is not None and record.expires_at <= timezone.now():
            record.lift(detail="auto-expired")
            return None
        return record

    @classmethod
    def lift_for(cls, device, detail=""):
        """Lift whatever is blocking `device`."""
        record = cls.objects.filter(device=device).first()
        if record is not None:
            record.lift(detail=detail)
        else:
            if device.status == DeviceStatus.BLOCKED:
                device.status = DeviceStatus.PENDING
                device.save(update_fields=["status"])
            log_event("device_unblocked", device.last_seen_ip, device, detail)

    def lift(self, detail=""):
        """Lift the block and put the device back to PENDING — it must re-join/ask."""
        self.expires_at = timezone.now()
        self.save(update_fields=["expires_at"])
        if self.device.status == DeviceStatus.BLOCKED:
            self.device.status = DeviceStatus.PENDING
            self.device.save(update_fields=["status"])
        log_event("device_unblocked", self.ip_address, self.device, detail)


class SecurityEvent(models.Model):
    """Audit trail for authorization-relevant events."""

    event_type = models.CharField(max_length=50, db_index=True)
    device = models.ForeignKey(
        Device,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="security_events",
    )
    ip_address = models.GenericIPAddressField(protocol="both", null=True, blank=True)
    detail = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.event_type} {self.ip_address or ''} @ {self.created_at}"
