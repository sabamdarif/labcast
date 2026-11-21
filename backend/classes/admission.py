# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Bind room access to an authenticated student and their roster membership."""

import hashlib
import secrets

from django.core.cache import cache
from django.http import HttpResponse
from django.shortcuts import redirect
from django.views import View

from accounts.student_auth import current_account, student_memberships
from security.models import BannedRoll

CLASS_SESSION = "labcast_student"
EXAM_SESSION = "labcast_exam"


def signaling_binding(owner):
    return hashlib.sha256(owner.encode()).hexdigest()


def request_limited(request, scope, limit):
    ip = request.META.get("HTTP_X_LABCAST_CLIENT_IP") or request.META.get("REMOTE_ADDR", "")
    key = f"limit:{scope}:{signaling_binding(ip)}"
    if cache.add(key, 1, timeout=60):
        return False
    try:
        return cache.incr(key) > limit
    except ValueError:
        return not cache.add(key, 1, timeout=60)


def room_membership(request, room):
    return student_memberships(request).filter(batch_id=room.batch_id).exclude(
        roll_number__in=BannedRoll.objects.filter(batch_id=room.batch_id).values("roll_number"),
    ).first()


def remember_room(request, key, room_code, record_id):
    room_field, id_field = (
        ("class", "attendance_id") if key == CLASS_SESSION else ("exam", "participant_id")
    )
    grant = request.session.get(key, {})
    if grant.get(room_field) == room_code and grant.get(id_field) == record_id:
        return
    request.session[key] = {
        room_field: room_code,
        id_field: record_id,
        "owner": secrets.token_hex(24),
        "join_token": secrets.token_hex(16),
    }


class JoinByCodeView(View):
    """Navigate to a room by code after sign-in."""

    def get(self, request):
        return redirect("students:dashboard")

    def post(self, request):
        if not current_account(request):
            return redirect("students:login")
        code = request.POST.get("code", "").strip()
        if len(code) != 6 or not code.isascii() or not code.isdigit():
            return HttpResponse("Enter a six-digit room code.", status=400)
        return redirect("classes:join", code=code)
