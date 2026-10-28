# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
# SPDX-FileCopyrightText: 2026 DEV_Faizan <238895052+faizanfatmi@users.noreply.github.com>
from datetime import timedelta
from typing import Any

from django.conf import settings
from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.generic import DetailView, View

from accounts.views import TeacherRequiredMixin
from attendance.models import Attendance
from broadcast.token import browser_livekit_url, remote_participant, student_token
from broadcast.turn import get_cloudflare_turn_credentials
from classes.forms import IdentityForm
from classes.models import ClassStatus, LabClass
from devices.models import (
    AccessRequest,
    AccessRequestStatus,
    Device,
    DeviceRole,
    DeviceStatus,
    DeviceToken,
)
from devices.pat import set_pat_cookie
from security.models import BlockRecord

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _teacher_class(request, code: str) -> LabClass:
    return get_object_or_404(LabClass, code=code, teacher=request.user)


def _device_name_roll(attendance: Attendance) -> dict[str, Any]:
    return {
        "id": attendance.pk,
        "name": attendance.name,
        "roll_number": attendance.roll_number,
        "machine_number": attendance.machine_number,
        "os": attendance.os,
        "ip": attendance.device.last_seen_ip if attendance.device else "",
        "device_id": attendance.device_id,
        "joined_at": attendance.joined_at.isoformat(),
    }


def _join_state(cls: LabClass, device: "Device | None") -> tuple[str, Any]:
    """
    Determine the join-page state for a device attempting to join `cls`.

    States: pending (not started), ended, blocked, ask (not approved -> Ask To
    Join form), waiting (request pending), form (approved -> identity form),
    joined (already in class). An approved device with an APPROVED request for
    this class auto-enters using its stored identity.
    """
    if cls.status == ClassStatus.PENDING:
        return "pending", None
    if cls.status == ClassStatus.ENDED:
        return "ended", None
    # ACTIVE from here.
    if device is None:
        return "ask", None
    block = BlockRecord.active_for(device)
    if block is not None or device.status == DeviceStatus.BLOCKED:
        return "blocked", block
    if device.status != DeviceStatus.APPROVED:
        if cls.access_requests.filter(
            device=device, status=AccessRequestStatus.PENDING
        ).exists():
            return "waiting", None
        return "ask", None
    if cls.attendance.filter(device=device, left_at__isnull=True).exists():
        return "joined", None
    if cls.access_requests.filter(device=device, status=AccessRequestStatus.APPROVED).exists():
        return "auto-enter", None
    return "form", None


def _make_identity_form(device: "Device | None" = None) -> IdentityForm:
    """Identity form, pre-filled from the device's last-known identity."""
    initial = {}
    if device is not None:
        initial = {
            "name": device.name,
            "roll_number": device.roll_number,
            "machine_number": device.machine_number,
            "os": device.os,
        }
    return IdentityForm(initial=initial)


class ClassCreateView(TeacherRequiredMixin, View):
    """POST — create a PENDING class with auto-generated name; returns the code + link."""

    def post(self, request):  # type: ignore[override]
        now = timezone.now()
        label = now.strftime("%b %d, %H:%M")
        cls = LabClass.objects.create(teacher=request.user, name=label, status=ClassStatus.PENDING)
        join_url = request.build_absolute_uri(
            reverse("classes:join", kwargs={"code": cls.code})
        )
        return JsonResponse({"code": cls.code, "join_url": join_url, "name": label})


# ---------------------------------------------------------------------------
# Public: join by code
# ---------------------------------------------------------------------------


