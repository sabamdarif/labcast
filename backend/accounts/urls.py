# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
from django.contrib.auth.views import LogoutView
from django.urls import path

from .views import UnifiedLoginView

app_name = "accounts"

urlpatterns = [
    path("login/", UnifiedLoginView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(next_page="accounts:login"), name="logout"),
]
