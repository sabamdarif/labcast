# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
# SPDX-FileCopyrightText: 2026 DEV_Faizan <238895052+faizanfatmi@users.noreply.github.com>
from django.contrib import admin

from security.models import BlockRecord

from .models import AccessRequest, Device, DeviceStatus, DeviceToken, RegisteredIP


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
        # BlockRecord.block() sets status, revokes the PAT and marks live requests
        # BLOCKED in one place; a deliberate admin block is indefinite (tiered=False).
        for device in queryset:
            BlockRecord.block(
                device,
                device.last_seen_ip,
                "Admin block",
                created_by=getattr(request, "user", None),
                tiered=False,
            )


@admin.register(DeviceToken)
class DeviceTokenAdmin(admin.ModelAdmin):
    """
    Break-glass view of the PAT records (master_plan.md §9). Tokens are minted by the
    request path, never here — there is no raw value to hand out from an admin form.
    """

    list_display = ("device", "ip_address", "issued_at", "expires_at", "revoked_at")
    list_filter = ("device__role",)
    search_fields = ("device__hostname", "ip_address")
    readonly_fields = ("device", "token_hash", "ip_address", "issued_at", "expires_at")
    actions = ["revoke_tokens"]

    def has_add_permission(self, request) -> bool:
        return False

    @admin.action(description="Revoke selected PATs")
    def revoke_tokens(self, request, queryset):
        for token in queryset:
            token.revoke()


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
