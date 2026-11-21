# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Check shared rate limits and durable jobs against disposable Redis databases."""

import os

import pytest
from django.core.cache import cache
from django.db import transaction
from django_rq import get_queue
from redis import Redis
from rq import SimpleWorker

from classes.admission import request_limited
from exams.tasks import disconnect_class

pytestmark = [
    pytest.mark.django_db(transaction=True),
    pytest.mark.skipif(not os.environ.get("TEST_RQ_REDIS_URL"), reason="Requires isolated Redis"),
]


def test_queue_waits_for_commit_and_survives_cache_clear(monkeypatch):
    queue = get_queue("maintenance")
    queue.empty()
    with transaction.atomic():
        disconnect_class.delay(class_id=1, room_id="integration-room")
        assert queue.count == 0
    assert queue.count == 1
    job = queue.get_jobs()[0]
    assert job.retries_left == 5
    cache.clear()
    assert queue.count == 1
    monkeypatch.setattr("exams.tasks.delete_room", lambda room: True)
    SimpleWorker(
        [queue], connection=queue.connection, serializer=queue.serializer,
    ).work(burst=True)
    job.refresh()
    assert job.is_finished


def test_rollback_does_not_enqueue():
    queue = get_queue("maintenance")
    queue.empty()
    with pytest.raises(ValueError), transaction.atomic():
        disconnect_class.delay(class_id=1, room_id="rolled-back")
        raise ValueError("rollback")
    assert queue.count == 0


def test_limits_are_shared_across_requests(rf):
    request = rf.post("/join/", REMOTE_ADDR="192.0.2.12")
    for _ in range(3):
        assert not request_limited(request, "integration", 3)
    assert request_limited(request, "integration", 3)
    raw = Redis.from_url(os.environ["TEST_REDIS_URL"])
    assert raw.dbsize() > 0
