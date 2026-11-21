# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Status values shared by Live Challenge and exam submissions."""

from django.db import models


class BrowserCheck(models.TextChoices):
    UNCHECKED = "unchecked", "Unchecked"
    PASSED = "passed", "All passed"
    FAILED = "failed", "Some failed"
    ERROR = "error", "Couldn’t run"
    NO_CASES = "no_cases", "No visible tests"


class Verdict(models.TextChoices):
    PENDING = "pending", "Pending review"
    CORRECT = "correct", "Correct"
    INCORRECT = "incorrect", "Incorrect"
