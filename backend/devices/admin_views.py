# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
# SPDX-FileCopyrightText: 2026 DEV_Faizan <238895052+faizanfatmi@users.noreply.github.com>
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.shortcuts import get_object_or_404, redirect
from django.views.generic import ListView, TemplateView, View

from accounts.models import User
from devices.models import (
    Device,
    DeviceRole,
    DeviceStatus,
    DeviceToken,
)


class AdminRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    """Restrict to superusers only (admin plane)."""

    def test_func(self) -> bool:
        return self.request.user.is_superuser  # type: ignore[attr-defined]


class AdminPanelHomeView(AdminRequiredMixin, TemplateView):
    template_name = "host/home.html"

    def get_context_data(self, **kwargs):  # type: ignore[override]
        ctx = super().get_context_data(**kwargs)
        teacher_devices = Device.objects.filter(role=DeviceRole.TEACHER)
        ctx["teacher_device_count"] = teacher_devices.count()
        ctx["connected_devices"] = teacher_devices.select_related("user").order_by("-last_seen_at")[:10]
        # You can add active sessions count if you have a Class/Session model
        # ctx["active_sessions_count"] = LabClass.objects.filter(status="ACTIVE").count()
        return ctx


class TeacherDeviceListView(AdminRequiredMixin, ListView):
    template_name = "host/teacher_devices.html"
    context_object_name = "devices"

    def get_queryset(self):
        return (
            Device.objects.filter(role=DeviceRole.TEACHER)
            .select_related("user")
            .order_by("-created_at")
        )


class RegisterTeacherDeviceView(AdminRequiredMixin, View):
    """POST — register an IP as a teacher device and create the teacher account."""

    def post(self, request):
        ip = request.POST.get("ip_address", "").strip()
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "").strip()
        label = request.POST.get("label", "").strip()

        # All three required fields must be present.
        if ip and username and password:
            user, _ = User.objects.get_or_create(username=username)
            user.is_teacher = True
            user.set_password(password)
            user.save(update_fields=["is_teacher", "password"])

            device, _ = Device.objects.get_or_create(
                last_seen_ip=ip,
                defaults={"hostname": label, "status": DeviceStatus.APPROVED},
            )
            device.role = DeviceRole.TEACHER
            device.status = DeviceStatus.APPROVED
            device.user = user
            if label:
                device.hostname = label
            device.save(update_fields=["role", "status", "hostname", "user"])

        return redirect("host:teacher-devices")


class RemoveTeacherDeviceView(AdminRequiredMixin, View):
    """POST — demote a teacher device back to student role and revoke it."""

    def post(self, request, pk: int):
        device = get_object_or_404(Device, pk=pk, role=DeviceRole.TEACHER)

        # Revoke the teacher flag on the linked account so they can no longer
        # log in as a teacher; the account itself is preserved.
        linked_user = device.user
        if linked_user is not None:
            linked_user.is_teacher = False
            linked_user.save(update_fields=["is_teacher"])

        device.role = DeviceRole.STUDENT
        device.status = DeviceStatus.REVOKED
        device.user = None
        device.save(update_fields=["role", "status", "user"])
        # §4: removing a teacher device invalidates its PAT immediately — otherwise
        # the cookie on that machine would still assert teacher-device identity.
        DeviceToken.revoke_for(device)
        return redirect("host:teacher-devices")


