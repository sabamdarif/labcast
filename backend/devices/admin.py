# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
from django.contrib import admin

from .models import Device, DeviceStatus


@admin.register(Device)
class DeviceAdmin(admin.ModelAdmin):
    list_display = ("hostname", "last_seen_ip", "mac_address", "student", "status", "created_at")
    list_filter = ("status",)
    search_fields = ("hostname", "last_seen_ip", "mac_address")
    readonly_fields = ("created_at", "updated_at")
    actions = ["approve_devices", "block_devices"]

    @admin.action(description="Approve selected devices")
    def approve_devices(self, request, queryset):
        queryset.update(status=DeviceStatus.APPROVED)

    @admin.action(description="Block selected devices")
    def block_devices(self, request, queryset):
        queryset.update(status=DeviceStatus.BLOCKED)
