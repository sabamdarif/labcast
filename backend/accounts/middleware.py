# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Protect account responses and recover from transactional email outages."""

import logging
from smtplib import SMTPException

from django.shortcuts import render
from django.utils.deprecation import MiddlewareMixin

logger = logging.getLogger(__name__)


class AccountSecurityMiddleware(MiddlewareMixin):
    def process_response(self, request, response):
        if request.path.startswith("/accounts/"):
            response["Cache-Control"] = "no-store, private"
            response["Referrer-Policy"] = "same-origin"
        return response

    def process_exception(self, request, exception):
        if request.path.startswith("/accounts/") and isinstance(
            exception, (SMTPException, OSError),
        ):
            logger.error("Account email delivery failed: %s", type(exception).__name__)
            return render(request, "account/email_unavailable.html", status=503)
        return None
