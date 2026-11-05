# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
from django.conf import settings
from django.http import JsonResponse
from django.templatetags.static import static
from django.urls import include, path
from django.views.generic.base import RedirectView

from accounts.views import RootRedirectView


def health_check(request):
    """Health-check endpoint for orchestration."""
    return JsonResponse({"status": "ok", "service": "labcast-django"})


urlpatterns = [
    path("favicon.ico", RedirectView.as_view(url=static("images/favicon.ico"), permanent=True)),
    path("health/", health_check, name="health"),
    # No Django admin in the refactor: it is disabled.
    path("accounts/", include("accounts.urls", namespace="accounts")),
    path("dashboard/", include("accounts.dashboard_urls")),
    path("", include("exams.urls", namespace="exams")),
    path("", include("classes.urls")),
    path("", include("broadcast.urls", namespace="broadcast")),
    path("", RootRedirectView.as_view(), name="root"),
]

if settings.DEBUG:
    urlpatterns.append(path("__reload__/", include("django_browser_reload.urls")))
