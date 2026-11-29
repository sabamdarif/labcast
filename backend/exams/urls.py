# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""URL configuration for the exams application."""

from django.urls import path

from . import authoring, views

app_name = "exams"

urlpatterns = [
    path("dashboard/exams/<int:pk>/api/definition/",
         authoring.SaveDefinitionView.as_view(), name="definition"),
    path("dashboard/exams/<int:pk>/api/publish/",
         authoring.PublishDefinitionView.as_view(), name="publish-definition"),
    path(
        "dashboard/batches/<int:batch_pk>/exams/create/",
        views.ExamCreateView.as_view(),
        name="create",
    ),
    path(
        "dashboard/exams/<int:pk>/edit/",
        views.ExamBuilderView.as_view(),
        name="builder",
    ),
    path(
        "dashboard/exams/<int:pk>/",
        views.ExamMonitorView.as_view(),
        name="monitor",
    ),
    path(
        "dashboard/exams/<int:pk>/publish/",
        views.ExamPublishView.as_view(),
        name="publish",
    ),
    path(
        "dashboard/exams/<int:pk>/duplicate/", views.ExamDuplicateView.as_view(), name="duplicate"
    ),
    path(
        "dashboard/exams/<int:pk>/api/lock-student/<int:participant_id>/",
        views.ExamLockStudentAPI.as_view(), name="api-lock-student",
    ),
    path(
        "dashboard/exams/<int:pk>/end/",
        views.ExamEndView.as_view(),
        name="end",
    ),
    path(
        "dashboard/exams/<int:pk>/delete/",
        views.ExamDeleteView.as_view(),
        name="delete",
    ),
    path(
        "dashboard/exams/<int:pk>/export/",
        views.ExamExportCSVView.as_view(),
        name="export",
    ),
    path(
        "dashboard/exams/<int:pk>/api/question/",
        views.ExamQuestionSaveAPI.as_view(),
        name="api-question",
    ),
    path(
        "dashboard/exams/<int:pk>/api/submissions/",
        views.ExamSubmissionsAPI.as_view(),
        name="api-submissions",
    ),
    path(
        "dashboard/exams/<int:pk>/api/submissions/<int:participant_id>/",
        views.ExamStudentSubmissionDetailAPI.as_view(),
        name="api-student-detail",
    ),
    path(
        "dashboard/exams/<int:pk>/api/infractions/<int:participant_id>/",
        views.ExamStudentInfractionsAPI.as_view(),
        name="api-student-infractions",
    ),
    path(
        "dashboard/exams/<int:pk>/api/unlock-student/<int:participant_id>/",
        views.ExamUnlockStudentAPI.as_view(),
        name="api-unlock-student",
    ),
    path(
        "dashboard/exams/<int:pk>/api/force-submit/<int:participant_id>/",
        views.ExamForceSubmitStudentAPI.as_view(),
        name="api-force-submit",
    ),
    path("dashboard/exams/<int:pk>/review/<int:submission_id>/",
         views.ExamReviewSubmissionAPI.as_view(), name="review-submission"),
    path("exam/<str:code>/", views.ExamWorkspaceView.as_view(), name="workspace"),
    path("exam/<str:code>/submit/", views.ExamSubmitQuestionAPI.as_view(), name="submit-api"),
    path(
        "exam/<str:code>/infraction/",
        views.ExamInfractionLogAPI.as_view(),
        name="infraction-api",
    ),
    path(
        "exam/<str:code>/session-status/",
        views.ExamStudentSessionStatusAPI.as_view(),
        name="session-status-api",
    ),
    path("exam/<str:code>/finish/", views.ExamFinishView.as_view(), name="finish"),
    path("exam/<str:code>/leave/", views.ExamLeaveView.as_view(), name="leave"),
    path(
        "exam/<str:code>/beacon/leave/",
        views.ExamBeaconLeaveView.as_view(),
        name="beacon-leave",
    ),
    path("exam/<str:code>/status/", views.ExamStatusAPI.as_view(), name="status-api"),
]