class JoinByCodeView(View):
    """
    Student access point from the unified landing page.
    Validates class code, captures identity, issues PAT, and enters or requests access.
    """

    template = "classes/join_by_code.html"

    def get(self, request):  # type: ignore[override]
        code = request.GET.get("code", "").strip()
        url = reverse("accounts:login") + "?role=student"
        if code:
            url += f"&code={code}"
        return redirect(url)

    def post(self, request):  # type: ignore[override]
        code = request.POST.get("code", "").strip()
        if not code:
            messages.error(request, "Please enter a 6-character class code.")
            return redirect(reverse("accounts:login") + "?role=student")

        cls = LabClass.objects.filter(code=code).first()
        if cls is None:
            msg = f"Class code '{code}' not found. Please verify with your instructor."
            messages.error(request, msg)
            return redirect(reverse("accounts:login") + f"?role=student&code={code}")

        if cls.status == ClassStatus.ENDED:
            messages.error(request, f"Class '{cls.name}' has already ended.")
            return redirect(reverse("accounts:login") + "?role=student")

        name = request.POST.get("name", "").strip()
        roll = request.POST.get("roll_number", "").strip()
        machine = request.POST.get("machine_number", "").strip()
        os_value = request.POST.get("os", "").strip()

        ip = getattr(request, "client_ip", "") or ""
        device = getattr(request, "device", None)
        if device is None:
            device = Device.objects.create(
                last_seen_ip=ip,
                role=DeviceRole.STUDENT,
                status=DeviceStatus.PENDING,
            )

        if name or roll or machine or os_value:
            device.cache_identity(name, roll, machine, os_value)

        # Blocked check
        block = BlockRecord.active_for(device)
        if block is not None or device.status == DeviceStatus.BLOCKED:
            raw = DeviceToken.issue(device, ip)
            response = redirect("classes:join", code=cls.code)
            set_pat_cookie(response, raw)
            return response

        # If authorized/approved lab device and class is ACTIVE, join immediately!
        if device.status == DeviceStatus.APPROVED and cls.status == ClassStatus.ACTIVE:
            if not cls.attendance.filter(device=device, left_at__isnull=True).exists():
                Attendance.objects.create(
                    device=device,
                    lab_class=cls,
                    name=name or device.name or "Student",
                    roll_number=roll or device.roll_number or "-",
                    machine_number=machine or device.machine_number or "-",
                    os=os_value or device.os or "",
                )
            raw = DeviceToken.issue(device, ip)
            response = redirect("classes:join", code=cls.code)
            set_pat_cookie(response, raw)
            return response

        # If device is not approved yet, perform rate limiting & raise AccessRequest
        if device.status != DeviceStatus.APPROVED and cls.status == ClassStatus.ACTIVE:
            window_start = timezone.now() - timedelta(
                minutes=settings.ENROLL_RATE_WINDOW_MINUTES
            )
            recent = AccessRequest.objects.filter(
                device=device, created_at__gte=window_start
            ).count()
            if recent >= settings.ENROLL_RATE_LIMIT:
                BlockRecord.block(
                    device,
                    ip,
                    f"{recent} requests within {settings.ENROLL_RATE_WINDOW_MINUTES}m",
                    tiered=True,
                )
                raw = DeviceToken.issue(device, ip)
                response = redirect("classes:join", code=cls.code)
                set_pat_cookie(response, raw)
                return response

            if not cls.access_requests.filter(
                device=device, status=AccessRequestStatus.PENDING
            ).exists():
                AccessRequest.objects.create(device=device, lab_class=cls, ip_address=ip)

        raw = DeviceToken.issue(device, ip)
        response = redirect("classes:join", code=cls.code)
        set_pat_cookie(response, raw)
        return response


# ---------------------------------------------------------------------------
# Teacher control surface
# ---------------------------------------------------------------------------


class ClassDetailView(TeacherRequiredMixin, DetailView):
    """Single control surface for a class: roster, requests, blocked, actions."""

    template_name = "classes/detail.html"
    context_object_name = "lab_class"

    def get_object(self, queryset=None):  # type: ignore[override]
        return _teacher_class(self.request, self.kwargs["code"])

    def get_context_data(self, **kwargs):  # type: ignore[override]
        ctx = super().get_context_data(**kwargs)
        cls = self.object
        ctx["roster"] = cls.attendance.filter(left_at__isnull=True).select_related("device")
        ctx["joined_count"] = cls.attendance.filter(left_at__isnull=True).count()
        ctx["total_students"] = cls.attendance.count()
        ctx["requests"] = cls.access_requests.filter(
            status=AccessRequestStatus.PENDING
        ).select_related("device")
        blocked = (
            Device.objects.filter(
                status=DeviceStatus.BLOCKED,
                attendance__lab_class=cls,
            )
            .distinct()
            .prefetch_related("blocks")
        )
        ctx["blocked_devices"] = blocked
        ctx["join_url"] = self.request.build_absolute_uri(
            reverse("classes:join", kwargs={"code": cls.code})
        )
        return ctx


