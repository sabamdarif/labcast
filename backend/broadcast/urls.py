# SPDX-FileCopyrightText: 2026 DEV_Faizan <238895052+faizanfatmi@users.noreply.github.com>
from django.urls import path

from .views import TeacherBroadcastView

app_name = "broadcast"

urlpatterns = [
    path("broadcast/<uuid:room_id>/teach/", TeacherBroadcastView.as_view(), name="teach"),
]
