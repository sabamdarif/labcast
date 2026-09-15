# SPDX-FileCopyrightText: 2026 DEV_Faizan <238895052+faizanfatmi@users.noreply.github.com>
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.generic import View

from accounts.views import TeacherDeviceRequiredMixin
from broadcast.token import browser_livekit_url, teacher_token
from broadcast.turn import get_cloudflare_turn_credentials
from classes.models import ClassStatus, LabClass


class TeacherBroadcastView(TeacherDeviceRequiredMixin, View):
    """
    Teacher screen-share page. Requires a teacher device PAT + Django login.
    Auto-starts the share in the template/JS. Only available while ACTIVE.
    """

    def get(self, request, code):  # type: ignore[override]
        lab_class = get_object_or_404(
            LabClass,
            code=code,
            teacher=request.user,
            status=ClassStatus.ACTIVE,
        )
        token = teacher_token(str(lab_class.room_id), f"teacher-{request.user.pk}")
        join_url = request.build_absolute_uri(
            reverse("classes:join", kwargs={"code": lab_class.code})
        )
        return render(
            request,
            "broadcast/teacher.html",
            {
                "lab_class": lab_class,
                "livekit_token": token,
                "livekit_url": browser_livekit_url(request),
                "turn_ice_servers": get_cloudflare_turn_credentials(),
                "join_url": join_url,
            },
        )
