# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""
CSV roster parsing.

Kept as a pure function over a byte stream so it can be unit-tested without a
request or a database, and so a bad upload never leaves a half-written roster
behind; callers decide what to do with the warnings.
"""

import csv
import io
from dataclasses import dataclass, field

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import validate_email

_HEADER_ROLLS = {"roll", "roll_number", "roll no", "roll no.", "rollno", "roll number"}
_HEADER_NAMES = {"name", "student name", "student_name", "full name"}


@dataclass
class RosterParseResult:
    rows: list[dict[str, str]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    error: str = ""

    @property
    def ok(self) -> bool:
        return not self.error


def _decode(raw: bytes) -> str:
    """Excel writes a UTF-8 BOM; older exports are often Windows-1252."""
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _is_header(cells: list[str]) -> bool:
    if len(cells) < 2:
        return False
    first, second = cells[0].strip().lower(), cells[1].strip().lower()
    return first in _HEADER_ROLLS and second in _HEADER_NAMES


def parse_roster(raw: bytes) -> RosterParseResult:
    """
    Parse a roster CSV with an optional email column.

    A header can add email as the third column. Blank lines and other columns are ignored.
    Rows missing either field are skipped and reported as warnings rather than
    failing the whole upload, so one typo does not cost the teacher the roster.
    Duplicate roll numbers keep the last occurrence.
    """
    result = RosterParseResult()

    if not raw:
        result.error = "The file is empty."
        return result
    if len(raw) > settings.ROSTER_MAX_BYTES:
        limit_mb = settings.ROSTER_MAX_BYTES // (1024 * 1024)
        result.error = f"The file is larger than {limit_mb} MB."
        return result

    text = _decode(raw)
    reader = csv.reader(io.StringIO(text))

    seen: dict[str, dict[str, str]] = {}
    has_email = False
    duplicates: set[str] = set()
    skipped = 0
    total = 0

    for line_no, cells in enumerate(reader, start=1):
        if not any(cell.strip() for cell in cells):
            continue
        if line_no == 1 and _is_header(cells):
            has_email = len(cells) > 2 and cells[2].strip().lower() == "email"
            continue

        total += 1
        if total > settings.ROSTER_MAX_ROWS:
            result.error = f"The file has more than {settings.ROSTER_MAX_ROWS} rows."
            return result

        if len(cells) < 2:
            skipped += 1
            continue

        roll = cells[0].strip()
        name = cells[1].strip()
        if not roll or not name:
            skipped += 1
            continue

        if len(roll) > 50 or len(name) > 200:
            result.error = f"Row {line_no} has a roll number or name that is too long."
            return result
        row = {"roll_number": roll, "name": name}
        if has_email and len(cells) > 2 and cells[2].strip():
            email = cells[2].strip().lower()
            try:
                if len(email) > 254:
                    raise ValidationError("Email address is too long.")
                validate_email(email)
            except ValidationError:
                result.error = f"Row {line_no} has an invalid email address."
                return result
            row["email"] = email
        if roll in seen:
            duplicates.add(roll)
        seen[roll] = row

    if skipped:
        result.warnings.append(f"{skipped} row(s) skipped: missing roll number or name.")
    if duplicates:
        sample = ", ".join(sorted(duplicates)[:5])
        more = "…" if len(duplicates) > 5 else ""
        result.warnings.append(f"Duplicate roll numbers kept the last entry: {sample}{more}")

    if not seen:
        result.error = "No usable rows found. Expected two columns: roll number, name."
        return result

    result.rows = [row for _, row in sorted(seen.items())]
    return result
