# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Authentication forms for the unified classroom portal."""

from allauth.account.forms import LoginForm
from django import forms
from django.contrib.auth.forms import AuthenticationForm

from .models import StudentAccount, User


class UnifiedAuthenticationForm(AuthenticationForm):
    """Authentication form for the unified classroom portal (/accounts/login/)."""

    error_messages = {
        **AuthenticationForm.error_messages,
        "invalid_login": "Invalid username or password. Please try again.",
    }


class TeacherLoginForm(LoginForm):
    """Teacher login form with role cross-checking and explicit error messages."""

    def _clean_with_password(self, credentials: dict):
        login_val = self.cleaned_data.get("login", "").strip()

        if StudentAccount.objects.filter(email__iexact=login_val).exists():
            raise forms.ValidationError(
                "This email is registered as a student account. "
                "Please switch to Student Access above."
            )
        existing_teacher = User.objects.filter(email__iexact=login_val).first()
        if existing_teacher is None:
            raise forms.ValidationError("No teacher account found with this email.")

        try:
            return super()._clean_with_password(credentials)
        except forms.ValidationError as e:
            is_rate_limited = (
                getattr(e, "code", None) == "too_many_login_attempts"
                or "too many" in str(e).lower()
            )
            if is_rate_limited:
                raise
            raise forms.ValidationError(
                "Incorrect password. Please try again or use 'Forgot password?'."
            )

