# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Execute background maintenance tasks outside web requests."""

from django.core.cache import cache
from procrastinate import RetryStrategy
from procrastinate.contrib.django import app

from attendance.models import Attendance
from broadcast.token import delete_room, remote_participant, student_identity


@app.task(retry=RetryStrategy(max_attempts=5, linear_wait=10), queue="maintenance")
def disconnect_class(class_id: int, room_id: str) -> None:
    if not delete_room(room_id):
        raise RuntimeError("LiveKit room disconnect failed")
    cache.delete(f"room-disconnect:{class_id}")


@app.task(retry=RetryStrategy(max_attempts=5, linear_wait=10), queue="maintenance")
def disconnect_guest(attendance_id: int) -> None:
    attendance = Attendance.objects.select_related("lab_class").filter(
        pk=attendance_id, is_kicked=True,
    ).first()
    if attendance and not remote_participant(
        str(attendance.lab_class.room_id), student_identity(attendance),
    ):
        raise RuntimeError("LiveKit guest disconnect failed")
