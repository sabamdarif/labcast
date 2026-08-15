# SPDX-FileCopyrightText: 2026 DEV_Faizan <238895052+faizanfatmi@users.noreply.github.com>
from django.shortcuts import get_object_or_404, render
from django.views.generic import View

from accounts.views import TeacherDeviceRequiredMixin
from broadcast.token import browser_livekit_url, teacher_token
from classes.models import ClassStatus, LabClass


class TeacherBroadcastView(TeacherDeviceRequiredMixin, View):
    """
    Teacher screen-share page. Requires teacher PAT + Django login (R15).
    Generates a publisher token for the LiveKit room and renders the broadcast UI.
    Only available while the class is ACTIVE — 404 otherwise.
    """

    def get(self, request, room_id):  # type: ignore[override]
        lab_class = get_object_or_404(
            LabClass,
            room_id=room_id,
            teacher=request.user,
            status=ClassStatus.ACTIVE,
        )
        token = teacher_token(str(room_id), f"teacher-{request.user.pk}")
        return render(
            request,
            "broadcast/teacher.html",
            {
                "lab_class": lab_class,
                "livekit_token": token,
                "livekit_url": browser_livekit_url(request),
            },
        )
