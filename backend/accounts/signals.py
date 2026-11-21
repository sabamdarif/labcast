# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Record account security events without storing authentication secrets."""

from allauth.account import signals as account
from allauth.mfa import signals as mfa
from allauth.socialaccount import signals as social
from django.dispatch import receiver

from security.events import log_event

EVENTS = {
    account.password_changed: "password_changed",
    account.password_set: "password_set",
    account.password_reset: "password_reset",
    account.email_changed: "email_changed",
    mfa.authenticator_added: "authenticator_added",
    mfa.authenticator_removed: "authenticator_removed",
    mfa.authenticator_reset: "authenticator_reset",
    social.social_account_added: "social_account_added",
    social.social_account_removed: "social_account_removed",
}


@receiver(account.password_changed)
@receiver(account.password_set)
@receiver(account.password_reset)
@receiver(account.email_changed)
@receiver(mfa.authenticator_added)
@receiver(mfa.authenticator_removed)
@receiver(mfa.authenticator_reset)
@receiver(social.social_account_added)
@receiver(social.social_account_removed)
def account_changed(sender, request, signal, user=None, **kwargs):
    subject = user or getattr(request, "user", None)
    if subject and subject.is_authenticated:
        log_event(EVENTS[signal], detail=f"user_id={subject.pk}")
