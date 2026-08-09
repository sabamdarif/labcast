# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Student, User


@admin.register(User)
class LabCastUserAdmin(UserAdmin):
    list_display = ("username", "email", "is_teacher", "is_staff", "is_active")
    list_filter = ("is_teacher", "is_staff", "is_active")
    fieldsets = UserAdmin.fieldsets + (("LabCast", {"fields": ("is_teacher",)}),)  # type: ignore[operator,assignment]
    add_fieldsets = UserAdmin.add_fieldsets + (("LabCast", {"fields": ("is_teacher",)}),)  # type: ignore[operator,assignment]


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ("name", "student_id", "created_at")
    search_fields = ("name", "student_id")
    readonly_fields = ("created_at",)
