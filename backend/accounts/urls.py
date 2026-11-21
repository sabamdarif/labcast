# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""URL routing for accounts and teacher access."""
from allauth.account.views import LogoutView
from django.urls import path

from .invitations import AcceptInvitationView, TeacherInvitationsView
from .views import AccountSettingsView, TeacherSignupView, UnifiedLoginView

app_name = "accounts"

urlpatterns = [
    path("settings/", AccountSettingsView.as_view(), name="settings"),
    path("invitations/", TeacherInvitationsView.as_view(), name="invitations"),
    path("invitations/<str:token>/", AcceptInvitationView.as_view(), name="accept-invite"),
    path("login/", UnifiedLoginView.as_view(), name="login"),
    path("signup/", TeacherSignupView.as_view(), name="signup"),
    path("logout/", LogoutView.as_view(), name="logout"),
]
