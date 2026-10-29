# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
from django.urls import path

from . import admin_views

app_name = "host"

urlpatterns = [
    path("", admin_views.AdminPanelHomeView.as_view(), name="home"),
    path("login/", admin_views.HostLoginView.as_view(), name="login"),
    path("logout/", admin_views.HostLogoutView.as_view(), name="logout"),
    path(
        "teacher-devices/",
        admin_views.TeacherDeviceListView.as_view(),
        name="teacher-devices",
    ),
    path(
        "teacher-devices/register/",
        admin_views.RegisterTeacherDeviceView.as_view(),
        name="register-teacher-device",
    ),
    path(
        "teacher-devices/<int:pk>/remove/",
        admin_views.RemoveTeacherDeviceView.as_view(),
        name="remove-teacher-device",
    ),
    path(
        "security-events/",
        admin_views.SecurityEventsView.as_view(),
        name="security-events",
    ),
]
