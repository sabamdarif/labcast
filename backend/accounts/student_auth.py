# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Verify roster email and manage student-only Django sessions."""

import hashlib
import secrets
from datetime import timedelta
from smtplib import SMTPException

from django.contrib import messages
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.password_validation import (
    CommonPasswordValidator,
    MinimumLengthValidator,
    NumericPasswordValidator,
    validate_password,
)
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.db import transaction
from django.http import JsonResponse
from django.middleware.csrf import rotate_token
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac
from django.utils.http import url_has_allowed_host_and_scheme
from django.views import View
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_POST

from classes.models import Batch, BatchStudent, StudentSetupCode
from security.models import BannedRoll

from .models import StudentAccount, User
from .views import TeacherRequiredMixin

SESSION_KEY = "student_account"
CODE_LIFETIME = timedelta(minutes=15)
CODE_ATTEMPTS = 5
RESET_LIFETIME = timedelta(hours=1)
PASSWORD_VALIDATORS = (
    MinimumLengthValidator(min_length=8),
    CommonPasswordValidator(),
    NumericPasswordValidator(),
)


def student_memberships(request):
    session = request.session.get(SESSION_KEY, {})
    if session.get("id") is None or session.get("version") is None:
        return BatchStudent.objects.none()
    return BatchStudent.objects.filter(
        is_enrolled=True, account_id=session["id"],
        account__session_version=session.get("version"),
    )


def current_account(request):
    session = request.session.get(SESSION_KEY, {})
    if session.get("id") is None:
        return None
    return StudentAccount.objects.filter(
        pk=session["id"], session_version=session.get("version"),
    ).first()


def student_login_redirect(request):
    return redirect(reverse("accounts:login", query={
        "role": "student", "next": request.get_full_path(),
    }))


def _limited(request, scope, identifier, attempts, seconds):
    ip = request.META.get("HTTP_X_LABCAST_CLIENT_IP") or request.META.get("REMOTE_ADDR", "")
    for value, limit in ((identifier, attempts), (ip, attempts * 250)):
        key = "student:" + salted_hmac(scope, value, algorithm="sha256").hexdigest()
        if cache.add(key, 1, timeout=seconds):
            continue
        try:
            if cache.incr(key) > limit:
                return True
        except ValueError:
            if not cache.add(key, 1, timeout=seconds):
                return True
    return False


def _password(request):
    password = request.POST.get("password", "")
    if len(password) > 128:
        raise ValidationError("Use a password with at most 128 characters.")
    if password != request.POST.get("confirm_password", ""):
        raise ValidationError("The passwords must match.")
    validate_password(password, password_validators=PASSWORD_VALIDATORS)
    return password


def _sign_in(request, account):
    request.session.cycle_key()
    rotate_token(request)
    request.session.pop("labcast_student", None)
    request.session.pop("labcast_exam", None)
    request.session[SESSION_KEY] = {"id": account.pk, "version": account.session_version}


@sensitive_post_parameters("password")
@never_cache
def student_login(request):
    target = request.POST.get("next") or request.GET.get("next", "")
    if not url_has_allowed_host_and_scheme(
        target, {request.get_host()}, require_https=request.is_secure(),
    ) or not target.startswith("/"):
        target = reverse("students:dashboard")
    is_ajax = (
        request.headers.get("x-requested-with") == "XMLHttpRequest"
        or "application/json" in request.headers.get("Accept", "")
    )
    if request.method == "POST":
        email = request.POST.get("email", "").strip().lower()
        password = request.POST.get("password", "")
        error_msg = None

        if not email or not password or len(email) > 254 or len(password) > 128:
            error_msg = "Please enter a valid email and password."
        elif _limited(request, "login", email, 12, 15 * 60):
            error_msg = "Too many sign-in attempts. Please try again in 15 minutes."
        elif User.objects.filter(email__iexact=email).exists():
            error_msg = (
                "This email is registered as a teacher account. "
                "Please switch to Teacher Sign In above."
            )
        else:
            account = StudentAccount.objects.filter(email=email).first()
            if account is None:
                if BatchStudent.objects.filter(email__iexact=email, is_enrolled=True).exists():
                    error_msg = (
                        "This email is on a batch roster but has not been activated. "
                        "Use your batch setup link to create your password."
                    )
                elif BatchStudent.objects.filter(email__iexact=email, is_enrolled=False).exists():
                    error_msg = "Your roster enrollment is inactive. Contact your instructor."
                else:
                    error_msg = (
                        "No student account found with this email. "
                        "Check the spelling or ask your teacher for your batch setup link."
                    )
            elif not check_password(password, account.password):
                error_msg = (
                    "Incorrect password. Please try again or ask your teacher for a password reset."
                )
            else:
                memberships = BatchStudent.objects.filter(account=account, is_enrolled=True)
                if not memberships.exists():
                    error_msg = "Your student account is not enrolled in any active batch."
                elif all(BannedRoll.is_banned(m.batch_id, m.roll_number) for m in memberships):
                    error_msg = (
                        "Your account has been banned by your teacher. Contact your instructor."
                    )
                else:
                    _sign_in(request, account)
                    if is_ajax:
                        return JsonResponse({"ok": True, "redirect": target})
                    return redirect(target)

        if is_ajax:
            return JsonResponse({"ok": False, "error": error_msg}, status=400)

        messages.error(request, error_msg)

    elif current_account(request):
        return redirect(target)
    query = {"role": "student"}
    if target != reverse("students:dashboard"):
        query["next"] = target
    return redirect(reverse("accounts:login", query=query))


