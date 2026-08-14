# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
from django.db import models


class Attendance(models.Model):
    """
    A device's presence in a class, captured from the per-join identity form (R6).

    `left_at IS NULL` means the device is currently in the class — the teacher's
    live roster is exactly this filter (§5). The identity tuple (name/roll/machine)
    is collected on every join and never prefilled; there is no persistent student↔
    device link (master_plan.md §8). Duration and leave events are Phase 9.
    """

    device = models.ForeignKey(
        "devices.Device",
        on_delete=models.CASCADE,
        related_name="attendance",
    )
    lab_class = models.ForeignKey(
        "classes.LabClass",
        on_delete=models.CASCADE,
        related_name="attendance",
    )
    name = models.CharField(max_length=200)
    roll_number = models.CharField(max_length=50)
    machine_number = models.CharField(max_length=50)
    joined_at = models.DateTimeField(auto_now_add=True)
    left_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["joined_at"]

    def __str__(self) -> str:
        return f"{self.name} in {self.lab_class.name}"

    @property
    def is_present(self) -> bool:
        return self.left_at is None
