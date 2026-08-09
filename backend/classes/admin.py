# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
from django.contrib import admin

from .models import ClassStatus, LabClass


@admin.register(LabClass)
class LabClassAdmin(admin.ModelAdmin):
    list_display = ("name", "teacher", "status", "room_id", "created_at")
    list_filter = ("status",)
    search_fields = ("name", "teacher__username")
    readonly_fields = ("room_id", "created_at", "started_at", "ended_at")
    actions = ["start_classes", "end_classes"]

    @admin.action(description="Start selected classes")
    def start_classes(self, request, queryset):
        for cls in queryset.filter(status=ClassStatus.PENDING):
            cls.start()

    @admin.action(description="End selected classes")
    def end_classes(self, request, queryset):
        for cls in queryset.filter(status=ClassStatus.ACTIVE):
            cls.end()
