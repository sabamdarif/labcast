# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
# SPDX-FileCopyrightText: 2026 DEV_Faizan <238895052+faizanfatmi@users.noreply.github.com>
"""
Authentication and dashboard views for teachers and administrators.
"""

from typing import Any, cast

from allauth.account.decorators import reauthentication_required, verified_email_required
from allauth.account.models import EmailAddress
from allauth.account.views import LoginView, SignupView
from allauth.mfa.models import Authenticator
from allauth.mfa.recovery_codes.views import ViewRecoveryCodesView
from allauth.usersessions.views import ListUserSessionsView
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.db import transaction
from django.db.models import Count, Q
from django.http import JsonResponse
from django.shortcuts import redirect
from django.utils.decorators import method_decorator
from django.views.generic import TemplateView

from classes.forms import BatchForm
from classes.models import Batch, BatchStudent, ClassStatus, LabClass
from exams.models import Exam, ExamStatus

from .forms import TeacherLoginForm
from .models import User


class TeacherRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    """Restrict a view to authenticated teachers only."""

    def test_func(self) -> bool:
        return self.request.user.is_active and self.request.user.is_teacher  # type: ignore[attr-defined]

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and not self.test_func():
            return self.handle_no_permission()
        return cast(Any, verified_email_required)(super().dispatch)(request, *args, **kwargs)


class RootRedirectView(TemplateView):
    """Route the landing page to the current account's dashboard."""

    def get(self, request):  # type: ignore[override]
        from .student_auth import current_account

        if request.user.is_authenticated:
            return redirect("dashboard")
        if current_account(request):
            return redirect("students:dashboard")
        return redirect("accounts:login")


class UnifiedLoginView(LoginView):
    """
    Unified landing and authentication view.
    Renders the unified Student / Teacher portal from LabSphere UX.
    """

    form_class = TeacherLoginForm
    template_name = "accounts/login.html"

    def get_context_data(self, **kwargs):  # type: ignore[override]
        ctx = super().get_context_data(**kwargs)
        ctx["google_enabled"] = bool(settings.GOOGLE_CLIENT_ID and settings.GOOGLE_CLIENT_SECRET)

        if ctx.get("form") and ctx["form"].errors:
            ctx["active_role"] = "teacher"
        elif "role" in self.request.GET:
            ctx["active_role"] = self.request.GET.get("role", "student")
        else:
            ctx["active_role"] = "student"
        return ctx

    def post(self, request, *args, **kwargs):
        is_ajax = (
            request.headers.get("x-requested-with") == "XMLHttpRequest"
            or "application/json" in request.headers.get("Accept", "")
        )
        if is_ajax:
            form = self.get_form()
            if form.is_valid():
                response = self.form_valid(form)
                if response.status_code in (301, 302) and "Location" in response:
                    return JsonResponse({"ok": True, "redirect": response["Location"]})
                return response
            return self.form_invalid(form)
        return super().post(request, *args, **kwargs)

    def form_invalid(self, form):
        if (
            self.request.headers.get("x-requested-with") == "XMLHttpRequest"
            or "application/json" in self.request.headers.get("Accept", "")
        ):
            error_msg = None
            if form.non_field_errors():
                error_msg = form.non_field_errors()[0]
            else:
                for field in form:
                    if field.errors:
                        error_msg = field.errors[0]
                        break
            return JsonResponse(
                {"ok": False, "error": error_msg or "Invalid email or password."},
                status=400,
            )
        return super().form_invalid(form)


class TeacherSignupView(SignupView):
    """
    Teacher registration view.
    Renders instructor account creation with email/password and Google.
    """

    template_name = "account/signup.html"

    def get_context_data(self, **kwargs):  # type: ignore[override]
        ctx = super().get_context_data(**kwargs)
        ctx["google_enabled"] = bool(settings.GOOGLE_CLIENT_ID and settings.GOOGLE_CLIENT_SECRET)
        return ctx



class DashboardView(TeacherRequiredMixin, TemplateView):
    """Class Overview: stat cards, live banner, Create Class, past-class history."""

    template_name = "dashboard/home.html"

    def get_context_data(self, **kwargs):  # type: ignore[override]
        ctx = super().get_context_data(**kwargs)
        user = self.request.user
        assert isinstance(user, User)
        ctx["batches"] = (
            Batch.objects.filter(teacher=user)
            .annotate(student_count=Count(
                "students", filter=Q(students__is_enrolled=True), distinct=True,
            ))
            .order_by("-created_at")
        )
        ctx["student_count"] = BatchStudent.objects.filter(
            batch__teacher=user, is_enrolled=True,
        ).count()
        ctx["active_class"] = (
            LabClass.objects.filter(teacher=user, status=ClassStatus.ACTIVE)
            .select_related("batch")
            .first()
        )
        ctx["active_exam"] = (
            Exam.objects.filter(teacher=user, status=ExamStatus.ACTIVE)
            .select_related("batch")
            .first()
        )
        ctx["exam_count"] = Exam.objects.filter(teacher=user).count()
        ctx["classes"] = (
            LabClass.objects.filter(teacher=user)
            .select_related("batch")
            .annotate(joined_count=Count("attendance"))
            .order_by("-created_at")[:50]
        )
        if "batch_form" not in ctx:
            ctx["batch_form"] = BatchForm(teacher=user)
        return ctx

    def post(self, request, *args, **kwargs):  # type: ignore[override]
        form = BatchForm(request.POST, request.FILES, teacher=request.user)
        if not form.is_valid():
            ctx = self.get_context_data(batch_form=form, show_batch_modal=True)
            return self.render_to_response(ctx)

        name = form.cleaned_data["name"].strip()
        start = form.cleaned_data.get("start_year")
        end = form.cleaned_data.get("end_year")
        batch = Batch.objects.create(
            teacher=request.user,
            name=name,
            start_year=int(start) if start else None,
            end_year=int(end) if end else None,
        )
        upload = form.cleaned_data.get("roster")
        if upload:
            from classes.batch_views import _ingest

            saved, warnings, error = _ingest(batch, upload)
            if error:
                messages.error(request, f"Student list not imported: {error}")
            else:
                messages.success(request, f"Imported {saved} students into “{name}”.")
            for warning in warnings:
                messages.warning(request, warning)

        return redirect("batch-detail", pk=batch.pk)


class AccountSettingsView(TeacherRequiredMixin, TemplateView):
    """Show verified identity, authenticators, and account management links."""

    template_name = "account/settings.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["email_address"] = EmailAddress.objects.filter(
            user=self.request.user, primary=True,
        ).first()
        ctx["has_totp"] = Authenticator.objects.filter(
            user=self.request.user, type=Authenticator.Type.TOTP,
        ).exists()
        return ctx


@method_decorator(
    cast(Any, reauthentication_required)(allow_get=True, app="allauth.account"),
    name="dispatch",
)
class AccountSessionsView(ListUserSessionsView):
    """Require recent authentication before ending other browser sessions."""


class AccountRecoveryCodesView(ViewRecoveryCodesView):
    """Serialize first display with other requests that use the same recovery codes."""

    @transaction.atomic
    def get_context_data(self, **kwargs):
        Authenticator.objects.select_for_update().filter(
            user=self.request.user, type=Authenticator.Type.RECOVERY_CODES,
        ).first()
        return super().get_context_data(**kwargs)
