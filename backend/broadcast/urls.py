# SPDX-FileCopyrightText: 2026 DEV_Faizan <238895052+faizanfatmi@users.noreply.github.com>
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
from django.urls import path

from .views import SignalAuthorizationView, TeacherBroadcastView

app_name = "broadcast"

urlpatterns = [
    path("broadcast/authorize/", SignalAuthorizationView.as_view(), name="authorize"),
    path("broadcast/<code>/teach/", TeacherBroadcastView.as_view(), name="teach"),
]
