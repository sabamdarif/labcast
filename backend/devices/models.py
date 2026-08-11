# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import models
from django.utils import timezone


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
