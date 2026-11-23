# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Route account flows, classroom services, and orchestration health checks."""

from django.conf import settings
from django.core.cache import cache
from django.db import connection
from django.http import JsonResponse
from django.templatetags.static import static
from django.urls import include, path
from django.views.generic.base import RedirectView

from accounts.views import (
    AccountRecoveryCodesView,
    AccountSessionsView,
    RootRedirectView,
    TeacherSignupView,
    UnifiedLoginView,
)
from classes.views import ClassMonitorEvents, ClassStudentEvents
from exams.views import ExamMonitorEvents, ExamStudentEvents


def health_check(request):
    """Health-check endpoint for orchestration."""
    return JsonResponse({"status": "ok", "service": "labcast-django"})


def ready_check(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        cache.set("readiness", True, timeout=5)
        if cache.get("readiness") is not True:
            raise RuntimeError("Cache readiness check failed")
    except Exception:
        return JsonResponse({"status": "unavailable"}, status=503)
    return JsonResponse({"status": "ready"})


urlpatterns = [
    path("room-events/class/<code>/student/", ClassStudentEvents.as_view(), name="class-events"),
    path(
        "room-events/class/<code>/teacher/", ClassMonitorEvents.as_view(),
        name="class-monitor-events",
    ),
    path("room-events/exam/<code>/student/", ExamStudentEvents.as_view(), name="exam-events"),
    path(
        "room-events/exam/<int:pk>/teacher/", ExamMonitorEvents.as_view(),
        name="exam-monitor-events",
    ),
    path("favicon.ico", RedirectView.as_view(url=static("images/favicon.ico"), permanent=True)),
    path("health/", health_check, name="health"),
    path("ready/", ready_check, name="ready"),
    path("accounts/", include("accounts.urls", namespace="accounts")),
    path("accounts/auth/login/", UnifiedLoginView.as_view(), name="account_login"),
    path("accounts/auth/signup/", TeacherSignupView.as_view(), name="account_signup"),
    path("accounts/auth/sessions/", AccountSessionsView.as_view()),
    path("accounts/auth/2fa/recovery-codes/", AccountRecoveryCodesView.as_view()),
    path("accounts/auth/", include("allauth.urls")),
    path("students/", include("accounts.student_urls")),
    path("dashboard/", include("accounts.dashboard_urls")),
    path("", include("exams.urls", namespace="exams")),
    path("", include("classes.urls")),
    path("", include("broadcast.urls", namespace="broadcast")),
    path("", RootRedirectView.as_view(), name="root"),
]

if settings.BROWSER_RELOAD:
    urlpatterns.insert(0, path("__reload__/", include("django_browser_reload.urls")))
