# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Routes for student accounts, session history, and results."""

from django.urls import path

from classes import history, reviews

from . import student_auth

app_name = "students"

urlpatterns = [
    path("", history.StudentDashboardView.as_view(), name="dashboard"),
    path("classes/<str:code>/", history.StudentClassHistoryView.as_view(), name="class-history"),
    path("classes/<str:code>/results/<str:origin>/",
         reviews.StudentSubmissionResultView.as_view(), name="class-result"),
    path("exams/<str:code>/results/", reviews.StudentSubmissionResultView.as_view(),
         name="exam-result"),
    path("classes/<str:code>/practice/<int:question_id>/",
         history.StudentClassHistoryView.as_view(), name="practice-submit"),
    path("login/", student_auth.student_login, name="login"),
    path("logout/", student_auth.student_logout, name="logout"),
    path("setup/<str:token>/", student_auth.student_setup, name="setup"),
    path("reset/<int:pk>/<str:token>/", student_auth.student_reset, name="reset"),
]
