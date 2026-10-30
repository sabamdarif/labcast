# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
from django import forms


class JoinForm(forms.Form):
    """
    Student entry: the class code plus their roll number.

    The name is never asked for — it is read from the batch roster, so a student
    cannot invent an identity and only the teacher's own list admits anyone.
    """

    code = forms.CharField(max_length=6, label="Class code")
    roll_number = forms.CharField(max_length=50, label="Roll number")


class BatchForm(forms.Form):
    """Create a batch, optionally with its roster in the same step."""

    name = forms.CharField(
        max_length=100,
        label="Batch name",
        widget=forms.TextInput(attrs={"placeholder": "e.g. 2025-29"}),
    )
    roster = forms.FileField(
        required=False,
        label="Student list (CSV)",
        help_text="Two columns: roll number, name. A header row is optional.",
    )


class RosterUploadForm(forms.Form):
    """Replace or add to a batch's roster."""

    roster = forms.FileField(label="Student list (CSV)")
