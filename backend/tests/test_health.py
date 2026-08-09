# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>

import pytest
from django.urls import reverse


@pytest.mark.django_db
def test_health_check(client):
    url = reverse("health")
    response = client.get(url)
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "labcast-django"}
