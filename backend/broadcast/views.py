# SPDX-FileCopyrightText: 2026 DEV_Faizan <238895052+faizanfatmi@users.noreply.github.com>
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.generic import View

from accounts.views import TeacherRequiredMixin
from broadcast.token import browser_livekit_url, teacher_token
from broadcast.turn import get_cloudflare_turn_credentials
from classes.models import ClassStatus, LabClass


class TeacherBroadcastView(TeacherRequiredMixin, View):
    """
    Teacher screen-share page. Requires Django login as a teacher.

    Device identity is gone, so this is a plain session-auth gate: a teacher who
    is signed in can publish. Auto-starts the share in the template/JS, and is
    only available while the class is ACTIVE.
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
