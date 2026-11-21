# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 DEV_Faizan <238895052+faizanfatmi@users.noreply.github.com>
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Teacher broadcast view redirecting to unified class detail."""

from datetime import timedelta

from allauth.account.models import EmailAddress
from django.conf import settings
from django.core.exceptions import ValidationError
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.views.generic import View
from jwt.exceptions import InvalidTokenError
from livekit import api

from accounts.views import TeacherRequiredMixin
from classes.admission import CLASS_SESSION, signaling_binding
from classes.models import ClassStatus, LabClass
from classes.views import _current_student
from security.models import BannedRoll


class TeacherBroadcastView(TeacherRequiredMixin, View):
    """Redirect to the unified class page."""

    def get(self, request, code):  # type: ignore[override]
        lab_class = get_object_or_404(
            LabClass,
            code=code,
            teacher=request.user,
            status=ClassStatus.ACTIVE,
        )
        return redirect("classes:detail", code=lab_class.code)



class SignalAuthorizationView(View):
    """Authorize a Caddy-forwarded signaling handshake against live admission state."""

    def get(self, request):
        token = request.GET.get("access_token", "")
        if not token:
            auth = request.headers.get("Authorization", "")
            token = auth.removeprefix("Bearer ") if auth.startswith("Bearer ") else ""
        try:
            claims = api.TokenVerifier(
                settings.LIVEKIT_API_KEY, settings.LIVEKIT_API_SECRET, leeway=timedelta(seconds=5)
            ).verify(token)
        except (InvalidTokenError, TypeError, ValueError, AttributeError):
            return HttpResponse(status=403)
        if not claims.video or not claims.video.room_join:
            return HttpResponse(status=403)
        try:
            room = LabClass.objects.filter(
                room_id=claims.video.room, status=ClassStatus.ACTIVE
            ).first()
        except (ValueError, ValidationError):
            return HttpResponse(status=403)
        if not room:
            return HttpResponse(status=403)
        if claims.identity == f"teacher-{room.teacher_id}":
            allowed = request.user.is_authenticated and request.user.is_teacher and (
                request.user.pk == room.teacher_id and request.user.is_active
                and EmailAddress.objects.filter(user=request.user, verified=True).exists()
            )
        else:
            attendance = _current_student(request, room)
            owner = request.session.get(CLASS_SESSION, {}).get("owner", "")
            allowed = (
                attendance and claims.identity == f"student-{attendance.pk}"
                and (claims.attributes or {}).get("labcast_admission") == signaling_binding(owner)
                and not attendance.is_kicked
                and not BannedRoll.is_banned(room.batch_id, attendance.roll_number)
            )
        response = HttpResponse(status=204 if allowed else 403)
        response["Cache-Control"] = "no-store"
        return response
