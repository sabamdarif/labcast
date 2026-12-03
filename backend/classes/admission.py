# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Bind room access to an authenticated student and their roster membership."""

import hashlib
import secrets

from django.core.cache import cache
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect
from django.views import View
from django.views.decorators.cache import never_cache

from accounts.student_auth import current_account, student_memberships
from exams.models import Exam, ExamParticipant, ExamStatus, ParticipantStatus
from security.models import BannedRoll

from .models import ClassStatus, LabClass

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


def practice_membership(request, room):
    student = room_membership(request, room)
    if student is not None and room.roster_recorded and not (
        room.enrolled_students.filter(pk=student.pk).exists()
        or room.attendance.filter(student=student).exists()
    ):
        return None
    return student


def current_exam_participant(request: HttpRequest, exam: Exam) -> ExamParticipant | None:
    session = request.session.get(EXAM_SESSION) or {}
    if session.get("exam") != exam.code:
        return None
    participant_id = session.get("participant_id")
    if not participant_id:
        return None
    banned = BannedRoll.objects.filter(batch_id=exam.batch_id).values("roll_number")
    return exam.participants.filter(
        pk=participant_id, student__in=student_memberships(request),
    ).exclude(roll_number__in=banned).first()


def _exam_terminal_student(request, code):
    if (request.session.get(EXAM_SESSION) or {}).get("exam") != code:
        return None
    exam = Exam.objects.filter(code=code, status=ExamStatus.ACTIVE).first()
    participant = current_exam_participant(request, exam) if exam is not None else None
    if (
        exam is None or participant is None or participant.is_locked
        or participant.left_at is not None or participant.status != ParticipantStatus.IN_PROGRESS
    ):
        return None
    student = participant.student
    if student and student.roll_number != participant.roll_number and BannedRoll.is_banned(
        exam.batch_id, student.roll_number,
    ):
        return None
    return student


@never_cache
def authorize_terminal(request):
    if request.method != "GET" or request.headers.get("Origin") != f"https://{request.get_host()}":
        return HttpResponse(status=403)
    exam_code = request.GET.get("exam")
    code = exam_code if exam_code is not None else request.GET.get("class", "")
    if len(code) != 6 or not code.isascii() or not code.isdecimal():
        return HttpResponse(status=403)
    question = request.GET.get("question")
    if exam_code is not None:
        if "class" in request.GET or question is not None:
            return HttpResponse(status=403)
        student = _exam_terminal_student(request, code)
        allowed = student is not None
    elif question is None:
        grant = request.session.get(CLASS_SESSION, {})
        if grant.get("class") != code:
            return HttpResponse(status=403)
        room = LabClass.objects.filter(code=code, status=ClassStatus.ACTIVE).first()
        student = room_membership(request, room) if room else None
        allowed = room is not None and student is not None and room.attendance.filter(
            pk=grant.get("attendance_id"), student=student, left_at__isnull=True, is_kicked=False,
        ).exclude(
            roll_number__in=BannedRoll.objects.filter(batch_id=room.batch_id).values("roll_number"),
        ).exists()
    else:
        if not (question.isascii() and question.isdecimal() and len(question) <= 18):
            return HttpResponse(status=403)
        room = LabClass.objects.filter(
            code=code, status=ClassStatus.ENDED,
            questions__pk=int(question), questions__published_at__isnull=False,
        ).first()
        student = practice_membership(request, room) if room else None
        allowed = student is not None
    if not allowed or student is None:
        return HttpResponse(status=403)
    return HttpResponse(status=204, headers={"X-LabCast-Student": str(student.account_id)})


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
