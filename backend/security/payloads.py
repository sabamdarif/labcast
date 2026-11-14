# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Parse bounded JSON objects at application write endpoints."""

import json
from typing import Any

from django.core.exceptions import RequestDataTooBig
from django.http import HttpRequest


def json_object(request: HttpRequest, limit: int = 256 * 1024) -> dict[str, Any]:
    try:
        body = request.body
        data = json.loads(body) if len(body) <= limit else None
    except (UnicodeError, ValueError, RequestDataTooBig, RecursionError):
        data = None
    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object within the request size limit.")
    return data


def csv_text(value: str) -> str:
    if value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\r", "\n", "\t")):
        return "'" + value
    return value