@require_POST
def student_logout(request):
    if grant := request.session.get("labcast_student"):
        from attendance.models import Attendance

        Attendance.objects.filter(
            pk=grant.get("attendance_id"), student__in=student_memberships(request),
            left_at__isnull=True,
        ).update(left_at=timezone.now())
    for key in (SESSION_KEY, "labcast_student", "labcast_exam", "student_setup"):
        request.session.pop(key, None)
    request.session.cycle_key()
    rotate_token(request)
    return redirect("students:login")


def _code_digest(batch, student, nonce, code):
    return salted_hmac(
        "labcast.student-setup", f"{batch.setup_token}:{student.email}:{nonce}:{code}",
        algorithm="sha256",
    ).hexdigest()


def _send_code(request, batch):
    email = request.POST.get("email", "").strip().lower()
    if not email or len(email) > 254:
        messages.error(request, "Please enter a valid email address.")
        return
    if _limited(request, "setup", f"{batch.pk}:{email}", 4, 900):
        messages.error(request, "Too many setup attempts. Please try again in 15 minutes.")
        return
    if User.objects.filter(email__iexact=email).exists():
        messages.error(request, "This email is registered as a teacher account.")
        return
    student = batch.students.filter(email__iexact=email).first()
    if student is None:
        messages.error(request, "This email is not registered on the batch roster.")
        return
    if not student.is_enrolled:
        messages.error(request, "Your roster enrollment is inactive. Contact your instructor.")
        return
    if BannedRoll.is_banned(batch, student.roll_number):
        messages.error(
            request, "Your account has been banned by your teacher. Contact your instructor.",
        )
        return
    if student.account_id:
        messages.error(request, "This account is already activated. Please sign in.")
        return
    nonce = secrets.token_urlsafe(24)
    code = f"{secrets.randbelow(1_000_000):06}"
    verification, _ = StudentSetupCode.objects.update_or_create(
        student=student,
        defaults={
            "digest": _code_digest(batch, student, nonce, code),
            "expires_at": timezone.now() + CODE_LIFETIME,
            "attempts": 0,
        },
    )
    try:
        send_mail(
            "LabCast student setup code", f"Your setup code is {code}. It expires in 15 minutes.",
            None, [student.email],
        )
    except (SMTPException, OSError):
        StudentSetupCode.objects.filter(pk=verification.pk, digest=verification.digest).delete()
        messages.error(request, "Email delivery is unavailable. Please try again later.")
        return
    request.session["student_setup"] = {
        "batch": batch.pk, "student": student.pk, "nonce": nonce, "email": email,
    }


@transaction.atomic
def _activate(request, batch):
    setup = request.session.get("student_setup", {})
    if setup.get("batch") != batch.pk or not setup.get("student"):
        return None
    locked_batch = Batch.objects.select_for_update().filter(
        pk=batch.pk, setup_token=batch.setup_token,
    ).first()
    if locked_batch is None:
        return None
    student = locked_batch.students.select_for_update().filter(
        pk=setup["student"], is_enrolled=True, account__isnull=True,
    ).exclude(email="").first()
    if student is None or BannedRoll.is_banned(locked_batch, student.roll_number):
        return None
    verification = StudentSetupCode.objects.select_for_update().filter(
        student=student, expires_at__gt=timezone.now(), attempts__lt=CODE_ATTEMPTS,
    ).first()
    if verification is None:
        return None
    code = request.POST.get("code", "")
    if len(code) != 6 or not constant_time_compare(
        verification.digest, _code_digest(batch, student, setup["nonce"], code),
    ):
        verification.attempts += 1
        verification.save(update_fields=["attempts"])
        return None
    account, created = StudentAccount.objects.get_or_create(
        email=student.email, defaults={"password": make_password(_password(request))},
    )
    student.account = account
    student.save(update_fields=["account"])
    verification.delete()
    return account, created


