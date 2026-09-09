# LabCast Refactor Plan

PAT-based identity, single-URL broadcast, new teacher/student flow.

Archived plan: `/home/sabamdarif/.claude/plans/continue-calm-bear.md` (full detail).

## Objective

Rework LabCast so device identity is a PAT cookie (IP only at first contact), a single public URL carries pages + LiveKit signaling (`/livekit`), classes are identified by a 6-digit code, and the teacher workflow becomes a Class Overview dashboard with teacher-enrolled lab devices + "Ask To Join" for student-owned devices. Remove Django `/admin/` and the `:8443` admin plane; move admin `/host/` to the main host for teacher-device management.

## Key decisions

- **Identity:** PAT = device identity. IP only at first contact (match pre-enrolled lab IP, or create device for Ask-To-Join). Teacher device also PAT-bound; broadcast gated on TEACHER-role PAT linked to the logged-in teacher. Blocks operate on the PAT device. `is_known_lab` bool drives anti-spam tiering (`RegisteredIP` removed).
- **Ask-To-Join:** reject = keep device, clear identity, can re-ask; block = global lockout; unblock = PENDING (must re-ask) but keeps identity for prefill. Anti-spam: known-lab auto-expires at midnight → PENDING; unknown persists. Spam unknown device persisted (Device + PAT) then blocked. Remove-from-enroll = delete Device + revoke PAT.
- **Classes:** 6-digit random unique `code` (leading zeros allowed) as URL id; LiveKit room = separate internal UUID. Create = instant PENDING + link modal; Start = ACTIVE + broadcast page; one ACTIVE at a time; one-shot (no restart); Stop = ENDED + disconnect all students; PENDING >24h auto-delete; delete allowed for PENDING + ENDED. `/classes/<code>/` = single control surface (roster Kick/Block, requests tab, blocked tab, Start/Stop/Delete, share link, ended-attendance).
- **Broadcast:** self-hosted LiveKit; signaling WS through site URL (Caddy `/livekit` → `livekit:7880`); media direct via `rtc.node_ip` (env `LIVEKIT_NODE_IP`) on 7881/7882. `browser_livekit_url` → `ws(s)://<host>/livekit`. Broadcast page = share + manage panel + copyable join link; screen-share auto-starts; blocking a watching student kicks them immediately (`RoomServiceClient.remove_participant`).
- **Routing:** `/` role-based (unauth → login, teacher → `/dashboard/`, superuser → `/host/`). Dashboard = Class Overview (stat cards, live banner, Create Class modal, history with joined counts; stat cards → separate pages). Total Students = distinct devices with an Attendance row. Teacher header: no bell/Manage; admin sees Host link. `/host/` = admin (superuser) on main host, register teacher device by IP + create account + security-events. Student join `/class/<code>/`; `/join/` code entry redirects in; back-trap kept; poll until decision; auto-enter on approval; enrolled devices fill pre-filled identity form. Ask-To-Join only when ACTIVE, tied to class, identity stored on Device, global approval. Remove `/enroll/` and `/enroll/status/`.

## Implementation areas

1. models (devices/classes/accounts); remove Student & RegisteredIP; add code + Device identity/known-lab fields.
2. PAT middleware (identity = PAT; issue on first contact).
3. URL routing (role-based `/`, `code`-based class routes, `/join/`, dashboard sub-pages, remove `/admin/`).
4. views (dashboard Class Overview; class detail control surface; join states + Ask-To-Join; device enroll/pending/blocked; broadcast gate + join link).
5. templates (dashboard, class detail, join, broadcast, base nav; remove old list/overview/enroll).
6. config wiring (Caddy `/livekit` route + `/host/` on main host + drop `:8443`/`/admin`; compose; livekit `node_ip`; `browser_livekit_url`; settings; labcast URLs).
7. CLI `add_teacher`/`add_host` keep; teacher device PAT on first contact.
8. tests: update tests referencing removed models/routes; add coverage for codes, PAT-on-first-contact, Ask-To-Join, one-active-class.

## Verification

Run `./labcast up`; exercise teacher happy path (dashboard → Create Class → Start → broadcast page, one-active enforced), student lab-device path (enroll IP → `/join/` or link → pre-filled identity → join; PAT persists across IP change), Ask-To-Join (approve global / reject clears identity / block kicks), block/unblock (immediate kick, unblock → PENDING with prefill, known-lab midnight expiry), class lifecycle (block second start, stop disconnects all, delete PENDING+ENDED, 24h auto-delete), admin `/host/` on main host (no `:8443`/`/admin/`), and run the test suite.
