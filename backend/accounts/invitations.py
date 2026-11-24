# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Manage teacher invitations and allauth activation after email verification."""

import hashlib
import ipaddress
import secrets
from datetime import timedelta
from smtplib import SMTPException
from typing import Any, cast

from allauth.account.adapter import DefaultAccountAdapter
from allauth.account.decorators import reauthentication_required
from allauth.account.models import EmailAddress
from allauth.account.signals import email_confirmed
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.mixins import UserPassesTestMixin
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Count, Q
from django.db.models.functions import Lower
from django.dispatch import receiver
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views import View

from .models import TeacherInvitation, User

INVITE_SESSION = "teacher_invitation"


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def pending(request):
    return pending_invitations(request).first()


def pending_invitations(request):
    session_digest = (
        request.session.get(INVITE_SESSION, "")
        if request and hasattr(request, "session")
        else ""
    )
    return TeacherInvitation.objects.filter(
        digest=session_digest,
        expires_at__gt=timezone.now(),
        redeemed_at__isnull=True,
    )


@transaction.atomic
def activate(request, user, email):
    if not user.is_active or not EmailAddress.objects.filter(
        user=user, email__iexact=email, verified=True,
    ).exists():
        return
    if not user.is_teacher:
        user.is_teacher = True
        user.save(update_fields=["is_teacher"])
    pending_invitations(request).filter(
        Q(user=user) | Q(user__isnull=True), email__iexact=email,
    ).update(user=user, redeemed_at=timezone.now())
    if request:
        request.session.pop(INVITE_SESSION, None)


class AccountAdapter(DefaultAccountAdapter):
    def get_client_ip(self, request):
        address = request.headers.get("X-LabCast-Client-IP") or request.META.get("REMOTE_ADDR")
        if address:
            try:
                return str(ipaddress.ip_address(address))
            except ValueError:
                pass
        return super().get_client_ip(request)

    def is_open_for_signup(self, request):
        return True

    def clean_email(self, email):
        email = super().clean_email(email).lower()
        invitation = pending(self.request)
        if invitation and invitation.email.casefold() != email.casefold():
            raise forms.ValidationError("Use the email address this invitation was sent to.")
        return email

    def add_message(
        self,
        request,
        level,
        message_template=None,
        message_context=None,
        extra_tags="",
        message=None,
    ):
        if message_template == "account/messages/logged_in.txt":
            return
        super().add_message(
            request,
            level,
            message_template=message_template,
            message_context=message_context,
            extra_tags=extra_tags,
            message=message,
        )


@receiver(email_confirmed)
def activate_teacher(sender, request, email_address, **kwargs):
    activate(request, email_address.user, email_address.email)


class GoogleAdapter(DefaultSocialAccountAdapter):
    def is_open_for_signup(self, request, sociallogin):
        invitation = pending(request)
        return bool(sociallogin.user) and (
            not invitation or invitation.email.casefold() == sociallogin.user.email.casefold()
        )

    @transaction.atomic
    def save_user(self, request, sociallogin, form=None):
        if sociallogin.user is None:
            raise forms.ValidationError("Google did not provide an account identity.")
        user = super().save_user(request, sociallogin, form)
        activate(request, user, user.email)
        return user


class InviteForm(forms.Form):
    email = forms.EmailField()
    legacy_username = forms.CharField(max_length=150, required=False)


