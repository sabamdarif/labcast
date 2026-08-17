# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
from typing import Any

from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.generic import DetailView, ListView, View

from accounts.views import TeacherRequiredMixin
from attendance.models import Attendance
from broadcast.token import browser_livekit_url, student_token
from classes.forms import IdentityForm
from classes.models import ClassStatus, LabClass
from devices.models import AccessRequest, AccessRequestStatus, Device, DeviceStatus
from security.models import BlockRecord

# ---------------------------------------------------------------------------
# Teacher management
# ---------------------------------------------------------------------------


class ClassListView(TeacherRequiredMixin, ListView):
    model = LabClass
    template_name = "classes/list.html"
    context_object_name = "classes"

    def get_queryset(self):
        return LabClass.objects.filter(teacher=self.request.user)


class ClassCreateView(TeacherRequiredMixin, View):
    """POST only. Create a PENDING class with auto-generated name."""

    def post(self, request):
        now = timezone.now()
        label = now.strftime("%b %d, %H:%M")
        cls = LabClass.objects.create(teacher=request.user, name=label, status=ClassStatus.PENDING)
        join_url = request.build_absolute_uri(
            reverse("classes:join", kwargs={"room_id": cls.room_id})
        )
        return JsonResponse({
            "room_id": str(cls.room_id),
            "join_url": join_url,
            "name": label,
        })


class ClassDetailView(TeacherRequiredMixin, DetailView):
    model = LabClass
    template_name = "classes/detail.html"
    context_object_name = "lab_class"
    slug_field = "room_id"
    slug_url_kwarg = "room_id"

    def get_queryset(self):
        return LabClass.objects.filter(teacher=self.request.user)

    def get_context_data(self, **kwargs):  # type: ignore[override]
        ctx = super().get_context_data(**kwargs)
        roster = self.object.attendance.filter(left_at__isnull=True).select_related("device")
        ctx["roster"] = roster
        ctx["joined_count"] = roster.count()
        ctx["join_url"] = self.request.build_absolute_uri(
            reverse("classes:join", kwargs={"room_id": self.object.room_id})
        )
        return ctx


class ClassStartView(TeacherRequiredMixin, View):
    """POST only. Start a PENDING class and go straight to the broadcast page."""

    def post(self, request, room_id):  # type: ignore[override]
        cls = get_object_or_404(LabClass, room_id=room_id, teacher=request.user)
        cls.start()
        return redirect("broadcast:teach", room_id=room_id)


class ClassStopView(TeacherRequiredMixin, View):
    """POST only. Stop an ACTIVE class — marks all active attendances as left."""

    def post(self, request, room_id):  # type: ignore[override]
        cls = get_object_or_404(LabClass, room_id=room_id, teacher=request.user)
        cls.end()
        cls.attendance.filter(left_at__isnull=True).update(left_at=timezone.now())  # type: ignore[attr-defined]
        return redirect("classes:overview", room_id=room_id)


class ClassDeleteView(TeacherRequiredMixin, View):
    """POST only. Delete a class — refused while ACTIVE."""

    def post(self, request, room_id):  # type: ignore[override]
        cls = get_object_or_404(LabClass, room_id=room_id, teacher=request.user)
        if cls.status != ClassStatus.ACTIVE:
            cls.delete()
        return redirect("classes:list")


class KickStudentView(TeacherRequiredMixin, View):
    """POST only. End a student's attendance without blocking the device."""

    def post(self, request, room_id, attendance_id):  # type: ignore[override]
        cls = get_object_or_404(LabClass, room_id=room_id, teacher=request.user)
        attendance = get_object_or_404(cls.attendance, pk=attendance_id, left_at__isnull=True)  # type: ignore[attr-defined]
        attendance.leave()
        return redirect("classes:detail", room_id=room_id)


class BlockStudentView(TeacherRequiredMixin, View):
    """POST only. Block a device and end its active attendance."""

    def post(self, request, room_id, attendance_id):  # type: ignore[override]
        cls = get_object_or_404(LabClass, room_id=room_id, teacher=request.user)
        attendance = get_object_or_404(cls.attendance, pk=attendance_id, left_at__isnull=True)  # type: ignore[attr-defined]
        BlockRecord.block(
            attendance.device,
            attendance.device.last_seen_ip,
            f"blocked from '{cls.name}'",
            created_by=request.user,
            tiered=False,
        )
        attendance.leave()
        return redirect("classes:detail", room_id=room_id)


