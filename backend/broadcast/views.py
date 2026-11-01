# SPDX-FileCopyrightText: 2026 DEV_Faizan <238895052+faizanfatmi@users.noreply.github.com>
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Teacher broadcast view redirecting to unified class detail."""

from django.shortcuts import get_object_or_404, redirect
from django.views.generic import View

from accounts.views import TeacherRequiredMixin
from classes.models import ClassStatus, LabClass


class TeacherBroadcastView(TeacherRequiredMixin, View):
    """Redirect to the unified class page."""

    def get(self, request, code):  # type: ignore[override]
        lab_class = get_object_or_404(
            LabClass,
            code=code,
            teacher=request.user,
            status=ClassStatus.ACTIVE,
        )
        return redirect("classes:detail", code=lab_class.code)
