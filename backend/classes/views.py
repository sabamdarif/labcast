# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
from typing import Any

from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.generic import CreateView, DetailView, ListView, View

from accounts.views import TeacherRequiredMixin
from attendance.models import Attendance
from broadcast.token import browser_livekit_url, student_token
from classes.forms import IdentityForm
from classes.models import ClassStatus, LabClass
from devices.models import DeviceStatus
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


class ClassCreateView(TeacherRequiredMixin, CreateView):
    model = LabClass
    fields = ["name"]
    template_name = "classes/form.html"

    def form_valid(self, form):
        form.instance.teacher = self.request.user  # type: ignore[attr-defined]
        return super().form_valid(form)

    def get_success_url(self) -> str:
        return reverse("classes:detail", kwargs={"room_id": self.object.room_id})  # type: ignore[union-attr]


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
        return redirect("classes:detail", room_id=room_id)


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
    # Block check before approval check — a blocked device is blocked, not "enroll"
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
        # Re-check conditions — the class may have ended or device may have been blocked
        # between the page render and the POST.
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
