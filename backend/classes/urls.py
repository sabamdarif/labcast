# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
from django.urls import path, re_path

from . import views

app_name = "classes"

urlpatterns = [
    # Public by-code entry page
    path("join/", views.JoinByCodeView.as_view(), name="join-by-code"),
    # Teacher control surface — one page per class (single surface).
    path("classes/new/", views.ClassCreateView.as_view(), name="create"),
    path("classes/<code>/", views.ClassDetailView.as_view(), name="detail"),
    path("classes/<code>/start/", views.ClassStartView.as_view(), name="start"),
    path("classes/<code>/stop/", views.ClassStopView.as_view(), name="stop"),
    path("classes/<code>/delete/", views.ClassDeleteView.as_view(), name="delete"),
    path(
        "classes/<code>/joined/<int:attendance_id>/kick/",
        views.KickStudentView.as_view(),
        name="kick",
    ),
    path(
        "classes/<code>/joined/<int:attendance_id>/block/",
        views.BlockStudentView.as_view(),
        name="block",
    ),
    # JSON API endpoints (polled by the frontend)
    path("classes/<code>/status/", views.ClassStatusAPI.as_view(), name="status-api"),
    path("classes/<code>/roster/", views.ClassRosterAPI.as_view(), name="roster-api"),
    path(
        "classes/<code>/requests/", views.ClassRequestsAPI.as_view(), name="requests-api"
    ),
    path("classes/<code>/blocked/", views.ClassBlockedAPI.as_view(), name="blocked-api"),
    path(
        "classes/<code>/api/block/<int:device_id>/",
        views.BlockDeviceAPI.as_view(),
        name="block-device-api",
    ),
    path(
        "classes/<code>/api/unblock/<int:device_id>/",
        views.UnblockDeviceAPI.as_view(),
        name="unblock-device-api",
    ),
    path(
        "classes/<code>/api/approve/<int:request_id>/",
        views.ApproveRequestAPI.as_view(),
        name="approve-request-api",
    ),
    path(
        "classes/<code>/api/reject/<int:request_id>/",
        views.RejectRequestAPI.as_view(),
        name="reject-request-api",
    ),
    # Numeric class URLs: based purely on numbers (e.g. /123456/ and /123456)
    re_path(r"^(?P<code>\d+)/$", views.ClassJoinView.as_view(), name="join"),
    re_path(r"^(?P<code>\d+)$", views.ClassJoinView.as_view()),
    re_path(r"^(?P<code>\d+)/leave/$", views.ClassLeaveView.as_view(), name="numeric-leave"),
    re_path(r"^(?P<code>\d+)/leave$", views.ClassLeaveView.as_view()),
    re_path(r"^(?P<code>\d+)/ask/$", views.AskToJoinView.as_view(), name="numeric-ask"),
    re_path(r"^(?P<code>\d+)/ask$", views.AskToJoinView.as_view()),
    # Legacy aliases: /class/<code>/ kept for compatibility
    re_path(r"^class/(?P<code>\d+)/$", views.ClassJoinView.as_view(), name="legacy-join"),
    re_path(r"^class/(?P<code>\d+)$", views.ClassJoinView.as_view()),
    path("class/<code>/leave/", views.ClassLeaveView.as_view(), name="leave"),
    path("class/<code>/ask/", views.AskToJoinView.as_view(), name="ask-to-join"),
]
