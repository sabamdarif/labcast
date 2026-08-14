# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
from django.contrib import admin

from .models import Attendance


@admin.register(Attendance)
class AttendanceAdmin(admin.ModelAdmin):
    list_display = ("name", "roll_number", "machine_number", "lab_class", "joined_at", "left_at")
    list_filter = ("lab_class", "left_at")
    search_fields = ("name", "roll_number", "machine_number")
