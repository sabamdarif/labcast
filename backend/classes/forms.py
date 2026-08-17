# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
from django import forms


class IdentityForm(forms.Form):
    """Per-join identity, collected on every join and never prefilled (R6).

    `os` is auto-detected by JS and sent as a hidden field.
    """

    name = forms.CharField(max_length=200, label="Name")
    roll_number = forms.CharField(max_length=50, label="Roll number")
    machine_number = forms.CharField(max_length=50, label="Machine number")
    os = forms.CharField(max_length=32, required=False, widget=forms.HiddenInput())