class ClassAttendanceView(TeacherRequiredMixin, ListView):
    """Teacher-facing attendance records for one class (master_plan.md §6)."""

    template_name = "classes/attendance.html"
    context_object_name = "records"

    def get_queryset(self):
        self.lab_class = get_object_or_404(
            LabClass, room_id=self.kwargs["room_id"], teacher=self.request.user
        )
        return self.lab_class.attendance.select_related("device")  # type: ignore[attr-defined]

    def get_context_data(self, **kwargs):  # type: ignore[override]
        ctx = super().get_context_data(**kwargs)
        ctx["lab_class"] = self.lab_class
        ctx["present_count"] = self.lab_class.attendance.filter(left_at__isnull=True).count()  # type: ignore[attr-defined]
        return ctx


# ---------------------------------------------------------------------------
# JSON API endpoints (polled by frontend)
# ---------------------------------------------------------------------------


class ClassStatusAPI(View):
    """GET — JSON class status for student polling."""

    def get(self, request, room_id):  # type: ignore[override]
        cls = get_object_or_404(LabClass, room_id=room_id)
        return JsonResponse({"status": cls.status, "name": cls.name})


class ClassRosterAPI(TeacherRequiredMixin, View):
    """GET — JSON roster of currently joined students."""

    def get(self, request, room_id):  # type: ignore[override]
        cls = get_object_or_404(LabClass, room_id=room_id, teacher=request.user)
        rows = cls.attendance.filter(left_at__isnull=True).select_related("device")
        return JsonResponse({
            "students": [
                {
                    "id": a.pk,
                    "name": a.name,
                    "roll_number": a.roll_number,
                    "machine_number": a.machine_number,
                    "os": a.os,
                    "ip": a.device.last_seen_ip,
                    "device_id": a.device.pk,
                    "joined_at": a.joined_at.isoformat(),
                }
                for a in rows
            ],
            "count": rows.count(),
        })


class ClassBlockedAPI(TeacherRequiredMixin, View):
    """GET — JSON blocked devices for this class."""

    def get(self, request, room_id):  # type: ignore[override]
        cls = get_object_or_404(LabClass, room_id=room_id, teacher=request.user)
        # Get attendance records for this class, find devices that are blocked
        blocked = Device.objects.filter(
            status=DeviceStatus.BLOCKED,
            attendance__lab_class=cls,
        ).distinct().prefetch_related("blocks")
        return JsonResponse({
            "devices": [
                {
                    "id": d.pk,
                    "ip": d.last_seen_ip,
                    "hostname": d.hostname,
                    "blocked_at": d.blocks.first().created_at.isoformat()
                    if d.blocks.first() else "",
                    "reason": d.blocks.first().reason if d.blocks.first() else "",
                }
                for d in blocked
            ],
            "count": blocked.count(),
        })


class BlockDeviceAPI(TeacherRequiredMixin, View):
    """POST — block a device from attendance id."""

    def post(self, request, room_id, device_id):  # type: ignore[override]
        cls = get_object_or_404(LabClass, room_id=room_id, teacher=request.user)
        device = get_object_or_404(Device, pk=device_id)
        # End any active attendance
        cls.attendance.filter(device=device, left_at__isnull=True).update(left_at=timezone.now())
        BlockRecord.block(
            device,
            device.last_seen_ip,
            f"blocked from '{cls.name}'",
            created_by=request.user,
            tiered=False,
        )
        return JsonResponse({"ok": True})


class UnblockDeviceAPI(TeacherRequiredMixin, View):
    """POST — unblock a device."""

    def post(self, request, room_id, device_id):  # type: ignore[override]
        cls = get_object_or_404(LabClass, room_id=room_id, teacher=request.user)  # noqa: F841
        device = get_object_or_404(Device, pk=device_id, status=DeviceStatus.BLOCKED)
        BlockRecord.lift_for(device, detail=f"unblocked by {request.user}")
        return JsonResponse({"ok": True})


class ApproveRequestAPI(TeacherRequiredMixin, View):
    """POST — approve an access request."""

    def post(self, request, room_id, request_id):  # type: ignore[override]
        cls = get_object_or_404(LabClass, room_id=room_id, teacher=request.user)  # noqa: F841
        ar = get_object_or_404(AccessRequest, pk=request_id, status=AccessRequestStatus.PENDING)
        ar.approve(request.user)
        return JsonResponse({"ok": True})


class RejectRequestAPI(TeacherRequiredMixin, View):
    """POST — reject an access request."""

    def post(self, request, room_id, request_id):  # type: ignore[override]
        cls = get_object_or_404(LabClass, room_id=room_id, teacher=request.user)  # noqa: F841
        ar = get_object_or_404(AccessRequest, pk=request_id, status=AccessRequestStatus.PENDING)
        ar.reject(request.user)
        return JsonResponse({"ok": True})


