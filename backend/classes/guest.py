# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Issue and claim private roster admissions for classes and exams."""

import csv
import hashlib
import secrets

from django.contrib import messages
from django.core.cache import cache
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views import View

from accounts.views import TeacherRequiredMixin
from attendance.models import Attendance
from exams.models import Exam, ExamParticipant, ExamStatus, unique_exam_code
from security.models import BannedRoll
from security.payloads import csv_text

from .models import ClassStatus, GuestAdmission, LabClass

CLASS_SESSION = "labcast_student"
EXAM_SESSION = "labcast_exam"


def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def request_limited(request, scope, limit):
    ip = request.META.get("HTTP_X_LABCAST_CLIENT_IP") or request.META.get("REMOTE_ADDR", "")
    key = f"limit:{scope}:{digest(ip)}"
    if cache.add(key, 1, timeout=60):
        return False
    try:
        return cache.incr(key) > limit
    except ValueError:
        return not cache.add(key, 1, timeout=60)


def signaling_binding(owner):
    return digest(owner)


def admission_owned(grants, room, student_id):
    if not grants.get("owner") or not student_id:
        return False
    room_filter = {"exam": room} if isinstance(room, Exam) else {"lab_class": room}
    has_admissions = GuestAdmission.objects.filter(**room_filter, student_id=student_id).exists()
    if has_admissions:
        return GuestAdmission.objects.filter(
            **room_filter, student_id=student_id, owner=grants["owner"]
        ).exists()
    return True


class GuestCredentialsView(TeacherRequiredMixin, View):
    """Teacher-only issuance and reset of private guest credentials."""

    def room(self, request, kind, pk):
        model = Exam if kind == "exams" else LabClass
        return get_object_or_404(model, pk=pk, teacher=request.user)

    def get(self, request, kind, pk):
        room = self.room(request, kind, pk)
        return render(request, "classes/guest_credentials.html", {"room": room})

    def post(self, request, kind, pk):
        room = self.room(request, kind, pk)
        if isinstance(room, Exam) and not room.code:
            with transaction.atomic():
                room = Exam.objects.select_for_update().get(pk=room.pk)
                if not room.code:
                    room.code = unique_exam_code()
                    room.save(update_fields=["code"])
        if request.POST.get("action") == "new-roster":
            return self.export_new(request, room)
        student_id = request.POST.get("student", "")
        if not student_id.isascii() or not student_id.isdigit() or len(student_id) > 18:
            return self.get(request, kind, pk)
        student = get_object_or_404(room.batch.students, pk=student_id)
        passcode = secrets.token_urlsafe(18)
        credential_digest = digest(passcode)
        with transaction.atomic():
            GuestAdmission.objects.update_or_create(
                exam=room if isinstance(room, Exam) else None,
                lab_class=room if isinstance(room, LabClass) else None,
                student=student, defaults={"digest": credential_digest, "owner": ""},
            )
            if isinstance(room, LabClass):
                room.attendance.filter(student=student, is_kicked=True).update(is_kicked=False)
        if isinstance(room, LabClass):
            from broadcast.token import remote_participant, student_identity

            attendance = room.attendance.filter(student=student).first()
            if attendance and not remote_participant(
                str(room.room_id), student_identity(attendance)
            ):
                from exams.tasks import disconnect_guest

                disconnect_guest.delay(attendance_id=attendance.pk, reset_digest=credential_digest)
                messages.warning(request, "The old stream did not disconnect. LabCast will retry.")
        url = request.build_absolute_uri(reverse("accounts:login"))
        response = render(
            request, "classes/guest_credentials.html",
            {"room": room, "student": student, "passcode": passcode, "link": f"{url}#{passcode}"},
        )
        response["Cache-Control"] = "no-store"
        return response


    @transaction.atomic
    def export_new(self, request, room):
        target = {"exam": room} if isinstance(room, Exam) else {"lab_class": room}
        existing = GuestAdmission.objects.filter(**target).values_list("student_id", flat=True)
        students = room.batch.students.exclude(pk__in=existing).order_by("pk")
        response = HttpResponse(content_type="text/csv", headers={
            "Content-Disposition": 'attachment; filename="labcast-private-access.csv"',
            "Cache-Control": "no-store",
        })
        writer = csv.writer(response)
        writer.writerow(["Roll number", "Student", "Room code", "Private passcode", "Guest link"])
        url = request.build_absolute_uri(reverse("accounts:login"))
        for student in students:
            passcode = secrets.token_urlsafe(18)
            _, created = GuestAdmission.objects.get_or_create(
                **target, student=student, defaults={"digest": digest(passcode)}
            )
            if created:
                writer.writerow([
                    csv_text(student.roll_number), csv_text(student.name),
                    room.code or "", passcode, f"{url}#{passcode}",
                ])
        return response


