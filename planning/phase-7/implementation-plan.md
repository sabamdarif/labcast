# Phase 7 — Class Management · Implementation Plan

Scope: `master_tasks.md` §"Phase 7". Authority: `master_plan.md` §5 (class session &
student join), §6 (attendance), §8 (data model), §17 (classes test matrix).

Deliverable: **classroom control system** — teacher creates/starts/stops classes and
sees a live joined roster (count + name/roll/machine); a student with an approved,
unblocked device opens the class URL, fills the per-join identity form (never
prefilled), and is recorded as present. No LiveKit yet — Phase 8 attaches the media
plane to this join.

## What "joined" is

The per-session link between device and class is explicitly **not** a persistent
membership — §8 says the link is captured per-join and "lives on Attendance, not as a
Device foreign key". So there is no `ClassMembership` model; the roster is
`Attendance` rows with `left_at IS NULL`. The `attendance` app has sat empty since
Phase 3 for exactly this.

`LabClass` already carries `room_id`, `status`, `start()`/`end()`. The join URL is
`/class/<room_id>/`.

## Decisions

| Question | Decision | Why |
|---|---|---|
| Membership entity | none — `Attendance` is the join record | §8: per-session link lives on Attendance; roster = `left_at IS NULL` |
| Attendance fields | device, lab_class, name, roll_number, machine_number, joined_at, left_at | The §8 per-join identity tuple, exactly. Duration/leave events are Phase 9. |
| Class URL | `/class/<uuid:room_id>/` | `room_id` is already the stable LiveKit room name (§3 model docstring). |
| Teacher management URLs | `/classes/` list · `/classes/new/` · `/classes/<room_id>/` detail · start/stop/delete/kick/block POSTs | Mirrors the existing dashboard/action pattern (POST-only mutations). |
| Join gating | PENDING → "not started"; ENDED → "ended"; device missing/not APPROVED → enroll link; blocked → "blocked"; else identity form | The §5 pre-token authorization checks minus LiveKit, which is Phase 8. |
| Identity form | plain Django `Form`, no initial values | R6: collected on every join, never prefilled. |
| Duplicate join | one active Attendance per (device, class); re-POST redirects to the joined state | Refresh/multi-tab must not fabricate roster rows. |
| Kick | stamp `left_at` on the Attendance row | Without LiveKit there is nothing else to disconnect; Phase 8 adds the media-plane kick. |
| Block | `BlockRecord.block(..., tiered=False)` + stamp `left_at` | Teacher block is deliberate, like the admin block — indefinite until lifted (§4 "teacher/admin can manually lift"; Phase 6 set `tiered=False` for deliberate blocks). |
| Class stop | `end()` + stamp `left_at` on all active attendances | Roster must not show joined students in an ENDED class. |
| Delete | POST, refused while ACTIVE | CRUD cleanup; an ACTIVE class has a live roster. Rename skipped — delete+recreate covers a typo. |

## Files

| File | Change |
|---|---|
| `attendance/models.py` | `Attendance` |
| `attendance/admin.py` | register Attendance |
| `attendance/migrations/0001_initial.py` | generated |
| `classes/forms.py` | new — `IdentityForm` |
| `classes/views.py` | new — teacher views + `ClassJoinView` |
| `classes/urls.py` | new — management + join paths (`app_name = "classes"`) |
| `config/urls.py` | include `classes.urls` at root |
| `templates/classes/{list,form,detail,join}.html` | new |
| `templates/dashboard/home.html` | class rows link to detail; add "new class" link |
| `tests/test_phase7.py` | new |
| `master_tasks.md` | check off Phase 7 |
