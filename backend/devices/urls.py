# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
# The standalone student enrollment pages (enroll/ and enroll/status/) are removed
# in the refactor. Enrollment now happens either by the teacher adding a lab IP on
# the dashboard, or by a student sending 'Ask To Join' from the class page. This
# module is kept only so the `devices` app still has an app_name for reverse().
from typing import Any

app_name = "devices"

urlpatterns: list[Any] = []