@method_decorator(cast(Any, reauthentication_required)(app="allauth.account"), name="post")
class TeacherInvitationsView(UserPassesTestMixin, View):
    def test_func(self):
        return self.request.user.is_active and self.request.user.is_superuser and (
            EmailAddress.objects.filter(user=self.request.user, verified=True).exists()
        )

    def get(self, request):
        return self.render(request, InviteForm())

    def render(self, request, form):
        teachers = User.objects.filter(is_teacher=True, is_superuser=False)
        duplicates = list(
            teachers.exclude(email="").values(address=Lower("email"))
            .annotate(accounts=Count("pk")).filter(accounts__gt=1).values_list("address", flat=True)
        )
        return render(request, "accounts/invitations.html", {
            "form": form, "invitations": TeacherInvitation.objects.order_by("-id")[:100],
            "missing_email": teachers.filter(email="").order_by("username"),
            "duplicate_emails": duplicates,
        })

    def post(self, request):
        action = request.POST.get("action")
        if action == "revoke":
            invite_id = request.POST.get("invite", "")
            if not invite_id.isascii() or not invite_id.isdigit() or len(invite_id) > 18:
                return redirect("accounts:invitations")
            TeacherInvitation.objects.filter(
                pk=invite_id, redeemed_at__isnull=True
            ).update(expires_at=timezone.now())
            return redirect("accounts:invitations")
        form = InviteForm(request.POST)
        if not form.is_valid():
            return self.render(request, form)
        email = form.cleaned_data["email"].lower()
        username = form.cleaned_data["legacy_username"]
        user = None
        if username:
            user = User.objects.filter(username=username, is_teacher=True).first()
            if not user or not user.is_active:
                form.add_error("legacy_username", "Choose an active teacher username.")
                return self.render(request, form)
            if EmailAddress.objects.filter(user=user, verified=True).exclude(
                email__iexact=email,
            ).exists():
                form.add_error("legacy_username", "This teacher already has a verified email.")
                return self.render(request, form)
        existing = TeacherInvitation.objects.filter(email=email).first()
        if existing and existing.redeemed_at:
            form.add_error("email", "This invitation has already been redeemed.")
            return self.render(request, form)
        if existing and existing.user_id and not username:
            user = existing.user
        conflicts = User.objects.filter(email__iexact=email)
        if user:
            conflicts = conflicts.exclude(pk=user.pk)
        addresses = EmailAddress.objects.filter(email__iexact=email)
        if user:
            addresses = addresses.exclude(user=user)
        if conflicts.exists() or addresses.exists():
            form.add_error("email", "Resolve the existing account's email before inviting.")
            return self.render(request, form)

        token = secrets.token_urlsafe(32)
        with transaction.atomic():
            if user:
                User.objects.select_for_update().get(pk=user.pk)
                TeacherInvitation.objects.filter(user=user, redeemed_at__isnull=True).exclude(
                    email=email
                ).update(expires_at=timezone.now())
            TeacherInvitation.objects.update_or_create(email=email, defaults={
                "user": user, "digest": digest(token),
                "expires_at": timezone.now() + timedelta(days=3),
            })
        link = request.build_absolute_uri(reverse("accounts:accept-invite", args=[token]))
        try:
            send_mail(
                "Your LabCast teacher invitation",
                f"Open this invitation within three days to set up your teacher account.\n\n{link}",
                settings.DEFAULT_FROM_EMAIL,
                [email],
            )
        except (SMTPException, OSError, ValueError):
            messages.error(request, "Email delivery failed. Submit the same address to resend.")
        else:
            messages.success(request, "Teacher invitation sent.")
        return redirect("accounts:invitations")


class AcceptInvitationView(View):
    def get(self, request, token):
        invitation = get_object_or_404(
            TeacherInvitation, digest=digest(token),
            expires_at__gt=timezone.now(), redeemed_at__isnull=True,
        )
        response = render(request, "accounts/accept_invitation.html", {"invite": invitation})
        response["Referrer-Policy"] = "no-referrer"
        response["Cache-Control"] = "no-store"
        return response

    @transaction.atomic
    def post(self, request, token):
        invitation = get_object_or_404(
            TeacherInvitation.objects.select_for_update(), digest=digest(token),
            expires_at__gt=timezone.now(), redeemed_at__isnull=True,
        )
        if request.user.is_authenticated and (
            not invitation.user_id or request.user.pk != invitation.user_id
        ):
            messages.error(request, "Sign out before accepting another account's invitation.")
            return redirect("accounts:login")
        request.session[INVITE_SESSION] = invitation.digest
        user = invitation.user
        if user is not None:
            if not user.is_teacher:
                messages.info(request, "Sign in to request a new verification code.")
                return redirect("accounts:login")
            if not user.is_active or EmailAddress.objects.filter(
                user=user, verified=True,
            ).exclude(email__iexact=invitation.email).exists():
                messages.error(request, "This teacher already has a different verified email.")
                return redirect("accounts:login")
            if (
                User.objects.filter(email__iexact=invitation.email).exclude(pk=user.pk).exists()
                or EmailAddress.objects.filter(email__iexact=invitation.email)
                .exclude(user=user).exists()
            ):
                messages.error(request, "The invitation email is already in use.")
                return redirect("accounts:login")
            previous_email_verified = EmailAddress.objects.filter(
                user=user, email=invitation.email, verified=True,
            ).exists()
            EmailAddress.objects.filter(user=user).exclude(email=invitation.email).delete()
            EmailAddress.objects.update_or_create(
                user=user, email=invitation.email, defaults={"primary": True, "verified": True},
            )
            user.email = invitation.email
            if previous_email_verified:
                user.save(update_fields=["email"])
            else:
                user.set_unusable_password()
                user.save(update_fields=["email", "password"])
            activate(request, user, invitation.email)
            return redirect("account_reset_password")
        return redirect("account_signup")
