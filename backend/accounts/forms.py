# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
from django import forms
from django.contrib.auth.forms import AuthenticationForm


class UnifiedAuthenticationForm(AuthenticationForm):
    """
    Authentication form for the unified classroom portal (/accounts/login/).
    Explicitly prohibits host (superuser) accounts from authenticating here.
    """

    error_messages = {
        **AuthenticationForm.error_messages,
        "invalid_login": "Invalid username or password. Please try again.",
        "host_account_disallowed": (
            "Host administrator accounts cannot sign in from the classroom portal. "
            "Please use the Host login page."
        ),
    }

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if getattr(user, "is_superuser", False):
            raise forms.ValidationError(
                self.error_messages["host_account_disallowed"],
                code="host_account_disallowed",
            )


class HostAuthenticationForm(AuthenticationForm):
    """
    Authentication form for the host administrative portal (/host/login/).
    Restricts authentication exclusively to host (superuser) accounts.
    """

    username = forms.CharField(
        label="Host Username",
        widget=forms.TextInput(
            attrs={
                "class": "form-input",
                "placeholder": "Enter host username",
                "autocomplete": "username",
                "autofocus": True,
            }
        ),
    )
    password = forms.CharField(
        label="Password",
        strip=False,
        widget=forms.PasswordInput(
            attrs={
                "class": "form-input",
                "placeholder": "Enter password",
                "autocomplete": "current-password",
            }
        ),
    )

    error_messages = {
        **AuthenticationForm.error_messages,
        "invalid_login": "Invalid username or password. Please try again.",
        "non_host_disallowed": (
            "Access restricted: Only host administrator accounts may sign in here."
        ),
    }

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not getattr(user, "is_superuser", False):
            raise forms.ValidationError(
                self.error_messages["non_host_disallowed"],
                code="non_host_disallowed",
            )
