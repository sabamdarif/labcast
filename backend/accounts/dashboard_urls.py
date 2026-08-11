# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
from django.urls import path

from devices import views as device_views

from . import views

urlpatterns = [
    path("", views.DashboardView.as_view(), name="dashboard"),
    path("requests/", device_views.PendingRequestsView.as_view(), name="pending-requests"),
    path(
        "requests/<int:pk>/approve/",
        device_views.ApproveRequestView.as_view(),
        name="approve-request",
    ),
    path(
        "requests/<int:pk>/reject/",
        device_views.RejectRequestView.as_view(),
        name="reject-request",
    ),
]
