# Phase 9 — Attendance (implementation plan)

Gap analysis against master_tasks.md Phase 9:

| Task | Status | Work needed |
|------|--------|-------------|
| Join event capture (name/roll/machine) | Done (Phase 7, `ClassJoinView.post`) | none |
| Leave event capture | Partial — teacher stop/kick/block close sessions; student has no way to leave | `Attendance.leave()` + student `ClassLeaveView` |
| Session duration calculation | Missing | `Attendance.duration` property |
| Attendance records | Model exists | none |
| Teacher attendance view | Missing | `ClassAttendanceView` + template |

## Changes

1. **`attendance/models.py`** — `leave()` (idempotent; keeps first `left_at`) and
   `duration` property (`timedelta` or `None` while present).
2. **`classes/views.py`**
   - `ClassLeaveView` — student POST, marks only the device's own active
     attendance, redirects to join page. Harmless no-op when not joined.
   - `ClassAttendanceView(TeacherRequiredMixin, ListView)` — per-class records
     with duration, present count. 404 for another teacher's class.
   - `KickStudentView` / `BlockStudentView` — reuse `attendance.leave()`.
3. **`classes/urls.py`** — `classes/<room_id>/attendance/` (teacher),
   `class/<room_id>/leave/` (student).
4. **Templates** — leave button in `join.html` joined state; attendance link in
   `detail.html`; new `attendance.html`.
5. **`tests/test_phase9.py`** — duration, idempotency, student leave, teacher view.

## Deliberate skips (ponytail)

- **No tab-close detection.** A `pagehide` beacon would need CSRF workaround
  (cookie is HttpOnly) and would wrongly mark left on refresh/F5. A student who
  closes the tab without clicking Leave stays recorded until the teacher stops
  the class — defensible (they were in the room), and stop already closes
  everyone.
- **No `Status` column on the model** — `left_at IS NULL` already encodes it.
- **No LiveKit webhook for leave** — new infra (webhook endpoint + signature
  verification + identity mapping) for a marginal gain; the button + stop
  covers the real flows.
