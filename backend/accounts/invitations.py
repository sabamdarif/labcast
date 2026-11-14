# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Manage teacher invitations and allauth activation after email verification."""

import hashlib
import ipaddress
import secrets
from datetime import timedelta

from allauth.account.adapter import DefaultAccountAdapter
from allauth.account.models import EmailAddress
from allauth.account.signals import email_confirmed
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.mixins import UserPassesTestMixin
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Count
from django.db.models.functions import Lower
from django.dispatch import receiver
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views import View

from .models import TeacherInvitation, User

INVITE_SESSION = "teacher_invitation"


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def pending(request):
    return pending_invitations(request).first()


def pending_invitations(request):
    return TeacherInvitation.objects.filter(
        digest=request.session.get(INVITE_SESSION, ""),
        expires_at__gt=timezone.now(),
        redeemed_at__isnull=True,
    )


def activate(user, email):
    with transaction.atomic():
        invite = TeacherInvitation.objects.select_for_update().filter(
            email=email.lower(), expires_at__gt=timezone.now(), redeemed_at__isnull=True
        ).first()
        if invite and invite.user_id == user.pk:
            user.is_teacher = True
            user.save(update_fields=["is_teacher"])
            invite.redeemed_at = timezone.now()
            invite.save(update_fields=["redeemed_at"])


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
        invite = pending(request)
        return bool(invite and not invite.user_id)

    def clean_email(self, email):
        return super().clean_email(email).lower()

    @transaction.atomic
    def save_user(self, request, user, form, commit=True):
        if not commit:
            return super().save_user(request, user, form, commit=False)
        from allauth.core.exceptions import ImmediateHttpResponse

        invite = pending_invitations(request).select_for_update().filter(
            email=form.cleaned_data.get("email", "").lower(),
            user__isnull=True,
        ).first()
        if not invite:
            messages.error(request, "Use the email address from your teacher invitation.")
            raise ImmediateHttpResponse(redirect("accounts:login"))
        user = super().save_user(request, user, form)
        invite.user = user
        invite.save(update_fields=["user"])
        return user


@receiver(email_confirmed)
def activate_teacher(sender, request, email_address, **kwargs):
    activate(email_address.user, email_address.email)


class GoogleAdapter(DefaultSocialAccountAdapter):
    def is_open_for_signup(self, request, sociallogin):
        invite = pending(request)
        return bool(invite and not invite.user_id and any(
            address.verified and address.email.lower() == invite.email
            for address in sociallogin.email_addresses
        ))

    @transaction.atomic
    def save_user(self, request, sociallogin, form=None):
        from allauth.core.exceptions import ImmediateHttpResponse

        invite = pending_invitations(request).select_for_update().filter(
            user__isnull=True,
        ).first()
        if not invite or not any(
            address.verified and address.email.lower() == invite.email
            for address in sociallogin.email_addresses
        ) or (form is not None and form.cleaned_data.get("email", "").lower() != invite.email):
            messages.error(request, "Sign in to Google with the email on your invitation.")
            raise ImmediateHttpResponse(redirect("accounts:login"))
        user = super().save_user(request, sociallogin, form)
        invite.user = user
        invite.save(update_fields=["user"])
        activate(user, invite.email)
        return user


class InviteForm(forms.Form):
    email = forms.EmailField()
    legacy_username = forms.CharField(max_length=150, required=False)


class TeacherInvitationsView(UserPassesTestMixin, View):
    def test_func(self):
        return self.request.user.is_superuser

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
            if not user:
                form.add_error("legacy_username", "Choose an existing teacher username.")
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
        except (OSError, ValueError):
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
        request.session[INVITE_SESSION] = invitation.digest
        user = invitation.user
        if user is not None:
            if User.objects.filter(email__iexact=invitation.email).exclude(pk=user.pk).exists():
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
            activate(user, invitation.email)
            return redirect("account_reset_password")
        return redirect("account_signup")