class PendingRequestsAPI(TeacherRequiredMixin, View):
    """GET — JSON list of pending access requests."""

    def get(self, request):  # type: ignore[override]
        requests_qs = AccessRequest.objects.filter(
            status=AccessRequestStatus.PENDING
        ).select_related("device")[:50]
        return JsonResponse({
            "requests": [
                {
                    "id": r.pk,
                    "ip": r.ip_address,
                    "device_id": r.device.pk,
                    "device_hostname": r.device.hostname,
                    "created_at": r.created_at.isoformat(),
                }
                for r in requests_qs
            ],
            "count": requests_qs.count(),
        })


# ---------------------------------------------------------------------------
# Class overview (post-class)
# ---------------------------------------------------------------------------


class ClassOverviewView(TeacherRequiredMixin, DetailView):
    """Post-class overview: stats + admin actions."""

    model = LabClass
    template_name = "classes/overview.html"
    context_object_name = "lab_class"
    slug_field = "room_id"
    slug_url_kwarg = "room_id"

    def get_queryset(self):
        return LabClass.objects.filter(teacher=self.request.user)

    def get_context_data(self, **kwargs):  # type: ignore[override]
        ctx = super().get_context_data(**kwargs)
        cls = self.object
        ctx["total_students"] = cls.attendance.count()
        ctx["blocked_count"] = Device.objects.filter(
            status=DeviceStatus.BLOCKED, attendance__lab_class=cls
        ).distinct().count()
        ctx["pending_request_count"] = AccessRequest.objects.filter(
            status=AccessRequestStatus.PENDING
        ).count()
        ctx["present_count"] = cls.attendance.filter(left_at__isnull=True).count()
        return ctx


# ---------------------------------------------------------------------------
# Student join
# ---------------------------------------------------------------------------


def _join_state(cls, device):
    """Determine the join-page state for a device attempting to join a class."""
    if cls.status == ClassStatus.PENDING:
        return "pending", None
    if cls.status == ClassStatus.ENDED:
        return "ended", None
    # ACTIVE from here
    if device is None:
        return "enroll", None
    block = BlockRecord.active_for(device)
    if block is not None or device.status == DeviceStatus.BLOCKED:
        return "blocked", block
    if device.status != DeviceStatus.APPROVED:
        return "enroll", None
    if cls.attendance.filter(device=device, left_at__isnull=True).exists():
        return "joined", None
    return "form", None


class ClassJoinView(View):
    """
    Student-facing class join page.

    GET  — show the appropriate state (pending/ended/enroll/blocked/joined/form).
    POST — validate the identity form, create Attendance, redirect to GET.
    """

    template = "classes/join.html"

    def _class(self):
        return get_object_or_404(LabClass, room_id=self.kwargs["room_id"])

    def get(self, request, room_id):  # type: ignore[override]
        cls = self._class()
        state, extra = _join_state(cls, request.device)
        context: dict[str, Any] = {"lab_class": cls, "state": state}
        if state == "form":
            context["form"] = IdentityForm()
        if state == "blocked" and extra is not None:
            context["block"] = extra
        if state == "joined":
            attendance = cls.attendance.filter(  # type: ignore[attr-defined]
                device=request.device, left_at__isnull=True
            ).first()
            display_name = attendance.name if attendance else "Student"
            context["livekit_token"] = student_token(
                str(cls.room_id),
                f"device-{request.device.pk}",  # type: ignore[union-attr]
                display_name,
            )
            context["livekit_url"] = browser_livekit_url(request)
        return render(request, self.template, context)

    def post(self, request, room_id):  # type: ignore[override]
        cls = self._class()
        state, _ = _join_state(cls, request.device)
        if state != "form":
            return redirect("classes:join", room_id=room_id)
        form = IdentityForm(request.POST)
        if not form.is_valid():
            return render(
                request,
                self.template,
                {"lab_class": cls, "state": "form", "form": form},
            )
        Attendance.objects.create(
            device=request.device,
            lab_class=cls,
            name=form.cleaned_data["name"],
            roll_number=form.cleaned_data["roll_number"],
            machine_number=form.cleaned_data["machine_number"],
            os=form.cleaned_data.get("os", ""),
        )
        return redirect("classes:join", room_id=room_id)


class ClassLeaveView(View):
    """POST only. A student marks their own active attendance as left."""

    def post(self, request, room_id):  # type: ignore[override]
        cls = get_object_or_404(LabClass, room_id=room_id)
        if request.device is not None:
            attendance = cls.attendance.filter(  # type: ignore[attr-defined]
                device=request.device, left_at__isnull=True
            ).first()
            if attendance is not None:
                attendance.leave()
        return redirect("classes:join", room_id=room_id)
