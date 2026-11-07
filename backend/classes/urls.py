# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
from django.urls import path, re_path

from . import views

app_name = "classes"

urlpatterns = [
    # Public by-code entry page
    path("join/", views.JoinByCodeView.as_view(), name="join-by-code"),
    # Teacher control surface — one page per class (single surface).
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
        "classes/<code>/joined/<int:attendance_id>/ban/",
        views.BanStudentView.as_view(),
        name="ban",
    ),
    path(
        "classes/<code>/joined/<int:attendance_id>/unban/",
        views.UnbanStudentView.as_view(),
        name="unban",
    ),
    # JSON API endpoints (polled by the frontend)
    path("classes/<code>/status/", views.ClassStatusAPI.as_view(), name="status-api"),
    path("classes/<code>/roster/", views.ClassRosterAPI.as_view(), name="roster-api"),
    # In-class Question APIs
    path("classes/<code>/questions/", views.ClassQuestionAPI.as_view(), name="questions-api"),
    path(
        "classes/<code>/questions/<int:pk>/publish/",
        views.ClassQuestionPublishAPI.as_view(),
        name="question-publish-api",
    ),
    path(
        "classes/<code>/questions/<int:pk>/withdraw/",
        views.ClassQuestionWithdrawAPI.as_view(),
        name="question-withdraw-api",
    ),
    path(
        "classes/<code>/questions/<int:pk>/results/",
        views.ClassQuestionResultsAPI.as_view(),
        name="question-results-api",
    ),
    path(
        "classes/<code>/questions/active/",
        views.ClassActiveQuestionAPI.as_view(),
        name="active-question-api",
    ),
    path(
        "classes/<code>/questions/<int:pk>/submit/",
        views.ClassQuestionSubmitAPI.as_view(),
        name="question-submit-api",
    ),
    # Numeric class URLs: based purely on numbers (e.g. /123456/ and /123456)
    re_path(r"^(?P<code>\d+)/$", views.ClassJoinView.as_view(), name="join"),
    re_path(r"^(?P<code>\d+)$", views.ClassJoinView.as_view()),
    re_path(r"^(?P<code>\d+)/leave/$", views.ClassLeaveView.as_view(), name="numeric-leave"),
    re_path(r"^(?P<code>\d+)/leave$", views.ClassLeaveView.as_view()),
    # Legacy aliases: /class/<code>/ kept for compatibility
    re_path(r"^class/(?P<code>\d+)/$", views.ClassJoinView.as_view(), name="legacy-join"),
    re_path(r"^class/(?P<code>\d+)$", views.ClassJoinView.as_view()),
    path("class/<code>/leave/", views.ClassLeaveView.as_view(), name="leave"),
]
