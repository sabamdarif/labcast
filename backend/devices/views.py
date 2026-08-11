# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
from django.shortcuts import get_object_or_404, redirect
from django.views.generic import ListView, TemplateView, View

from accounts.views import TeacherRequiredMixin
from devices.models import AccessRequest, AccessRequestStatus, Device, DeviceStatus

# ---------------------------------------------------------------------------
# Student-facing enrollment views (no login required)
# ---------------------------------------------------------------------------


class EnrollView(View):
    """
    GET  — show the enrollment landing page.
    POST — create a Device (if new) and an AccessRequest (if none active), then
           redirect to the status page.
    """

    def get(self, request):
        return TemplateView.as_view(template_name="devices/enroll.html")(request)

    def post(self, request):
        ip = request.client_ip
        device, _ = Device.objects.get_or_create(
            last_seen_ip=ip,
            defaults={"status": DeviceStatus.PENDING},
        )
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
        ctx["access_request"] = (
            AccessRequest.objects.filter(device=device).first() if device else None
        )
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