class ClassStartView(TeacherRequiredMixin, View):
    """POST — start a PENDING class. Only one ACTIVE class per teacher at a time."""

    def post(self, request, code):  # type: ignore[override]
        cls = _teacher_class(request, code)
        if cls.status == ClassStatus.ACTIVE:
            return redirect("classes:detail", code=code)
        active = LabClass.objects.filter(
            teacher=request.user, status=ClassStatus.ACTIVE
        ).exclude(pk=cls.pk).first()
        if active is not None:
            return redirect("classes:detail", code=code)
        cls.start()
        return redirect("broadcast:teach", code=code)


class ClassStopView(TeacherRequiredMixin, View):
    """POST — end an ACTIVE class; disconnect all students and mark them left."""

    def post(self, request, code):  # type: ignore[override]
        cls = _teacher_class(request, code)
        if cls.status != ClassStatus.ACTIVE:
            return redirect("classes:detail", code=code)
        room = str(cls.room_id)
        active = cls.attendance.filter(left_at__isnull=True).select_related("device")
        for a in active:
            if a.device_id:
                remote_participant(room, f"device-{a.device_id}")
            a.leave()
        cls.end()
        return redirect("classes:detail", code=code)


class ClassDeleteView(TeacherRequiredMixin, View):
    """POST — delete a PENDING or ENDED class (never an ACTIVE one)."""

    def post(self, request, code):  # type: ignore[override]
        cls = _teacher_class(request, code)
        if cls.status != ClassStatus.ACTIVE:
            cls.delete()
        return redirect("dashboard")


class KickStudentView(TeacherRequiredMixin, View):
    """POST — end a student's attendance without blocking the device."""

    def post(self, request, code, attendance_id):  # type: ignore[override]
        cls = _teacher_class(request, code)
        a = get_object_or_404(cls.attendance, pk=attendance_id, left_at__isnull=True)
        a.leave()
        return redirect("classes:detail", code=code)


class BlockStudentView(TeacherRequiredMixin, View):
    """POST — block a device, kick it immediately, and end its attendance."""

    def post(self, request, code, attendance_id):  # type: ignore[override]
        cls = _teacher_class(request, code)
        a = get_object_or_404(cls.attendance, pk=attendance_id, left_at__isnull=True)
        _block_device(request, cls, a.device, a.device.last_seen_ip)
        a.leave()
        return redirect("classes:detail", code=code)


def _block_device(request, cls, device, ip):
    remote_participant(str(cls.room_id), f"device-{device.pk}")
    BlockRecord.block(
        device,
        ip,
        f"blocked from '{cls.name}'",
        created_by=request.user,
        tiered=False,
    )
    cls.attendance.filter(device=device, left_at__isnull=True).update(left_at=timezone.now())


# ---------------------------------------------------------------------------
# JSON API endpoints (polled by frontend)
# ---------------------------------------------------------------------------


class ClassStatusAPI(View):
    """GET — JSON class status for student polling."""

    def get(self, request, code):  # type: ignore[override]
        cls = get_object_or_404(LabClass, code=code)
        return JsonResponse({"status": cls.status, "name": cls.name})


class ClassRosterAPI(TeacherRequiredMixin, View):
    """GET — JSON roster of currently joined students."""

    def get(self, request, code):  # type: ignore[override]
        cls = _teacher_class(request, code)
        rows = cls.attendance.filter(left_at__isnull=True).select_related("device")
        return JsonResponse(
            {"students": [_device_name_roll(a) for a in rows], "count": rows.count()}
        )


class ClassRequestsAPI(TeacherRequiredMixin, View):
    """GET — JSON pending access requests for this class."""

    def get(self, request, code):  # type: ignore[override]
        cls = _teacher_class(request, code)
        qs = cls.access_requests.filter(status=AccessRequestStatus.PENDING).select_related(
            "device"
        )
        return JsonResponse(
            {
                "requests": [
                    {
                        "id": r.pk,
                        "ip": r.ip_address,
                        "device_id": r.device.pk,
                        "device_hostname": r.device.hostname,
                        "name": r.device.name,
                        "roll_number": r.device.roll_number,
                        "machine_number": r.device.machine_number,
                        "created_at": r.created_at.isoformat(),
                    }
                    for r in qs
                ],
                "count": qs.count(),
            }
        )


