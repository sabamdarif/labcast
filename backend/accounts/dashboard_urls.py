# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
from django.urls import path

from devices import views as device_views

from . import views

urlpatterns = [
    path("", views.DashboardView.as_view(), name="dashboard"),
    path("notifications/", device_views.PendingRequestsAPI.as_view(), name="notifications-api"),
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
    path("blocked/", device_views.BlockedDevicesView.as_view(), name="blocked-devices"),
    path(
        "blocked/<int:pk>/unblock/",
        device_views.UnblockDeviceView.as_view(),
        name="unblock-device",
    ),
    path("enroll/", device_views.EnrollDevicesView.as_view(), name="enroll-devices"),
    path(
        "enroll/<int:pk>/remove/",
        device_views.RemoveEnrolledDeviceView.as_view(),
        name="remove-enrolled-device",
    ),
]
