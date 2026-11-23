# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Execute background maintenance tasks outside web requests."""

from django.core.cache import cache
from django_rq import job
from rq import Retry

from attendance.models import Attendance
from broadcast.token import delete_room, remote_participant, student_identity
from classes.challenges import sync_challenge
from classes.models import GuestAdmission


@job("maintenance", retry=Retry(max=5, interval=[10, 20, 30, 40, 50]), failure_ttl=604800)
def disconnect_class(class_id: int, room_id: str) -> None:
    if not delete_room(room_id):
        raise RuntimeError("LiveKit room disconnect failed")
    cache.delete(f"room-disconnect:{class_id}")


@job("maintenance", retry=Retry(max=5, interval=[10, 20, 30, 40, 50]), failure_ttl=604800)
def disconnect_guest(attendance_id: int, reset_digest: str = "") -> None:
    attendance = Attendance.objects.select_related("lab_class").filter(pk=attendance_id).first()
    if not attendance:
        return
    if reset_digest:
        reset_pending = GuestAdmission.objects.filter(
            lab_class_id=attendance.lab_class_id, student_id=attendance.student_id,
            digest=reset_digest, owner="",
        ).exists()
        if not reset_pending:
            return
    elif not attendance.is_kicked:
        return
    if not remote_participant(str(attendance.lab_class.room_id), student_identity(attendance)):
        raise RuntimeError("LiveKit guest disconnect failed")


@job("maintenance", retry=Retry(max=5, interval=[2, 5, 10, 20, 40]), failure_ttl=604800)
def retry_challenge(class_id: int) -> None:
    sync_challenge(class_id)
