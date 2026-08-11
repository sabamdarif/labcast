# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.views.generic import TemplateView

from accounts.models import Student
from classes.models import ClassStatus, LabClass
from devices.models import AccessRequest, AccessRequestStatus, Device, DeviceStatus


class TeacherRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    """Restrict a view to authenticated teachers only."""

    def test_func(self) -> bool:
        return self.request.user.is_teacher  # type: ignore[attr-defined]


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
        return ctx
