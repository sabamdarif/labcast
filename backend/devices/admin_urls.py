# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
from django.urls import path

from . import admin_views

app_name = "admin_panel"

urlpatterns = [
    path("", admin_views.AdminPanelHomeView.as_view(), name="home"),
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
    path("lab-ips/", admin_views.LabIPListView.as_view(), name="lab-ips"),
    path("lab-ips/add/", admin_views.AddLabIPView.as_view(), name="add-lab-ip"),
    path(
        "lab-ips/<int:pk>/remove/",
        admin_views.RemoveLabIPView.as_view(),
        name="remove-lab-ip",
    ),
]
