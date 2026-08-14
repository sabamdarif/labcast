# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path

admin.site.site_header = "LabCast Administration"
admin.site.site_title = "LabCast Admin"
admin.site.index_title = "Site Management"


def health_check(request):
    """Health-check endpoint for orchestration."""
    return JsonResponse({"status": "ok", "service": "labcast-django"})


urlpatterns = [
    path("health/", health_check, name="health"),
    path("admin/", admin.site.urls),
    path("accounts/", include("accounts.urls", namespace="accounts")),
    path("dashboard/", include("accounts.dashboard_urls")),
    path("", include("devices.urls", namespace="devices")),
    path("admin-panel/", include("devices.admin_urls", namespace="admin_panel")),
    path("", include("classes.urls")),
    path("", include("broadcast.urls", namespace="broadcast")),
]