class ClassBlockedAPI(TeacherRequiredMixin, View):
    """GET — JSON blocked devices for this class."""

    def get(self, request, code):  # type: ignore[override]
        cls = _teacher_class(request, code)
        blocked = (
            Device.objects.filter(status=DeviceStatus.BLOCKED, attendance__lab_class=cls)
            .distinct()
            .prefetch_related("blocks")
        )
        return JsonResponse(
            {
                "devices": [
                    {
                        "id": d.pk,
                        "ip": d.last_seen_ip,
                        "hostname": d.hostname,
                        "blocked_at": (
                            d.blocks.first().created_at.isoformat() if d.blocks.first() else ""
                        ),
                        "reason": d.blocks.first().reason if d.blocks.first() else "",
                    }
                    for d in blocked
                ],
                "count": blocked.count(),
            }
        )


class BlockDeviceAPI(TeacherRequiredMixin, View):
    """POST — block a device from this class."""

    def post(self, request, code, device_id):  # type: ignore[override]
        cls = _teacher_class(request, code)
        device = get_object_or_404(Device, pk=device_id)
        _block_device(request, cls, device, device.last_seen_ip)
        return JsonResponse({"ok": True})


class UnblockDeviceAPI(TeacherRequiredMixin, View):
    """POST — unblock a device. Returns it to PENDING (must ask again)."""

    def post(self, request, code, device_id):  # type: ignore[override]
        cls = _teacher_class(request, code)  # noqa: F841
        device = get_object_or_404(Device, pk=device_id, status=DeviceStatus.BLOCKED)
        BlockRecord.lift_for(device, detail=f"unblocked by {request.user}")
        return JsonResponse({"ok": True})


class ApproveRequestAPI(TeacherRequiredMixin, View):
    """POST — approve an access request (global approval)."""

    def post(self, request, code, request_id):  # type: ignore[override]
        cls = _teacher_class(request, code)  # noqa: F841
        ar = get_object_or_404(AccessRequest, pk=request_id, status=AccessRequestStatus.PENDING)
        if ar.lab_class_id != cls.pk:
            return JsonResponse({"ok": False}, status=400)
        ar.approve(request.user)
        # The student may be watching this class's identity form; kick them into
        # the class by re-issuing a PAT? No — the join page polls and auto-enters.
        return JsonResponse({"ok": True})


class RejectRequestAPI(TeacherRequiredMixin, View):
    """POST — reject an access request (device may ask again)."""

    def post(self, request, code, request_id):  # type: ignore[override]
        cls = _teacher_class(request, code)  # noqa: F841
        ar = get_object_or_404(AccessRequest, pk=request_id, status=AccessRequestStatus.PENDING)
        if ar.lab_class_id != cls.pk:
            return JsonResponse({"ok": False}, status=400)
        ar.reject(request.user)
        return JsonResponse({"ok": True})


# ---------------------------------------------------------------------------
# Student join + Ask To Join
# ---------------------------------------------------------------------------


