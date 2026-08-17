# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
from django.urls import path

from . import views

app_name = "classes"

urlpatterns = [
    # Teacher management
    path("classes/", views.ClassListView.as_view(), name="list"),
    path("classes/new/", views.ClassCreateView.as_view(), name="create"),
    path("classes/<uuid:room_id>/", views.ClassDetailView.as_view(), name="detail"),
    path("classes/<uuid:room_id>/start/", views.ClassStartView.as_view(), name="start"),
    path("classes/<uuid:room_id>/stop/", views.ClassStopView.as_view(), name="stop"),
    path("classes/<uuid:room_id>/delete/", views.ClassDeleteView.as_view(), name="delete"),
    path(
        "classes/<uuid:room_id>/joined/<int:attendance_id>/kick/",
        views.KickStudentView.as_view(),
        name="kick",
    ),
    path(
        "classes/<uuid:room_id>/joined/<int:attendance_id>/block/",
        views.BlockStudentView.as_view(),
        name="block",
    ),
    path(
        "classes/<uuid:room_id>/attendance/",
        views.ClassAttendanceView.as_view(),
        name="attendance",
    ),
    # JSON API endpoints
    path("classes/<uuid:room_id>/status/", views.ClassStatusAPI.as_view(), name="status-api"),
    path("classes/<uuid:room_id>/roster/", views.ClassRosterAPI.as_view(), name="roster-api"),
    path("classes/<uuid:room_id>/blocked/", views.ClassBlockedAPI.as_view(), name="blocked-api"),
    path("classes/<uuid:room_id>/api/block/<int:device_id>/",
         views.BlockDeviceAPI.as_view(), name="block-device-api"),
    path("classes/<uuid:room_id>/api/unblock/<int:device_id>/",
         views.UnblockDeviceAPI.as_view(), name="unblock-device-api"),
    path("classes/<uuid:room_id>/api/approve/<int:request_id>/",
         views.ApproveRequestAPI.as_view(), name="approve-request-api"),
    path("classes/<uuid:room_id>/api/reject/<int:request_id>/",
         views.RejectRequestAPI.as_view(), name="reject-request-api"),
    # Overview
    path("classes/<uuid:room_id>/overview/", views.ClassOverviewView.as_view(), name="overview"),
    # Student join page
    path("class/<uuid:room_id>/", views.ClassJoinView.as_view(), name="join"),
    path("class/<uuid:room_id>/leave/", views.ClassLeaveView.as_view(), name="leave"),
]
