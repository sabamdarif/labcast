# Phase 5 — PAT System · Implementation Plan

Scope: `master_tasks.md` §"Phase 5". Authority: `master_plan.md` §4 (enrollment/PAT
flow), §9 (security model, PAT storage), R8/R9/R15/R16.

Deliverable: **persistent approved-device identity** — an approved device carries a
PAT across sessions, and that PAT is the thing block/kick/revoke acts on.

## The problem that shapes the design

A PAT is delivered as a cookie, but **approval happens in the teacher's browser**.
The teacher clicking "approve" cannot set a cookie on the student's machine. The same
applies to teacher devices: the administrator registers them by IP from the host-only
admin plane, not from the teacher's browser.

Two ways out:

1. Mint the raw token at approval, store it, hand it over on the student's next
   request. **Rejected** — it puts a usable token in the database, which is exactly
   what §9 forbids.
2. Approval only flips device status. The PAT is minted on the device's **next
   request from its own IP**, and the raw value exists only in that response's
   cookie. **Chosen.**

(2) makes minting a property of the request path, not of any one view, so it lives in
`DeviceDetectionMiddleware` and covers every entry point — student status page,
teacher login, dashboard — with one rule:

> No valid PAT presented + device (matched by IP) is APPROVED → issue one, set the cookie.

## Decisions

| Question | Decision | Why |
|---|---|---|
| Where does the model live? | `devices.DeviceToken` | §8 lists PAT under `Device`; no new app earns its keep. |
| Hash | plain SHA-256 | §9 — input is 256-bit CSPRNG, so a password KDF buys nothing. |
| Lookup vs. timing-safety | index lookup on the digest, then `secrets.compare_digest` | The indexed column is the digest, not the secret; leaking digest timing leaks nothing without a preimage. Iterating all rows to compare would be O(n) per request for no gain. |
| Cookie lost (re-imaged lab PC, cleared browser) | re-mint, revoking the old PAT | Alternative is a device that is APPROVED but permanently unable to authenticate. IP binding is the trust boundary either way (§9 honest limits). |
| Does `validate()` check device status? | No — token only | Identification ≠ authorization. Phase 6 must still be able to identify a blocked device to show the teacher who it is. Status is checked at the gates, and PATs are revoked whenever a device leaves APPROVED. |
| `last_used_at` column | dropped | A DB write on every request, required by no Phase 5 item. |
| Yearly job | delete dead rows; rotation is the re-mint above | No scheduler, no clock daemon — matches the lazy-expiry stance in §4. |
| "Required to publish" | `TeacherDeviceRequiredMixin` | There is nothing to publish until Phase 8. The gate is the deliverable; Phase 8 applies it. |

## Files

| File | Change |
|---|---|
| `config/settings.py` | `PAT_COOKIE_NAME`, `PAT_LIFETIME_DAYS`, `PAT_COOKIE_SECURE` |
| `devices/models.py` | `hash_pat()`, `DeviceToken`; `AccessRequest.reject()` revokes |
| `devices/pat.py` | new — cookie set/clear, one place to audit the flags |
| `devices/middleware.py` | validate presented PAT, mint for approved devices, clear stale |
| `devices/admin.py` | register `DeviceToken`, revoke action, revoke on block |
| `devices/admin_views.py` | teacher-device removal revokes its PAT (§4) |
| `accounts/views.py` | `TeacherDeviceRequiredMixin` (PAT + login, R15) |
| `devices/management/commands/rotate_pats.py` | new — yearly cleanup |
| `devices/migrations/0004_devicetoken.py` | generated |
| `tests/test_phase5.py` | new |

## Edge cases decided up front

- **Expired PAT** — `is_active` false; re-minted on next visit if still APPROVED.
- **Revoked PAT** — same, but only after a teacher/admin re-approves the device.
- **PAT from a different IP** — rejected, logged via `logging` (the `SecurityEvent`
  model is Phase 6; a stdlib warning now avoids pre-empting it).
- **Stale/garbage cookie** — deleted from the browser so it stops being replayed.
- **Two devices, one IP** — a valid PAT wins over the IP lookup.
- **Empty `REMOTE_ADDR`** — never mint; a PAT bound to `""` would match any
  address-less request.
- **Blocked/rejected/revoked device** — PATs revoked at that moment, so the cookie
  cannot walk the device back in.
- **DHCP change** — PAT breaks by design; §10 requires reserved addresses.

## Out of scope (guarding against scope creep)

`SecurityEvent` model, rate limiting, tiered block expiry (Phase 6) · class
membership and the join identity form (Phase 7) · LiveKit tokens and the real publish
view (Phase 8) · real-client-IP forwarding through Caddy (Phase 1/10).
