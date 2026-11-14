# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Execute queued grading jobs outside web requests."""

from django.core.cache import cache
from procrastinate import JobContext, RetryStrategy
from procrastinate.contrib.django import app

from attendance.models import Attendance
from broadcast.token import delete_room, remote_participant, student_identity

from .grading import grade
from .models import GradeAttempt, GradeStatus

GRADING_RETRIES = RetryStrategy(max_attempts=3, linear_wait=10)


@app.task(retry=GRADING_RETRIES, queue="grading", pass_context=True)
def evaluate(context: JobContext, attempt_id: int) -> None:
    try:
        grade(attempt_id)
    except Exception as error:
        decision = GRADING_RETRIES.get_retry_decision(exception=error, job=context.job)
        GradeAttempt.objects.filter(pk=attempt_id).exclude(status=GradeStatus.GRADED).update(
            status=GradeStatus.QUEUED if decision else GradeStatus.ERROR,
        )
        raise


@app.periodic(cron="* * * * *", periodic_id="recover-grader")
@app.task(queue="maintenance", pass_context=True)
async def recover_grading(context: JobContext, timestamp: int) -> None:
    manager = context.app.job_manager
    for job in await manager.get_stalled_jobs(queue="grading", seconds_since_heartbeat=90):
        await manager.retry_job(job)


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