class ClassJoinView(View):
    """
    Student-facing class join page.

    GET  — show the appropriate state (pending/ended/blocked/ask/waiting/form/joined).
    POST — validate the identity form, create/update Attendance, redirect to GET.
    """

    template = "classes/join.html"

    def _class(self):
        return get_object_or_404(LabClass, code=self.kwargs["code"])

    def get(self, request, code):  # type: ignore[override]
        cls = self._class()
        state, extra = _join_state(cls, request.device)
        context: dict[str, Any] = {"lab_class": cls, "state": state}
        if state == "form":
            context["form"] = _make_identity_form(request.device)
        elif state == "blocked" and extra is not None:
            context["block"] = extra
        elif state in ("joined", "auto-enter"):
            attendance = cls.attendance.filter(  # type: ignore[attr-defined]
                device=request.device, left_at__isnull=True
            ).first()
            if state == "auto-enter" and attendance is None and request.device is not None:
                # Identity was already captured at ask time — reuse it.
                d = request.device
                attendance = Attendance.objects.create(
                    device=d,
                    lab_class=cls,
                    name=d.name or "Student",
                    roll_number=d.roll_number or "-",
                    machine_number=d.machine_number or "-",
                    os=d.os or "",
                )
            display_name = attendance.name if attendance else "Student"
            context["livekit_token"] = student_token(
                str(cls.room_id),
                f"device-{request.device.pk}",  # type: ignore[union-attr]
                display_name,
            )
            context["livekit_url"] = browser_livekit_url(request)
            context["turn_ice_servers"] = get_cloudflare_turn_credentials()
        return render(request, self.template, context)

    def post(self, request, code):  # type: ignore[override]
        cls = self._class()
        state, _ = _join_state(cls, request.device)
        if state != "form" or request.device is None:
            return redirect("classes:join", code=code)
        form = IdentityForm(request.POST)
        if not form.is_valid():
            return render(
                request,
                self.template,
                {"lab_class": cls, "state": "form", "form": form},
            )
        device = request.device
        Attendance.objects.create(
            device=device,
            lab_class=cls,
            name=form.cleaned_data["name"],
            roll_number=form.cleaned_data["roll_number"],
            machine_number=form.cleaned_data["machine_number"],
            os=form.cleaned_data.get("os", ""),
        )
        device.cache_identity(
            form.cleaned_data["name"],
            form.cleaned_data["roll_number"],
            form.cleaned_data["machine_number"],
            form.cleaned_data.get("os", ""),
        )
        return redirect("classes:join", code=code)


class AskToJoinView(View):
    """
    POST — a non-approved device asks to join a class. Auto-creates the Device
    (if new) + a PAT cookie, stores identity on the Device, and raises an
    AccessRequest for this class. Only meaningful while the class is ACTIVE.
    """

    def post(self, request, code):  # type: ignore[override]
        cls = get_object_or_404(LabClass, code=code)
        if cls.status != ClassStatus.ACTIVE:
            return redirect("classes:join", code=code)

        ip = getattr(request, "client_ip", "") or ""
        device = request.device
        if device is None:
            device = Device.objects.create(
                last_seen_ip=ip,
                role=DeviceRole.STUDENT,
                status=DeviceStatus.PENDING,
            )

        form = IdentityForm(request.POST)
        name = roll = machine = os_value = ""
        if form.is_valid():
            name = form.cleaned_data["name"]
            roll = form.cleaned_data["roll_number"]
            machine = form.cleaned_data["machine_number"]
            os_value = form.cleaned_data.get("os", "")
        device.cache_identity(name, roll, machine, os_value)

        # Anti-spam: too many requests inside the window -> auto-block. The
        # device + identity persist so the teacher can find and unblock it later.
        window_start = timezone.now() - timedelta(minutes=settings.ENROLL_RATE_WINDOW_MINUTES)
        recent = AccessRequest.objects.filter(device=device, created_at__gte=window_start).count()
        if recent >= settings.ENROLL_RATE_LIMIT:
            BlockRecord.block(
                device,
                ip,
                f"{recent} requests within {settings.ENROLL_RATE_WINDOW_MINUTES}m",
                tiered=True,
            )
            response = redirect("classes:join", code=code)
            set_pat_cookie(response, DeviceToken.issue(device, ip))
            return response

        if not cls.access_requests.filter(
            device=device, status=AccessRequestStatus.PENDING
        ).exists():
            AccessRequest.objects.create(device=device, lab_class=cls, ip_address=ip)

        # Issue/refresh a PAT so this device is identified from now on, even as
        # its IP changes. The middleware won't mint one for a non-approved device,
        # so we set the cookie here directly.
        raw = DeviceToken.issue(device, ip)
        response = redirect("classes:join", code=code)
        set_pat_cookie(response, raw)
        return response


class ClassLeaveView(View):
    """POST only. A student marks their own active attendance as left."""

    def post(self, request, code):  # type: ignore[override]
        cls = get_object_or_404(LabClass, code=code)
        if request.device is not None:
            attendance = cls.attendance.filter(  # type: ignore[attr-defined]
                device=request.device, left_at__isnull=True
            ).first()
            if attendance is not None:
                attendance.leave()
        return redirect("classes:join", code=code)
