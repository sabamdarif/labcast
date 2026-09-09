# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
# SPDX-FileCopyrightText: 2026 DEV_Faizan <238895052+faizanfatmi@users.noreply.github.com>
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.db.models import Count
from django.shortcuts import redirect
from django.views.generic import TemplateView

from classes.models import ClassStatus, LabClass
from devices.models import AccessRequest, AccessRequestStatus, Device, DeviceRole, DeviceStatus


class TeacherRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    """Restrict a view to authenticated teachers only."""

    def test_func(self) -> bool:
        return self.request.user.is_teacher  # type: ignore[attr-defined]


class TeacherDeviceRequiredMixin(TeacherRequiredMixin):
    """
    Require a Django login **and** a valid teacher device PAT (identity = PAT).
    """

    def test_func(self) -> bool:
        token = getattr(self.request, "device_token", None)  # type: ignore[attr-defined]
        return bool(
            super().test_func()
            and token is not None
            and token.device.role == DeviceRole.TEACHER
            and token.device.is_authorized
        )


class RootRedirectView(LoginRequiredMixin, TemplateView):
    """Role-based landing at '/': teachers -> dashboard, admins -> /host/."""

    def get(self, request):  # type: ignore[override]
        if request.user.is_superuser:  # type: ignore[attr-defined]
            return redirect("host:home")
        return redirect("dashboard")


class DashboardView(TeacherRequiredMixin, TemplateView):
    """Class Overview: stat cards, live banner, Create Class, past-class history."""

    template_name = "dashboard/home.html"

    def get_context_data(self, **kwargs):  # type: ignore[override]
        ctx = super().get_context_data(**kwargs)
        user = self.request.user
        ctx["student_count"] = (
            Device.objects.filter(attendance__isnull=False).distinct().count()
        )
        ctx["active_class"] = (
            LabClass.objects.filter(teacher=user, status=ClassStatus.ACTIVE).first()
        )
        ctx["blocked_device_count"] = Device.objects.filter(
            status=DeviceStatus.BLOCKED
        ).count()
        ctx["pending_request_count"] = AccessRequest.objects.filter(
            status=AccessRequestStatus.PENDING
        ).count()
        ctx["classes"] = (
            LabClass.objects.filter(teacher=user)
            .annotate(joined_count=Count("attendance"))
            .order_by("-created_at")[:50]
        )
        return ctx
