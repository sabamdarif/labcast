# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
from django.contrib import admin

from .models import BlockRecord, SecurityEvent


@admin.register(BlockRecord)
class BlockRecordAdmin(admin.ModelAdmin):
    list_display = ("device", "ip_address", "reason", "created_by", "created_at", "expires_at")
    list_filter = ("created_at",)
    search_fields = ("ip_address", "reason")
    readonly_fields = ("created_at",)


@admin.register(SecurityEvent)
class SecurityEventAdmin(admin.ModelAdmin):
    list_display = ("event_type", "device", "ip_address", "created_at")
    list_filter = ("event_type",)
    search_fields = ("ip_address", "detail")
    readonly_fields = ("event_type", "device", "ip_address", "detail", "created_at")

    def has_add_permission(self, request) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False

    def has_delete_permission(self, request, obj=None) -> bool:
        return False
