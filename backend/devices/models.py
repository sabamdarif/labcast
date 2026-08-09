# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
from django.db import models


class DeviceStatus(models.TextChoices):
    PENDING = "PENDING", "Pending approval"
    APPROVED = "APPROVED", "Approved"
    REJECTED = "REJECTED", "Rejected"
    BLOCKED = "BLOCKED", "Temporarily blocked"
    REVOKED = "REVOKED", "Revoked"


class Device(models.Model):
    """
    A student computer. Identity established by MAC + IP at enrollment.
    Status drives the entire authorization chain.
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
    student = models.ForeignKey(
        "accounts.Student",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="devices",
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
