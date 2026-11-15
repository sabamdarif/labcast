# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
from django import forms
from django.utils import timezone


class JoinForm(forms.Form):
    """
    Student entry: the class code plus their roll number.

    The name is never asked for: it is read from the batch roster, so a student
    cannot invent an identity and only the teacher's own list admits anyone.
    """

    code = forms.CharField(max_length=6, label="Class code")
    passcode = forms.CharField(max_length=16, label="Private passcode")
    roll_number = forms.CharField(max_length=50, label="Roll number")


def get_start_year_choices() -> list[tuple[str, str]]:
    """Return start year choices from current year down to past 5 years."""
    current_year = timezone.now().year
    years = [str(y) for y in range(current_year, current_year - 6, -1)]
    return [("", "Start year...")] + [(y, y) for y in years]


def get_end_year_choices() -> list[tuple[str, str]]:
    """Return end year choices from current year + 1 to next 5 years."""
    current_year = timezone.now().year
    years = [str(y) for y in range(current_year + 1, current_year + 6)]
    return [("", "End year...")] + [(y, y) for y in years]


class BatchForm(forms.Form):
    """Create a batch, optionally with its roster in the same step."""

    start_year = forms.ChoiceField(
        label="Start year",
        choices=get_start_year_choices,
        required=False,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    end_year = forms.ChoiceField(
        label="End year",
        choices=get_end_year_choices,
        required=False,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    name = forms.CharField(
        required=False,
        widget=forms.HiddenInput(),
    )
    roster = forms.FileField(
        required=False,
        label="Upload student list CSV (roll, name)",
    )

    def __init__(self, *args, teacher=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.teacher = teacher

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data is None:
            cleaned_data = {}
        start = cleaned_data.get("start_year")
        end = cleaned_data.get("end_year")
        name = (cleaned_data.get("name") or "").strip()

        if start and end:
            try:
                if int(end) <= int(start):
                    self.add_error("end_year", "End year must be after start year.")
            except ValueError:
                pass
            name = f"{start}-{str(end)[-2:]}"
        elif not name:
            if not start:
                self.add_error("start_year", "Select a starting year.")
            if not end:
                self.add_error("end_year", "Select an ending year.")
            return cleaned_data

        cleaned_data["name"] = name

        if self.teacher and self.teacher.batches.filter(name=name).exists():
            self.add_error("name", "You already have a batch with that name.")

        return cleaned_data


class RosterUploadForm(forms.Form):
    """Replace or add to a batch's roster."""

    roster = forms.FileField(label="Upload student list CSV (roll, name)")
