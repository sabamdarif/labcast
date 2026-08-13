# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
# SPDX-FileCopyrightText: 2026 DEV_Faizan <238895052+faizanfatmi@users.noreply.github.com>
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.views.generic import TemplateView

from accounts.models import Student
from classes.models import ClassStatus, LabClass
from devices.models import AccessRequest, AccessRequestStatus, Device, DeviceRole, DeviceStatus


class TeacherRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    """Restrict a view to authenticated teachers only."""

    def test_func(self) -> bool:
        return self.request.user.is_teacher  # type: ignore[attr-defined]


class TeacherDeviceRequiredMixin(TeacherRequiredMixin):
    """
    Require a Django login **and** a valid teacher PAT (R15, master_plan.md §9).

    A PAT is a bearer token: copy the cookie, copy the device identity. So it proves
    only "this is a registered teacher machine", and the password proves "a teacher is
    at it". Neither factor is load-bearing alone — a student who copies a teacher PAT
    still cannot publish, and a leaked password gets nowhere from an unregistered
    device.

    Phase 8 must put this on the publish view. There is nothing to publish before it.
    """

    def test_func(self) -> bool:
        token = getattr(self.request, "device_token", None)  # type: ignore[attr-defined]
        return bool(
            super().test_func()
            and token is not None
            and token.device.role == DeviceRole.TEACHER
            and token.device.is_authorized
        )


class DashboardView(TeacherRequiredMixin, TemplateView):
    template_name = "dashboard/home.html"

    def get_context_data(self, **kwargs):  # type: ignore[override]
        ctx = super().get_context_data(**kwargs)
        ctx["student_count"] = Student.objects.count()
        ctx["pending_device_count"] = Device.objects.filter(
            status=DeviceStatus.PENDING
        ).count()
        ctx["active_class_count"] = LabClass.objects.filter(
            status=ClassStatus.ACTIVE
        ).count()
        ctx["classes"] = LabClass.objects.filter(
            teacher=self.request.user
        ).order_by("-created_at")[:10]
        ctx["pending_request_count"] = AccessRequest.objects.filter(
            status=AccessRequestStatus.PENDING
        ).count()
        ctx["blocked_device_count"] = Device.objects.filter(
            status=DeviceStatus.BLOCKED
        ).count()
        return ctx