class GuestJoinView(View):
    """Redeem a private credential and attach the roster identity to this session."""

    def get(self, request):
        return redirect(reverse("accounts:login") + "?role=student")

    def post(self, request):
        if request_limited(request, "join", 1200):
            return render(request, "429.html", status=429)
        code = request.POST.get("code", "").strip()
        passcode = request.POST.get("passcode", "").strip()
        roll = request.POST.get("roll_number", "").strip()

        if roll:
            if not code or not passcode:
                messages.error(
                    request,
                    "Unable to join. Check your room code, private passcode, and roll number.",
                )
                return redirect(
                    reverse("accounts:login") + f"?role=student&code={code}&passcode={passcode}"
                )
            result = self.claim_by_roster(request, code, passcode, roll)
            if result:
                return result
            return redirect(
                reverse("accounts:login") + f"?role=student&code={code}&passcode={passcode}"
            )

        if passcode and len(passcode) <= 128 and (
            not code or (len(code) == 6 and code.isascii() and code.isdigit())
        ):
            result = self.claim(request, code, passcode, roll)
            if result:
                return result
        messages.error(request, "Unable to join. Check your room code and private passcode.")
        return redirect(reverse("accounts:login") + "?role=student")

    @transaction.atomic
    def claim_by_roster(self, request, code, passcode, roll):
        exam = None
        room: Exam | LabClass | None = (
            LabClass.objects.select_for_update()
            .select_related("teacher", "batch")
            .filter(code=code)
            .first()
        )
        if not room:
            exam = (
                Exam.objects.select_for_update()
                .select_related("teacher", "batch")
                .filter(code=code)
                .first()
            )
            room = exam

        if not room:
            messages.error(request, f"Unable to join. Room with PIN “{code}” was not found.")
            return None

        if room.status in (ExamStatus.ENDED, ClassStatus.ENDED):
            kind = "class" if not exam else "exam"
            messages.error(request, f"Unable to join. This {kind} has already ended.")
            return None

        teacher = room.teacher
        if not teacher or not teacher.private_code or teacher.private_code != passcode:
            messages.error(
                request, "Unable to join. Invalid private passcode. Check with your teacher."
            )
            return None

        student = room.batch.students.filter(roll_number__iexact=roll).first()
        if not student:
            messages.error(
                request,
                f"Unable to join. Roll number “{roll}” is not on the roster for this class.",
            )
            return None

        if BannedRoll.is_banned(room.batch_id, student.roll_number):
            messages.error(
                request,
                f"Unable to join. Roll number “{student.roll_number}” has been banned.",
            )
            return None

        key = EXAM_SESSION if exam else CLASS_SESSION
        owner = secrets.token_hex(24)
        snapshot = {"name": student.name, "roll_number": student.roll_number}

        if exam:
            participant, _ = ExamParticipant.objects.get_or_create(
                exam=exam, student=student, defaults=snapshot
            )
            if participant.is_locked:
                return None
            request.session.cycle_key()
            request.session[key] = {
                "exam": exam.code,
                "participant_id": participant.pk,
                "owner": owner,
                "join_token": secrets.token_hex(16),
            }
            return redirect("exams:workspace", code=exam.code)

        assert isinstance(room, LabClass)
        attendance, _ = Attendance.objects.get_or_create(
            lab_class=room, student=student, defaults=snapshot
        )
        if attendance.is_kicked:
            attendance.mark_rejoined()
        if attendance.left_at is not None:
            attendance.mark_rejoined()

        request.session.cycle_key()
        request.session[key] = {
            "class": room.code,
            "attendance_id": attendance.pk,
            "owner": owner,
            "join_token": secrets.token_hex(16),
        }
        return redirect("classes:join", code=room.code)

    @transaction.atomic
    def claim(self, request, code, passcode, roll=""):
        credential = digest(passcode)
        candidate = GuestAdmission.objects.filter(digest=credential).first()
        if not candidate:
            return None
        exam = None
        room: Exam | LabClass | None
        if candidate.exam_id:
            exam = Exam.objects.select_for_update().filter(pk=candidate.exam_id).first()
            room = exam
        elif candidate.lab_class_id:
            room = LabClass.objects.select_for_update().filter(pk=candidate.lab_class_id).first()
        else:
            return None
        if not room or (code and room.code != code) or room.status in (
            ExamStatus.ENDED, ClassStatus.ENDED
        ):
            return None
        admission = GuestAdmission.objects.select_for_update().filter(
            pk=candidate.pk, digest=credential,
        ).first()
        if not admission:
            return None
        student = admission.student
        if roll and student.roll_number.casefold() != roll.casefold():
            return None
        if BannedRoll.is_banned(room.batch_id, student.roll_number):
            return None
        key = EXAM_SESSION if exam else CLASS_SESSION
        previous = request.session.get(key, {})
        known = request.session.get("labcast_admissions", {})
        owner_key = f"{key}:{room.pk}"
        remembered = known.get(owner_key) or previous.get("owner")
        if admission.owner and remembered != admission.owner:
            return None
        if not admission.owner:
            owner = secrets.token_hex(24)
            claimed = GuestAdmission.objects.filter(pk=admission.pk, owner="").update(owner=owner)
            if not claimed:
                return None
            admission.owner = owner
        known[owner_key] = admission.owner
        request.session["labcast_admissions"] = dict(list(known.items())[-100:])
        snapshot = {"name": student.name, "roll_number": student.roll_number}
        if exam:
            participant, _ = ExamParticipant.objects.get_or_create(
                exam=exam, student=student, defaults=snapshot
            )
            if participant.is_locked:
                return None
            request.session.cycle_key()
            request.session[key] = {
                "exam": exam.code, "participant_id": participant.pk, "owner": admission.owner,
                "join_token": secrets.token_hex(16)
            }
            return redirect("exams:workspace", code=exam.code)
        attendance, _ = Attendance.objects.get_or_create(
            lab_class_id=admission.lab_class_id, student=student, defaults=snapshot
        )
        if attendance.is_kicked:
            return None
        if attendance.left_at is not None:
            attendance.mark_rejoined()
        request.session.cycle_key()
        request.session[key] = {
            "class": room.code, "attendance_id": attendance.pk, "owner": admission.owner,
            "join_token": secrets.token_hex(16)
        }
        return redirect("classes:join", code=room.code)
