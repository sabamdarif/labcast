# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Serve Django requests and stream authenticated room changes."""

import os

from django.core.asgi import get_asgi_application

from .room_events import RoomEvents

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
application = RoomEvents(get_asgi_application())
