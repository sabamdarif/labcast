# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
from django.contrib import admin

from .models import AccessRequest, Device, DeviceStatus, RegisteredIP


@admin.register(Device)
class DeviceAdmin(admin.ModelAdmin):
    list_display = ("hostname", "last_seen_ip", "mac_address", "role", "status", "created_at")
    list_filter = ("status", "role")
    search_fields = ("hostname", "last_seen_ip", "mac_address")
    readonly_fields = ("created_at", "updated_at")
    actions = ["approve_devices", "block_devices"]

    @admin.action(description="Approve selected devices")
    def approve_devices(self, request, queryset):
        queryset.update(status=DeviceStatus.APPROVED)

    @admin.action(description="Block selected devices")
    def block_devices(self, request, queryset):
        queryset.update(status=DeviceStatus.BLOCKED)


@admin.register(RegisteredIP)
class RegisteredIPAdmin(admin.ModelAdmin):
    list_display = ("ip_address", "label", "created_by", "created_at")
    search_fields = ("ip_address", "label")
    readonly_fields = ("created_at",)


@admin.register(AccessRequest)
class AccessRequestAdmin(admin.ModelAdmin):
    list_display = ("ip_address", "device", "status", "created_at", "resolved_by")
    list_filter = ("status",)
    search_fields = ("ip_address",)
    readonly_fields = ("created_at", "resolved_at")

