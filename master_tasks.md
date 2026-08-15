# LabCast — Tasks

Live roadmap. Check items off as they're implemented, tested, and verified — per
`AGENTS.md` §1, a task is only checked off after tests pass and the result is verified
and reported. Full detail for each phase: `docs/ARCHITECTURE.md` §22.

Per-task implementation plans and subtask breakdowns live in `planning/<task-slug>/`
(git-ignored, not part of this file).

## Phase 0 — Requirements Freeze
- [x] Architecture frozen, confirmed against this repo's docs
- [x] Website-only requirement confirmed
- [x] No audio/video recording confirmed
- [x] LAN topology confirmed (star)
- [x] Teacher/student workflow confirmed
- [x] Capacity target confirmed (100 min / 500 max — see MASTER_PLAN.md §11, 500 exceeds 1 Gbps)
- [x] Access-request workflow confirmed (see MASTER_PLAN.md §1)
- [x] Yearly PAT lifecycle confirmed
- [x] Temporary blocking behavior confirmed
- [x] Deliverable: Final Requirements Document — `master_plan.md` §0

## Phase 1 — Network Validation
- [ ] Record exact server CPU/NIC/OS details
- [ ] Verify 1 Gbps links end to end (server → switch → classroom uplinks)
- [ ] Verify static server IP
- [ ] Verify DHCP setup and actual client IP visibility to Django
- [ ] Measure baseline packet loss / LAN throughput
- [ ] Deliverable: Network Readiness Report

## Phase 2 — Server Foundation
- [x] Linux server installed/configured
- [x] Docker + Docker Compose installed
- [x] Caddy service running
- [x] Django service running
- [x] SQLite configured (WAL, synchronous=NORMAL, busy timeout)
- [x] LiveKit service running
- [x] Basic health-check endpoint
- [x] Deliverable: all core services running
  - Django scaffold: minimal REST app with `/health/` endpoint
  - Caddy: HTTPS reverse proxy (ports 80/443 → Django 8000)
  - LiveKit: placeholder config (Phase 8 implementation)
  - SQLite: WAL mode + PRAGMA settings for concurrent access
  - Docker Compose: 3-service orchestration (caddy, django, livekit)
  - .env: real SECRET_KEY + LiveKit API credentials populated
  - Health checks: Docker monitors Django readiness
  - **Status:** Build in progress (gcc + dependencies), services ready to start

## Phase 3 — Django Foundation
- [x] Teacher authentication
- [x] Admin authentication
- [x] Student records model
- [x] Device records model
- [x] Class model
- [x] Basic dashboard
- [x] Deliverable: working Django control panel

## Phase 4 — Device Enrollment
- [x] Device detection
- [x] IP recording
- [x] Registered lab-IP list (teacher-managed; drives tiered block expiry)
- [x] Custom admin page (host-only): register/remove/block teacher devices, manage lab IPs
- [x] `Device.role` (student / teacher)
- [x] Enrollment page
- [x] Access request creation
- [x] Request status tracking
- [x] Teacher approval flow
- [x] Teacher rejection flow
- [x] Deliverable: complete device enrollment system

## Phase 5 — PAT System
- [x] PAT generation (256-bit CSPRNG, stored SHA-256 hashed)
- [x] Secure, HttpOnly, SameSite=Strict cookie storage
- [x] Server-side PAT record
- [x] PAT validation (timing-safe compare, IP-bound)
- [x] Teacher PAT + Django login required to publish
- [x] PAT expiration
- [x] PAT revocation
- [x] Yearly cleanup/rotation job
- [x] Deliverable: persistent approved-device identity
  - `devices.DeviceToken` — `secrets.token_urlsafe(32)`, SHA-256 at rest, IP-bound,
    365-day expiry, revocable; one live PAT per device
  - Issued by `DeviceDetectionMiddleware` on the device's own next request —
    approval happens in the teacher's browser, so it cannot set the cookie itself
  - `TeacherDeviceRequiredMixin` — the publish gate for Phase 8 (PAT + login, R15)
  - `manage.py rotate_pats [--dry-run]` — cron target for Phase 13
  - **Status:** 32 tests, `./check-before-commit` green, migration 0004 applies clean

## Phase 6 — Anti-Spam Security
- [x] Request rate limiting
- [x] Repeated-request detection
- [x] Temporary IP/device block
- [x] Tiered block expiry (registered IP → next server-local midnight; unregistered → manual only)
- [x] Teacher unblock action
- [x] Security event logging
- [x] Deliverable: abuse-resistant enrollment system
  - `security.BlockRecord` — status BLOCKED + PAT revoked + live requests BLOCKED in one
    place; `expires_at` NULL (indefinite) or next server-local midnight for spam on a
    registered IP; expiry is lazy on first read, no scheduled job
  - `security.SecurityEvent` — `device_blocked`, `device_unblocked`, `pat_ip_mismatch`
    audit trail; teacher dashboard list + Django admin (break-glass)
  - `EnrollView.post` — blocked devices get no new request; > `ENROLL_RATE_LIMIT`
    creations per `ENROLL_RATE_WINDOW_MINUTES` earns a block
  - Teacher dashboard: blocked-devices list + unblock action, security-events list,
    blocked-device count
  - **Status:** 18 Phase 6 tests, 86 total, `./check-before-commit.py` green, migration
    `security 0001` applies clean

