# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
from django.contrib.auth.views import LogoutView
from django.urls import path

from .invitations import AcceptInvitationView, TeacherInvitationsView
from .views import UnifiedLoginView

app_name = "accounts"

urlpatterns = [
    path("invitations/", TeacherInvitationsView.as_view(), name="invitations"),
    path("invitations/<str:token>/", AcceptInvitationView.as_view(), name="accept-invite"),
    path("login/", UnifiedLoginView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(next_page="accounts:login"), name="logout"),
]
