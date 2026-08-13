# Phase 6 — Tasks

Live subtask list for the Phase 6 implementation. Per `AGENTS.md`, check off only
after the item is implemented, tested, and verified.

- [x] `security.BlockRecord` + `security.SecurityEvent` models
- [x] `security/events.py` log helper (cycle-safe)
- [x] Rate limit + block in `EnrollView.post`
- [x] Tiered expiry (registered → midnight, unregistered → NULL)
- [x] Lazy expiry on read (`active_for`)
- [x] Blocked-device status page banner
- [x] Teacher blocked-devices list + unblock action
- [x] Teacher security-events list
- [x] `pat_ip_mismatch` security event in `DeviceToken.validate`
- [x] Admin `block_devices` action writes a `BlockRecord`
- [x] Dashboard blocked-device count
- [x] Migration generated and applied clean
- [x] `tests/test_phase6.py` — §17 blocking matrix, rate limit, events
- [x] `./check-before-commit` green
- [x] `master_tasks.md` Phase 6 items checked
