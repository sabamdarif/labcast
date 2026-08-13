# Phase 5 — Subtasks

- [x] 1. PAT settings — cookie name, 365-day lifetime, Secure flag tied to DEBUG
- [x] 2. `DeviceToken` model — `hash_pat`, `issue`, `validate`, `revoke`, `revoke_for`,
       `is_active`; migration 0004
- [x] 3. `devices/pat.py` — `set_pat_cookie` / `clear_pat_cookie`
       (Secure + HttpOnly + SameSite=Strict)
- [x] 4. Middleware — validate presented PAT (timing-safe, IP-bound), attach
       `request.device_token`, mint for approved devices, clear stale cookies
- [x] 5. Revocation paths — `AccessRequest.reject`, teacher-device removal, admin
       block action, stock-admin revoke action
- [x] 6. `TeacherDeviceRequiredMixin` — teacher PAT **and** Django login
- [x] 7. `rotate_pats` management command (+ `--dry-run`)
- [x] 8. `tests/test_phase5.py` — master_plan §17 PAT matrix, cookie flags,
       end-to-end approval → cookie, both-factor gate, rotation
- [x] 9. `./check-before-commit` green (ruff, pyright, mypy, pytest)
- [x] 10. Tick Phase 5 in `master_tasks.md`