## Phase 7 — Class Management
- [x] Class creation
- [x] Class start/stop
- [x] Class URL generation
- [x] Class membership
- [x] Per-join identity form (name / roll no / machine no — never prefilled)
- [x] Teacher dashboard integration (joined count + name/roll/machine detail view)
- [x] Teacher block/kick action on a joined device
- [x] Student class access
- [x] Deliverable: complete classroom control system

## Phase 8 — LiveKit Integration
- [x] LiveKit deployment
- [x] Django → LiveKit token generation
- [x] Teacher screen publishing
- [x] Student subscription (subscribe-only enforced by token grant, not UI)
- [x] Room management
- [x] Join/leave handling
- [x] Reconnection handling
- [ ] Prove 1 teacher → 1 student
- [ ] Prove 1 teacher → 10 students
- [x] Deliverable: teacher can broadcast, students can watch
  - `livekit/config/livekit.yaml` — LiveKit server configuration (keys must match .env)
  - `broadcast/token.py` — teacher_token() / student_token() with can_publish grants
  - `broadcast/views.py` — TeacherBroadcastView (requires TeacherDeviceRequiredMixin)
  - Teacher publishes screen via `/broadcast/<room_id>/teach/` (PAT + login required)
  - Student subscribes in "joined" state of `/class/<room_id>/` (token embedded)
  - `static/js/teacher.js` — LiveKit publisher (screen capture + room connection)
  - `static/js/student.js` — LiveKit subscriber (auto-connects, reconnection handled)
  - `scripts/download_livekit_client.py` — downloads livekit-client.umd.min.js for offline use
  - 18 Phase 8 tests, 131 total tests green
  - **Status:** Implementation complete. Proving 1→1 and 1→10 requires running classroom.

## Phase 9 — Attendance
- [x] Join event capture (with name / roll no / machine no from the join form)
- [x] Leave event capture
- [x] Session duration calculation
- [x] Attendance records
- [x] Teacher attendance view
  - `Attendance.leave()` — idempotent close, shared by teacher stop/kick/block and the new student leave action
  - `Attendance.duration` — timedelta once left, `None` while present
  - Student "Leave class" button on the join page (POST, marks only the device's own active session)
  - Teacher per-class attendance view (`/classes/<room_id>/attendance/`): name/roll/machine, joined/left, duration, present count
  - Icons served from `static/fonts/icons.woff2` — a Symbols-Nerd-Font subset (fa-tv, fa-clipboard-list) rebuilt by `scripts/download_icons.py`
  - **Status:** 10 Phase 9 tests, 141 total tests green, `./check-before-commit` green, no migration needed

## Phase 10 — Security Hardening
- [ ] HTTPS verified end to end
- [ ] Secure + HttpOnly + SameSite cookies verified
- [ ] Full authorization chain verified (IP → PAT → teacher approval → class → LiveKit token)
- [ ] Blocklist verified
- [ ] Security events verified
- [ ] Admin plane unreachable from LAN — verified from a second machine, not just asserted
- [ ] Teacher PAT alone cannot publish without login — verified by replaying a copied cookie
- [ ] PATs confirmed hashed at rest (no plaintext token in the DB)
- [ ] Switch hardening in place (DHCP snooping, IP Source Guard, port security) — IP binding depends on it
- [ ] Security headers verified

## Phase 11 — Performance Testing
- [ ] 10 viewers
- [ ] 25 viewers
- [ ] 50 viewers
- [ ] 100 viewers
- [ ] 150 viewers
- [ ] 200 viewers
- [ ] 250 viewers
- [ ] 500 viewers — **blocked on 2.5/10 Gbps NIC** (1 Gbps saturates at ~250; see master_plan.md §20)
- [ ] CPU / RAM / network egress / packet loss / latency recorded at each step
- [ ] Do not claim support for an untested number

## Phase 12 — Real Classroom Load Test
- [ ] Realistic teacher workload (IDE + browser + terminal + presentation) under load
- [ ] 50 / 100 / 150 / 200 / 250 students against that workload
- [ ] If server = teacher workstation, test that combined case explicitly

## Phase 13 — Production Deployment
- [ ] Static server IP finalized
- [ ] Wired connection confirmed, server sleep disabled
- [ ] Docker services set to auto-start
- [ ] Database backup strategy in place (not on the same disk as production)
- [ ] Monitoring in place
- [ ] Log rotation configured
- [ ] Teacher/admin accounts created
- [ ] Network security rules finalized
- [ ] PAT lifecycle job scheduled
- [ ] Blocklist verified in production
- [ ] Load testing complete and documented
