# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
# SPDX-FileCopyrightText: 2026 DEV_Faizan <238895052+faizanfatmi@users.noreply.github.com>
from django.shortcuts import get_object_or_404, redirect
from django.views.generic import ListView, View

from accounts.views import TeacherRequiredMixin
from devices.models import (
    AccessRequest,
    AccessRequestStatus,
    Device,
    DeviceRole,
    DeviceStatus,
    DeviceToken,
)
from security.models import BlockRecord

# ---------------------------------------------------------------------------
# Teacher-facing enrollment management (dashboard sub-pages)
# ---------------------------------------------------------------------------


class EnrollDevicesView(TeacherRequiredMixin, ListView):
    """
    Teacher adds a lab device IP -> Device becomes APPROVED (`is_known_lab`).
    Re-adding a known/blocked IP clears its block and re-approves it.
    """

    template_name = "devices/enroll.html"
    context_object_name = "devices"

    def get_queryset(self):
        return Device.objects.filter(
            role=DeviceRole.STUDENT, is_known_lab=True
        ).order_by("last_seen_ip")

    def post(self, request):  # type: ignore[override]
        ip = request.POST.get("ip_address", "").strip()
        if ip:
            device, _ = Device.objects.get_or_create(
                last_seen_ip=ip,
                defaults={
                    "role": DeviceRole.STUDENT,
                    "status": DeviceStatus.APPROVED,
                    "is_known_lab": True,
                },
            )
            device.role = DeviceRole.STUDENT
            device.is_known_lab = True
            # Re-adding a blocked/known device clears its block and re-approves.
            if BlockRecord.active_for(device) is not None or device.status == DeviceStatus.BLOCKED:
                BlockRecord.lift_for(device, detail="re-enrolled as known lab device")
            device.status = DeviceStatus.APPROVED
            device.save(update_fields=["role", "is_known_lab", "status"])
        return redirect("enroll-devices")


class RemoveEnrolledDeviceView(TeacherRequiredMixin, View):
    """POST — remove a lab device from the enrolled list: revoke PAT + delete the Device."""

    def post(self, request, pk: int):  # type: ignore[override]
        device = get_object_or_404(
            Device, pk=pk, role=DeviceRole.STUDENT, is_known_lab=True
        )
        DeviceToken.revoke_for(device)
        device.delete()
        return redirect("enroll-devices")


# ---------------------------------------------------------------------------
# Teacher-facing request management
# ---------------------------------------------------------------------------


class PendingRequestsView(TeacherRequiredMixin, ListView):
    template_name = "devices/pending_requests.html"
    context_object_name = "requests"

    def get_queryset(self):
        return AccessRequest.objects.filter(
            status=AccessRequestStatus.PENDING
        ).select_related("device", "lab_class")


class ApproveRequestView(TeacherRequiredMixin, View):
    """POST only — approve an access request (global approval)."""

    def post(self, request, pk: int):  # type: ignore[override]
        ar = get_object_or_404(AccessRequest, pk=pk, status=AccessRequestStatus.PENDING)
        ar.approve(request.user)
        return redirect("pending-requests")


class RejectRequestView(TeacherRequiredMixin, View):
    """POST only — reject an access request (device may ask again)."""

    def post(self, request, pk: int):  # type: ignore[override]
        ar = get_object_or_404(AccessRequest, pk=pk, status=AccessRequestStatus.PENDING)
        ar.reject(request.user)
        return redirect("pending-requests")


# ---------------------------------------------------------------------------
# Blocked-device management
# ---------------------------------------------------------------------------


class BlockedDevicesView(TeacherRequiredMixin, ListView):
    template_name = "devices/blocked_devices.html"
    context_object_name = "devices"

    def get_queryset(self):
        return Device.objects.filter(status=DeviceStatus.BLOCKED).prefetch_related("blocks")


class UnblockDeviceView(TeacherRequiredMixin, View):
    """POST only — lift a device's block. The device returns to PENDING (must ask again)."""

    def post(self, request, pk: int):  # type: ignore[override]
        device = get_object_or_404(Device, pk=pk, status=DeviceStatus.BLOCKED)
        BlockRecord.lift_for(device, detail=f"by {request.user}")
        return redirect("blocked-devices")


# ---------------------------------------------------------------------------
# JSON API (dashboard notification bell removed, but kept for polling)
# ---------------------------------------------------------------------------


class PendingRequestsAPI(TeacherRequiredMixin, View):
    """GET — JSON list of pending access requests."""

    def get(self, request):  # type: ignore[override]
        qs = AccessRequest.objects.filter(status=AccessRequestStatus.PENDING).select_related(
            "device", "lab_class"
        )[:50]
        return JsonResponseSafe(
            {
                "requests": [
                    {
                        "id": r.pk,
                        "ip": r.ip_address,
                        "device_id": r.device.pk,
                        "device_hostname": r.device.hostname,
                        "class": r.lab_class.name,
                        "class_code": r.lab_class.code,
                        "created_at": r.created_at.isoformat(),
                    }
                    for r in qs
                ],
                "count": qs.count(),
            }
        )


def JsonResponseSafe(data):
    from django.http import JsonResponse

    return JsonResponse(data)
