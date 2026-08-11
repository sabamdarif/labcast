# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
from django.urls import path

from . import views

app_name = "devices"

urlpatterns = [
    path("enroll/", views.EnrollView.as_view(), name="enroll"),
    path("enroll/status/", views.EnrollStatusView.as_view(), name="enroll-status"),
]
