# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Route teacher dashboards and roster management."""

from django.urls import path

from classes import batch_views, history

from . import student_auth, views

urlpatterns = [
    path(
        "submissions/", history.AfterClassSubmissionsView.as_view(), name="after-class-submissions",
    ),
    path(
        "classes/<int:class_id>/submissions/", history.AfterClassSubmissionsView.as_view(),
        name="live-class-submissions",
    ),
    path("submissions/<int:pk>/", history.ChallengeReviewView.as_view(), name="challenge-review"),
    path("", views.DashboardView.as_view(), name="dashboard"),
    path("batches/<int:pk>/setup-link/", student_auth.BatchSetupLinkView.as_view(),
         name="batch-setup-link"),
    path("batches/<int:pk>/students/<int:student_id>/reset/",
         student_auth.SendStudentResetView.as_view(), name="student-send-reset"),
    path("batches/", batch_views.BatchListView.as_view(), name="batch-list"),
    path(
        "batches/<int:pk>/",
        batch_views.BatchDetailView.as_view(),
        name="batch-detail",
    ),
    path(
        "batches/<int:pk>/roster/",
        batch_views.BatchRosterUploadView.as_view(),
        name="batch-roster-upload",
    ),
    path(
        "batches/<int:pk>/students/<int:student_id>/delete/",
        batch_views.BatchStudentDeleteView.as_view(),
        name="batch-student-delete",
    ),
    path(
        "batches/<int:pk>/students/<int:student_id>/edit/",
        batch_views.BatchStudentEditView.as_view(),
        name="batch-student-edit",
    ),
    path("batches/<int:pk>/ban/", batch_views.BanRollView.as_view(), name="batch-ban"),
    path(
        "batches/<int:pk>/unban/<str:roll_number>/",
        batch_views.UnbanRollView.as_view(),
        name="batch-unban",
    ),
]
