# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Route teacher dashboards and roster management."""

from django.urls import path

from classes import batch_views

from . import views

urlpatterns = [
    path("", views.DashboardView.as_view(), name="dashboard"),
    path(
        "regenerate-passcode/",
        views.RegeneratePasscodeView.as_view(),
        name="regenerate-passcode",
    ),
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
