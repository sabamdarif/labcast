# Phase 6 — Anti-Spam Security · Implementation Plan

Scope: `master_tasks.md` §"Phase 6". Authority: `master_plan.md` §4 (anti-spam/abuse,
blocklist record, tiered expiry), §9 (security events), §17 (blocking test matrix).

Deliverable: **abuse-resistant enrollment** — repeated request creation from one
device/IP earns it a temporary block instead of another access request; blocks carry
tiered expiry; the teacher can see and lift blocks; everything is audited.

## The shape of the spam and where it enters

The only request-creating surface is `EnrollView.post`. Duplicate suppression already
exists (one PENDING per device, none if APPROVED), so hammering the button does not
create rows. The real spam vector is a device that keeps re-applying after its request
is REJECTED — each POST creates a fresh PENDING request and floods the teacher's queue.
So the guard is: **count request creations per device inside a time window; past a
threshold, block instead of creating.** One mechanism covers both "request rate
limiting" and "repeated-request detection".

No Redis, no cache framework, no scheduled job — a windowed `count()` against SQLite
and lazy expiry on read. This is a LAN classroom; per-request DB reads are free here.

## Decisions

| Question | Decision | Why |
|---|---|---|
| Where do the models live? | `security.BlockRecord`, `security.SecurityEvent` | App scaffolded empty in Phase 3 for exactly this (§15 layout). |
| Block keyed by | `Device` (one per IP in this system) | Identity is per-IP (§4/§10); the record also stores the IP for display. |
| `BlockRecord` status column | dropped | Active ⇔ `expires_at IS NULL OR expires_at > now`. Lift = stamp `expires_at`. No column to drift from the timestamp. |
| Spam vs manual block expiry | `tiered=True` (spam): registered IP → next server-local midnight, unregistered → NULL. `tiered=False` (admin action): NULL, indefinite | §4 tiering is explicitly about the anti-spam flow; a deliberate admin block should not silently lift at midnight. |
| Lazy expiry | `active_for()` lifts an expired block on first read, device → PENDING | §4: "no scheduled job, no clock daemon". |
| Unblock restores what? | `PENDING`, never the pre-block status | The device must re-enroll; re-approval re-mints the PAT. Also exactly right for the registered-IP case — new occupant, fresh enrollment. |
| PAT on block | revoked | Block must take the identity away (§4); re-approval mints a fresh one. |
| Pending/approved request on block | marked `BLOCKED` | The student's status page then says blocked, not "waiting"/"approved". |
| Security events | `security.events.log_event()`; `pat_ip_mismatch` replaces the Phase-5 stdlib-only log | §4: "Security events are logged"; Phase 5 deferred the model to here. Keep the `logger.warning` too. |
| Where is the block enforced now? | enrollment POST + status page | Gates that need "device not blocked" (join, publish) are Phase 7/8 and already check `is_authorized`. |
| Teacher surfaces | blocked-devices list + unblock POST; security-events list | §7 dashboard items. Django admin registration covers the admin plane (R14). |

## Files

| File | Change |
|---|---|
| `security/models.py` | `BlockRecord`, `SecurityEvent` |
| `security/events.py` | new — `log_event()`; local import avoids the `devices`→`security`→`devices` cycle |
| `security/admin.py` | register both |
| `security/migrations/0001_initial.py` | generated |
| `config/settings.py` | `ENROLL_RATE_LIMIT`, `ENROLL_RATE_WINDOW_MINUTES` |
| `devices/models.py` | `DeviceToken.validate` logs `pat_ip_mismatch` event |
| `devices/views.py` | rate limit + block in `EnrollView.post`; `EnrollStatusView` shows block; `BlockedDevicesView`, `UnblockDeviceView`, `SecurityEventsView` |
| `devices/admin.py` | `block_devices` action creates a `BlockRecord` (indefinite) |
| `accounts/dashboard_urls.py` | block/unblock/security-events routes |
| `accounts/views.py` | dashboard blocked-device count |
| templates | `devices/blocked_devices.html`, `devices/security_events.html`, `enroll_status.html` block banner, dashboard links |
| `tests/test_phase6.py` | new — §17 blocking matrix + rate limit + events |

## Edge cases decided up front

- **Blocked device POSTs enroll** — redirected to status, no new request.
- **Spammer cycles reject→re-apply** — 3 creations per 10 min → block. Thresholds are
  settings with sane defaults, tunable in Phase 10.
- **Registered IP, midnight passes** — first status-page read lifts the block; device
  returns to PENDING; the new occupant re-enrolls.
- **Unregistered IP** — `expires_at` NULL; lifts only by teacher action.
- **Admin blocks (Django action)** — `BlockRecord` with `tiered=False`: indefinite.
- **Device blocked with no record (old data / manual admin edit)** — unblock view
  falls back to resetting status; `active_for` returns the record or None.
- **PAT presented from another IP** — rejected as before, now also audited as a
  `SecurityEvent` (the event write happens inside `validate`, local import to dodge
  the import cycle).
- **Ambiguous midnight (DST)** — `make_aware` default raises only in the rare
  ambiguous midnight; server timezone is UTC today. Accepted.

## Out of scope (guarding against scope creep)

Rate limiting on non-enrollment endpoints · kick/block on joined devices (Phase 7) ·
real-client-IP forwarding (Phase 10) · pagination on the event list (200-row cap is
plenty for a classroom) · a Redis/cache-backed limiter (no demonstrated need).
