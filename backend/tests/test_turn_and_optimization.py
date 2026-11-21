# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Tests for TURN credential caching and polling optimization APIs."""

import time
from unittest.mock import patch

import pytest
from django.core.cache import cache
from django.urls import reverse

from broadcast.turn import (
    _CACHE_KEY,
    _DEFAULT_TTL_SECONDS,
    get_cloudflare_turn_credentials,
)
from classes.models import ClassQuestion, ClassQuestionSubmission


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()
    yield
    cache.clear()


def test_turn_credentials_empty_when_unconfigured(settings):
    settings.CLOUDFLARE_TURN_KEY_ID = ""
    settings.CLOUDFLARE_TURN_API_TOKEN = ""
    res = get_cloudflare_turn_credentials()
    assert res == []


def test_turn_credentials_fetches_and_caches_warm(settings):
    settings.CLOUDFLARE_TURN_KEY_ID = "key-123"
    settings.CLOUDFLARE_TURN_API_TOKEN = "token-abc"

    fake_ice = [{"urls": ["stun:stun.cloudflare.com:3478"]}]

    with patch("broadcast.turn._fetch_ice_servers", return_value=fake_ice) as mock_fetch:
        res1 = get_cloudflare_turn_credentials()
        assert res1 == fake_ice
        assert mock_fetch.call_count == 1

        # Second call within soft TTL: zero external calls
        res2 = get_cloudflare_turn_credentials()
        assert res2 == fake_ice
        assert mock_fetch.call_count == 1


def test_turn_credentials_stale_while_revalidate(settings):
    settings.CLOUDFLARE_TURN_KEY_ID = "key-123"
    settings.CLOUDFLARE_TURN_API_TOKEN = "token-abc"

    initial_ice = [{"urls": ["turn:turn.cloudflare.com:3478"]}]
    refreshed_ice = [{"urls": ["turn:turn.cloudflare.com:5349"]}]

    now = time.time()
    # Cache payload with soft_expires_at in the past
    payload = {
        "ice_servers": initial_ice,
        "fetched_at": now - 90000,
        "soft_expires_at": now - 3600,
    }
    cache.set(_CACHE_KEY, payload, _DEFAULT_TTL_SECONDS)

    with patch("broadcast.turn._fetch_ice_servers", return_value=refreshed_ice) as mock_fetch:
        # First call triggers background refresh and updates cache
        res = get_cloudflare_turn_credentials()
        # Returns either the existing valid or refreshed
        assert res in (initial_ice, refreshed_ice)
        assert mock_fetch.call_count == 1


def test_turn_credentials_handles_legacy_list_format(settings):
    settings.CLOUDFLARE_TURN_KEY_ID = "key-123"
    settings.CLOUDFLARE_TURN_API_TOKEN = "token-abc"

    legacy_ice = [{"urls": ["stun:stun.cloudflare.com:3478"]}]
    cache.set(_CACHE_KEY, legacy_ice, 3600)

    with patch("broadcast.turn._fetch_ice_servers") as mock_fetch:
        res = get_cloudflare_turn_credentials()
        assert res == legacy_ice
        mock_fetch.assert_not_called()


@pytest.mark.django_db
def test_question_results_summary_mode(client):
    from accounts.models import User
    from classes.models import Batch, BatchStudent, LabClass

    teacher = User.objects.create_user("prof_opt", password="password123", is_teacher=True)
    batch = Batch.objects.create(teacher=teacher, name="CS-OPT")
    student = BatchStudent.objects.create(batch=batch, roll_number="21BCS999", name="Alice Opt")
    active_class = LabClass.objects.create(name="Opt Lab", teacher=teacher, batch=batch)
    active_class.start()

    client.force_login(teacher)

    q = ClassQuestion.objects.create(
        lab_class=active_class,
        title="Test Challenge",
        description_markdown="Description",
        is_published=True,
    )
    att = active_class.attendance.create(
        student=student,
        name=student.name,
        roll_number=student.roll_number,
    )
    ClassQuestionSubmission.objects.create(
        attendance=att,
        question=q,
        language="python",
        code="def solve(): return 42",
        browser_check="passed",
        verdict="correct",
        test_results=[{"passed": True, "durationMs": 5}],
    )

    url = reverse("classes:question-results-api", kwargs={"code": active_class.code, "pk": q.pk})

    # Summary mode: code and test_results are omitted
    summary_resp = client.get(f"{url}?summary=1")
    assert summary_resp.status_code == 200
    summary_data = summary_resp.json()
    assert summary_data["submitted_count"] == 1
    assert summary_data["correct_count"] == 1
    sub = summary_data["submissions"][0]
    assert sub["roll_number"] == student.roll_number
    assert "code" not in sub
    assert "test_results" not in sub

    # Roll detail mode: returns full code and test_results for the single student
    detail_resp = client.get(f"{url}?roll={student.roll_number}")
    assert detail_resp.status_code == 200
    detail_data = detail_resp.json()
    assert detail_data["status"] == "ok"
    assert detail_data["roll_number"] == student.roll_number
    assert detail_data["code"] == "def solve(): return 42"
    assert len(detail_data["test_results"]) == 1

    # Default mode: returns full list with code and test_results for backward compatibility
    default_resp = client.get(url)
    assert default_resp.status_code == 200
    default_data = default_resp.json()
    assert "code" in default_data["submissions"][0]
    assert "test_results" in default_data["submissions"][0]