@sensitive_post_parameters("password", "confirm_password", "code")
@never_cache
def student_setup(request, token):
    batch = get_object_or_404(Batch, setup_token=token)
    if request.method == "POST":
        is_ajax = (
            request.headers.get("x-requested-with") == "XMLHttpRequest"
            or "application/json" in request.headers.get("Accept", "")
        )
        if request.POST.get("action") == "send":
            _send_code(request, batch)
            if is_ajax:
                storage = messages.get_messages(request)
                error_msgs = [str(m) for m in storage if m.level >= messages.constants.ERROR]
                if error_msgs:
                    return JsonResponse({"ok": False, "error": error_msgs[0]}, status=400)
                return JsonResponse({"ok": True})
            return redirect("students:setup", token=token)
        try:
            result = _activate(request, batch)
        except ValidationError as error:
            if is_ajax:
                return JsonResponse({"ok": False, "error": error.messages[0]}, status=400)
            for message in error.messages:
                messages.error(request, message)
        else:
            if result:
                account, created = result
                request.session.pop("student_setup", None)
                if created:
                    _sign_in(request, account)
                    if is_ajax:
                        return JsonResponse({"ok": True, "redirect": reverse("students:dashboard")})
                    return redirect("students:dashboard")
                messages.success(request, "Batch added. Sign in with your existing password.")
                if is_ajax:
                    return JsonResponse({"ok": True, "redirect": reverse("students:login")})
                return redirect("students:login")
            if is_ajax:
                return JsonResponse(
                    {"ok": False, "error": "The code is invalid or expired. Request a new code."},
                    status=400,
                )
            messages.error(request, "The code is invalid or expired. Request a new code.")
    setup_info = request.session.get("student_setup", {})
    code_requested = setup_info.get("batch") == batch.pk and bool(setup_info.get("student"))
    return render(request, "students/auth.html", {
        "stage": "setup",
        "batch": batch,
        "code_requested": code_requested,
        "email": setup_info.get("email", "") if code_requested else "",
    })


class BatchSetupLinkView(TeacherRequiredMixin, View):
    """Create or replace the reusable setup URL for an owned batch."""

    def post(self, request, pk):
        batch = get_object_or_404(Batch, pk=pk, teacher=request.user)
        batch.setup_token = secrets.token_urlsafe(32)
        batch.save(update_fields=["setup_token"])
        return redirect(reverse("batch-detail", args=[pk]) + "#roster")


class SendStudentResetView(TeacherRequiredMixin, View):
    """Send recovery to the verified address held by the student account."""

    def post(self, request, pk, student_id):
        student = get_object_or_404(
            BatchStudent.objects.select_related("account"), batch_id=pk, pk=student_id,
            batch__teacher=request.user, is_enrolled=True, account__isnull=False,
        )
        account = student.account
        assert account is not None
        if _limited(request, "reset", account.email, 4, 900):
            messages.error(request, "Please wait before sending another reset link.")
        else:
            token = secrets.token_urlsafe(32)
            path = reverse("students:reset", args=[account.pk, token])
            link = request.build_absolute_uri(path)
            digest = hashlib.sha256(token.encode()).hexdigest()
            account.reset_digest = digest
            account.reset_expires_at = timezone.now() + RESET_LIFETIME
            account.save(update_fields=["reset_digest", "reset_expires_at"])
            try:
                send_mail(
                    "Reset your LabCast password",
                    f"Choose a new password within one hour:\n{link}",
                    None, [account.email],
                )
            except (SMTPException, OSError):
                StudentAccount.objects.filter(pk=account.pk, reset_digest=digest).update(
                    reset_digest="", reset_expires_at=None,
                )
                messages.error(request, "Email delivery is unavailable. Please try again later.")
            else:
                messages.success(request, "Password reset link sent.")
        return redirect(reverse("batch-detail", args=[pk]) + "#roster")


@sensitive_post_parameters("password", "confirm_password")
@never_cache
def student_reset(request, pk, token):
    accounts = StudentAccount.objects.filter(
        pk=pk, reset_digest=hashlib.sha256(token.encode()).hexdigest(),
        reset_expires_at__gt=timezone.now(),
    )
    account = accounts.first()
    if account is None:
        return render(request, "students/auth.html", {"stage": "expired"}, status=410)
    if request.method == "POST":
        try:
            password = _password(request)
        except ValidationError as error:
            for message in error.messages:
                messages.error(request, message)
        else:
            if not accounts.update(
                password=make_password(password), session_version=account.session_version + 1,
                reset_digest="", reset_expires_at=None,
            ):
                return render(request, "students/auth.html", {"stage": "expired"}, status=410)
            messages.success(request, "Password changed. Sign in with your new password.")
            return redirect("students:login")
    response = render(request, "students/auth.html", {"stage": "reset"})
    response["Referrer-Policy"] = "no-referrer"
    return response
