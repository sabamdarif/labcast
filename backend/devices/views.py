# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
from datetime import timedelta

from django.conf import settings
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from django.views.generic import ListView, TemplateView, View

from accounts.views import TeacherRequiredMixin
from devices.models import AccessRequest, AccessRequestStatus, Device, DeviceStatus
from security.models import BlockRecord, SecurityEvent

# ---------------------------------------------------------------------------
# Student-facing enrollment views (no login required)
# ---------------------------------------------------------------------------


class EnrollView(View):
    """
    GET  — show the enrollment landing page.
    POST — create a Device (if new) and an AccessRequest (if none active), then
           redirect to the status page. Spam protection (Phase 6): a device that
           already has a block, or that creates requests faster than the rate limit
           allows, is blocked instead of honored (§4).
    """

    def get(self, request):
        return TemplateView.as_view(template_name="devices/enroll.html")(request)

    def post(self, request):
        ip = request.client_ip
        device, _ = Device.objects.get_or_create(
            last_seen_ip=ip,
            defaults={"status": DeviceStatus.PENDING},
        )
        # A blocked device gets no new request — it sees the block on the status page.
        # active_for() also lifts an expired block lazily, so a registered IP that
        # crossed midnight starts clean here.
        if BlockRecord.active_for(device) is not None or device.status == DeviceStatus.BLOCKED:
            return redirect("devices:enroll-status")

        # Too many request creations inside the window is repeated-request spam
        # (the dedupe below only allows one live request, so the growth here is
        # reject → re-apply cycling, which is exactly what the block is for).
        window_start = timezone.now() - timedelta(minutes=settings.ENROLL_RATE_WINDOW_MINUTES)
        recent = AccessRequest.objects.filter(
            device=device, created_at__gte=window_start
        ).count()
        if recent >= settings.ENROLL_RATE_LIMIT:
            BlockRecord.block(
                device,
                ip,
                f"{recent} requests within {settings.ENROLL_RATE_WINDOW_MINUTES}m",
            )
            return redirect("devices:enroll-status")

        active = AccessRequestStatus.PENDING
        if not AccessRequest.objects.filter(device=device, status=active).exists():
            # Only create a new request if there is no PENDING one already
            if not AccessRequest.objects.filter(
                device=device, status=AccessRequestStatus.APPROVED
            ).exists():
                AccessRequest.objects.create(device=device, ip_address=ip)
        return redirect("devices:enroll-status")


class EnrollStatusView(TemplateView):
    """Show the most recent access-request status for the requesting IP."""

    template_name = "devices/enroll_status.html"

    def get_context_data(self, **kwargs):  # type: ignore[override]
        ctx = super().get_context_data(**kwargs)
        ip = self.request.client_ip  # type: ignore[attr-defined]
        device = Device.objects.filter(last_seen_ip=ip).first()
        ctx["device"] = device
        ctx["access_request"] = (
            AccessRequest.objects.filter(device=device).first() if device else None
        )
        ctx["block"] = BlockRecord.active_for(device) if device else None
        return ctx


# ---------------------------------------------------------------------------
# Teacher-facing request management views
# ---------------------------------------------------------------------------


class PendingRequestsView(TeacherRequiredMixin, ListView):
    template_name = "devices/pending_requests.html"
    context_object_name = "requests"

    def get_queryset(self):
        return AccessRequest.objects.filter(
            status=AccessRequestStatus.PENDING
        ).select_related("device")


class ApproveRequestView(TeacherRequiredMixin, View):
    """POST only — approve an access request."""

    def post(self, request, pk: int):
        ar = get_object_or_404(AccessRequest, pk=pk, status=AccessRequestStatus.PENDING)
        ar.approve(request.user)
        return redirect("pending-requests")


class RejectRequestView(TeacherRequiredMixin, View):
    """POST only — reject an access request."""

    def post(self, request, pk: int):
        ar = get_object_or_404(AccessRequest, pk=pk, status=AccessRequestStatus.PENDING)
        ar.reject(request.user)
        return redirect("pending-requests")


# ---------------------------------------------------------------------------
# Anti-spam management (Phase 6)
# ---------------------------------------------------------------------------


class BlockedDevicesView(TeacherRequiredMixin, ListView):
    template_name = "devices/blocked_devices.html"
    context_object_name = "devices"

    def get_queryset(self):
        return Device.objects.filter(status=DeviceStatus.BLOCKED).prefetch_related(
            "blocks"
        )


class UnblockDeviceView(TeacherRequiredMixin, View):
    """POST only — lift a device's block. The device returns to PENDING and re-enrolls."""

    def post(self, request, pk: int):
        device = get_object_or_404(Device, pk=pk, status=DeviceStatus.BLOCKED)
        BlockRecord.lift_for(device, detail=f"by {request.user}")
        return redirect("blocked-devices")


class SecurityEventsView(TeacherRequiredMixin, ListView):
    template_name = "devices/security_events.html"
    context_object_name = "events"

    def get_queryset(self):
        return SecurityEvent.objects.select_related("device")[:200]
