# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
from django.contrib.auth.forms import AuthenticationForm


class UnifiedAuthenticationForm(AuthenticationForm):
    """Authentication form for the unified classroom portal (/accounts/login/)."""

    error_messages = {
        **AuthenticationForm.error_messages,
        "invalid_login": "Invalid username or password. Please try again.",
    }
