# LabCast — Master Plan

> Canonical architecture + governance. Task roadmap → `master_tasks.md`.
> Process/commit/code-style rules → `AGENTS.md`.

LabCast is a **browser-only classroom screen-broadcasting system** for a college
LAN. A teacher shares a screen/window/tab; 100–500 student browsers watch via
**LiveKit** (media plane). **Django** is the control plane (auth, device/PAT
authorization, classes, attendance, blocking). **Caddy** terminates HTTPS.
**SQLite** (WAL) stores application data.

---

## 0  Frozen Requirements (Phase 0)

Confirmed 2026-08-10. Changing any of these reopens Phase 0.

| # | Requirement | Decision |
|---|-------------|----------|
| R1 | Delivery | Website only. No desktop, mobile, or native client. |
| R2 | Recording | None. No audio, video, or screenshot capture, ever. |
| R3 | LAN topology | Star. All classrooms + server home-run to one central switch. |
| R4 | Capacity | 100 minimum, 500 maximum. **1 Gbps NIC caps real capacity at ~250** (§11, §20). |
| R5 | Screen sharing | Teacher publishes; students subscribe only. Enforced by LiveKit token grant. |
| R6 | Student identity | Name + roll number + machine number, collected on **every** join. Never prefilled — students do not use fixed machines. |
| R7 | Teacher visibility | Joined count, plus detail view of name/roll/machine per joined student. |
| R8 | PAT | Device identity, not person identity. Always issued on approval. Backs teacher block/kick. |
| R9 | PAT lifecycle | Yearly expiry and rotation. |
| R10 | Own devices | Must be on the same LAN, then request teacher approval — an IP the teacher has not registered as a lab machine is never auto-approved. |
| R11 | Anti-spam | Simultaneous/repeated join requests → temporary block. Teacher can unblock. |
| R12 | Block expiry | Registered lab IP → auto-lifts at next server-local midnight (seating changes daily). Unregistered IP → until a teacher lifts it. |
| R13 | Admin access | Host system only. Enforced by a `127.0.0.1`-published listener, not an app-level IP check. No LAN device can reach it. |
| R14 | Admin UI | Custom page. Register/remove/block teacher devices, manage registered lab IPs, view security events. Django's stock admin stays as a local break-glass tool. |
| R15 | Teacher authenticity | Teacher device registration issues a teacher PAT. Publishing requires **teacher PAT + Django login** — the PAT alone is a bearer token and never sufficient. |
| R16 | PAT hardening (all PATs) | 256-bit CSPRNG, stored SHA-256 hashed, `Secure`+`HttpOnly`+`SameSite=Strict`, timing-safe comparison, IP-bound, revocable. |

---

## 1  V1 Scope

### In scope

Browser-only screen sharing over LAN, teacher → students, via LiveKit SFU.

### Explicitly out of scope

Desktop app · PWA · browser extension · native student app · audio/mic/camera ·
recording/screenshots · chat · file transfer · P2P mesh · video through Django
or plain WebSocket · custom WebRTC · Kubernetes · multicast (v1) · TURN (unless
testing proves required) · server-side transcoding · Redis or Django Channels
(unless demonstrated need).

---

## 2  Architecture

```
College LAN
    │
Central Switch
    │
┌───┴──────────────────────────┐
│   Main Server (fixed IP)     │
│  ┌──────┐ ┌──────┐ ┌──────┐ │
│  │Caddy │ │Django│ │LiveKit│ │
│  │HTTPS │ │Ctrl  │ │SFU   │ │
│  └──┬───┘ └──┬───┘ └──┬───┘ │
└─────┼────────┼────────┼─────┘
      │        │        │
   HTTPS    API      WebRTC
      └────────┴────────┘
         Student Browsers
```

**Hard rule:** `Teacher → LiveKit → Students`. Django **never** carries video.

| Layer | Responsibility |
|-------|---------------|
| **Django** | Device/IP registration, teacher/student auth, access requests, PAT management, class CRUD, attendance, blocking, security events, LiveKit token issuance |
| **LiveKit** | WebRTC, screen publish/subscribe, encrypted media forwarding, network adaptation, reconnection |
| **Caddy** | HTTPS termination, reverse proxy, security headers, admin plane isolation (host-loopback listener, §9) |
| **SQLite** | All application data (local SSD only — never NFS/SMB/cloud-sync) |

---

## 3  Technology Stack

| Component | Choice |
|-----------|--------|
| Application | Django |
| Database | SQLite (WAL, NORMAL sync, busy-timeout) |
| Media server | LiveKit |
| Reverse proxy | Caddy |
| Deployment | Docker Compose |
| Python env | uv |
| Teacher browser | Chrome / Edge / Firefox |
| Student browser | Chrome, Edge; Firefox after testing |

No Redis, no Django Channels unless a future phase proves the need.

---

## 4  Device Enrollment & PAT Flow

1. Student opens LabCast → server identifies device/IP.
2. If **not authorized** → AccessRequest created (state `PENDING`) → teacher
   notified.
3. Teacher **accepts** → server generates a **PAT** (Persistent Access Token),
   stored as a `Secure; HttpOnly` cookie in the browser **and** in a server-side
   record. Device is now authorized.
   Teacher **rejects** → request moves to `REJECTED`.
4. PAT ≠ LiveKit token. PAT = long-term device identity; LiveKit token =
   short-lived per-session media permission.
5. PATs expire/rotate **yearly**; a new enrollment cycle generates a replacement.

### Teacher devices

Registered by the administrator from the host-only admin plane (§9) — never by
self-service, never by a teacher, never over the LAN. Registration issues a
**teacher PAT**, marking that device as teacher-capable.

Publishing a screen requires **teacher PAT + Django login**. The PAT alone
proves only "this is a registered teacher machine"; the password proves "a
teacher is at it". A student who copies a teacher PAT cookie still cannot
publish. See §9.

Admin can revoke a teacher device at any time, which invalidates its PAT
immediately.

### Access-request states

`PENDING` · `APPROVED` · `REJECTED` · `BLOCKED` · `EXPIRED` · `REVOKED`

### Anti-spam / abuse

Repeated requests from the same IP/device → rate limit → temporary block →
teacher sees block → teacher can unblock. Security events are logged.

Block expiry is **tiered** by whether the device's IP is on the teacher's
registered-student-device list:

- **Registered IP** → block auto-expires at the next **midnight, server-local
  time**. Seating changes daily, so yesterday's offender is not today's occupant
  of that seat.
- **Unregistered IP** → block persists until a teacher lifts it manually. An
  unknown device has no reason to be trusted by the passage of time.

"Registered" means the IP appears in the teacher-maintained list of known
student-lab machines (§8, `RegisteredIP`). A student's own laptop is
unregistered by definition and therefore blocks indefinitely.

### Blocklist record

Block ID, Device ID, IP, Reason, Created At, Expires At, Created By, Status.
`Expires At` = next server-local midnight for registered IPs, `NULL`
(indefinite) for unregistered ones. Teacher/admin can manually lift either kind.

Expiry is evaluated **lazily on read** — a block is lifted the first time it is
checked after `Expires At` passes. No scheduled job, no clock daemon.

---

## 5  Class Session & Student Join

### Teacher flow

Login → Create Class → Generate Class URL → Start LiveKit session → Share screen
→ Monitor (approve/reject requests, block/kick devices, view live roster) → End
Class.

Only the teacher publishes. Students are **subscribe-only** — enforced by the
LiveKit token grant, not by the UI.

### Live roster

The teacher sees a joined-student count, and a detail view listing each joined
student's **name, roll number, and machine number** — the values from that
join's identity form. Block/kick acts on the `Device` (via its PAT), so a kick
removes whoever is currently at that machine.

### Student join (returning)

Open LabCast → PAT detected & validated → device not blocked → **student fills
identity form (name, roll number, machine number)** → class permission OK →
Django issues LiveKit token → student joins LiveKit room → receives screen.

The identity form is required on **every** join, never prefilled. Students do
not use a fixed machine, so a PAT identifies the *device* and never the person
sitting at it.

### Student join (new)

Open LabCast → no valid PAT → **is the IP on the teacher's registered list?**

- **Yes** (lab machine) → enrollment flow (§4), teacher approves → PAT issued.
- **No** (student's own laptop, same LAN) → AccessRequest to the teacher →
  on approval, PAT issued.

Either way, once approved the join proceeds as returning (identity form
included). Spamming requests triggers the tiered block in §4.

### Authorization checks before token issuance

PAT valid · device not blocked · IP matches · class permission granted.

Knowing a class URL alone is **not** sufficient to bypass authorization.

---

## 6  Attendance

Django records per student-session: Student, Device, Class, Join Time, Leave
Time, Duration, Status. Teacher can view attendance per class.

---

## 7  Teacher Dashboard

View active students (count + name/roll/machine detail) · pending requests ·
accept/reject requests · block/kick/unblock devices · revoke devices ·
manage registered lab IPs · create/start/stop classes · view attendance ·
view security events.

---

## 8  Data Model (Conceptual Entities)

Teacher · Student · Device · PAT/DeviceToken · Class · ClassMembership ·
AccessRequest · Attendance · BlockRecord · SecurityEvent · RegisteredIP.

`Device` carries a role (student or teacher); a teacher device is registered
only from the admin plane (§4). PATs are stored hashed, never in plaintext (§9).

```
Teacher ── Class ──┬── AccessRequests
                   ├── Attendance
                   └── LiveKit Session

Teacher ── RegisteredIP (known lab machines)

Device ──┬── IP Address
         ├── PAT
         ├── Status / SecurityEvents
         └── BlockRecord

Attendance ──┬── Device
             ├── Class
             └── Name / Roll No / Machine No  (per-join, from the form)
```

Student ↔ Device is **per-session, not persistent** — the link is captured on
each join via the identity form and lives on `Attendance`, not as a `Device`
foreign key. `RegisteredIP` is the teacher's list of known lab machines; it
drives tiered block expiry (§4).

---

## 9  Security Model

Layered authorization: Network → IP auth → Device/PAT → Teacher approval →
Class auth → LiveKit token → WebRTC media.

Requirements: HTTPS · Secure + HttpOnly cookies · CSRF · PAT
validation/expiration/revocation · device auth · IP auth · class auth · LiveKit
token auth · rate limiting · temporary blocking · security-event logging ·
teacher/admin auth · security headers · admin IP restrictions.

### Admin plane

The admin interface is reachable **only from the server itself**. This is
enforced at the **socket**, not in application code: Caddy serves admin on a
listener published to `127.0.0.1` only, so the kernel refuses LAN connections
before any Django code runs. There is no IP allowlist to misconfigure and no
header to spoof.

- Two independent blocks, both in `caddy/Caddyfile`:
  1. Admin port `8443` is published as `127.0.0.1:8443` in `docker-compose.yml`.
     A LAN client gets **connection refused** by the host kernel.
  2. The LAN listener **aborts** `/admin*` — no status, no body, no hint the
     path exists. This is the backstop if (1) is ever misconfigured.
- Do **not** add `bind 127.0.0.1` to the Caddyfile: inside a container that is
  the *container's* loopback, which Docker's published port cannot reach. The
  compose port binding is the control.
- Django cannot enforce this itself. Every request arrives from Caddy's
  container IP, so `REMOTE_ADDR` is identical for LAN and local traffic — an
  application-level "is this localhost" check is not merely redundant here, it
  is unimplementable until real-client-IP forwarding lands (Phase 1/4).
- Remote administration = SSH to the server, then use it locally. Deliberate.
- Custom admin UI, not Django's stock `/admin`. Django admin stays available
  locally as a break-glass tool.

Administrator capabilities: register a device as a **teacher device**, remove
one, block any device, manage the registered lab-IP list (§4), view security
events.

### Teacher authenticity

A teacher device gets a **teacher PAT** at registration. A PAT in a cookie is a
**bearer token** — whoever holds it is treated as that device. Copy the cookie,
copy the identity. So the teacher PAT is **necessary but never sufficient**:

**Teacher = valid teacher PAT (device) + Django login (password).**

Both, every session. A stolen cookie alone grants nothing without the password;
a stolen password alone grants nothing from an unregistered device. Neither
factor is load-bearing by itself. Students need no password — a student PAT
carries no destructive power, so the weaker check matches the weaker capability.

### PAT storage — applies to every PAT, student and teacher

- Generated with `secrets.token_urlsafe(32)` — 256 bits, CSPRNG. Never a
  sequence, hash of device attributes, or anything derivable.
- Stored **hashed** (SHA-256) server-side. The raw value exists only in the
  cookie. A database leak does not yield usable tokens. Plain SHA-256 is correct
  here — the input is high-entropy, so password-style KDFs buy nothing.
- Cookie flags: `Secure`, `HttpOnly`, `SameSite=Strict`. HttpOnly puts it out of
  reach of any injected script; SameSite kills cross-site forced requests.
- Compared with `secrets.compare_digest` — timing-safe.
- Bound to the device's IP. A PAT presented from a different IP is rejected and
  logged as a security event.
- Revocable and yearly-rotating (§4).

### Honest limits

"Rock solid" is a property of the whole deployment, not of Django:

1. **IP binding is only as strong as the switch.** Without DHCP snooping, IP
   Source Guard, and port security (§10), a LAN attacker can spoof a source IP.
   The switch config is a security control, not a nice-to-have.
2. **Physical access to a logged-in teacher machine defeats any cookie scheme.**
   Screen-lock policy covers this; software cannot.
3. **HTTPS is mandatory for any of this to hold.** Over HTTP, `Secure` cookies
   are never transmitted and PATs cross the wire in clear text.

---

## 10  Network Requirements

- Server: wired 1 Gbps Ethernet, static IP, sleep disabled. Wi-Fi **not** permitted.
- Topology: **star** — every classroom and the server home-run to one central
  switch. No daisy-chained switches between students and the server.
- Switch: 1 Gbps server port; 1 Gbps classroom uplinks preferred.
- 100 Mbps is **not** sufficient for 100+ viewers. 1 Gbps is **not** sufficient
  for 500 (§11).
- IP-based auth requires: unique fixed/DHCP-reserved addresses, no student
  network changes, no NAT between students and LabCast, Django sees real client
  IP, IPv6 consistently handled, no duplicate IPs.
- Recommended switch hardening: DHCP snooping, IP Source Guard, port security,
  DAD, VLAN isolation.

---

## 11  Capacity Planning

Confirmed target: **100 minimum, 500 maximum.**

~1.5–2 Mbps per student. Add ~30 % margin.

| Students | 1.5 Mbps (raw/margin) | 2 Mbps (raw/margin) |
|-------:|----------------------:|--------------------:|
| 100 | 150 / ~200 Mbps | 200 / ~260 Mbps |
| 150 | 225 / ~300 Mbps | 300 / ~390 Mbps |
| 200 | 300 / ~400 Mbps | 400 / ~520 Mbps |
| 250 | 375 / ~490 Mbps | 500 / ~650 Mbps |
| 500 | 750 / ~975 Mbps | 1000 / ~1300 Mbps |

**The 1 Gbps NIC caps this system at ~250 students.** At 500 the raw stream
alone is 750 Mbps–1 Gbps before margin — the link saturates and every viewer
degrades together. 500 is reachable only with a 2.5 Gbps or 10 Gbps NIC and a
switch port to match. Until that hardware exists, 250 is the ceiling regardless
of software. See §20.

Actual varies with screen changes, WebRTC overhead, retransmissions, congestion,
keyframes, browser behavior, multiple classrooms. Software cannot fix a saturated
link.

---

## 12  Server Specification

Current: Intel Core i3 (exact model TBD), 8 GB RAM, 512 GB storage, 1 Gbps NIC.

Before production, record: exact CPU model/gen/cores/threads/base+turbo freq,
NIC model, OS, whether server doubles as teacher workstation.

Likely bottlenecks: network egress → LiveKit packet processing → teacher
encoding → old CPU → thermal throttling → switch congestion → packet loss.

8 GB RAM may suffice for a pilot if the host runs no other heavy software. A
dedicated server is recommended.

---

## 13  Failure Handling

Handle explicitly: invalid/expired/revoked PAT · blocked device · unknown device
· rejected/expired request · teacher offline · LiveKit unavailable · Django
unavailable · network congestion · student/teacher disconnect · server restart.

On reconnection, **revalidate authorization** — do not blindly trust a previous
session.

---

## 14  Backup & Monitoring

**Backup:** SQLite DB, Django/Caddy/LiveKit/Docker config, env secrets. Never
keep the only backup on the production disk.

**Monitor:** CPU, RAM, disk, network TX/RX, packet loss, LiveKit/Django/Caddy
health, DB size, active classrooms, active viewers, failed access requests,
blocked devices.

---

## 15  Repository Layout

```
labcast/
├── AGENTS.md / CLAUDE.md       — working rules
├── master_plan.md              — this file
├── master_tasks.md             — live roadmap
├── .env.example / .gitignore / README.md
├── backend/                    — Django (config, accounts, devices, classes,
│                                 attendance, security, broadcast)
├── frontend/                   — templates, static, js
├── caddy/Caddyfile
├── livekit/config/
├── data/                       — SQLite (local SSD only)
├── tests/
├── docs/                       — ARCHITECTURE.md, SECURITY.md, DEPLOYMENT.md,
│                                 TESTING.md
└── planning/                   — git-ignored per-task working docs
```

The broadcast app is named `broadcast` (avoids import conflict with the
`livekit` package). Structure may adjust if Django conventions demand it; major
deviations must be justified.

---

## 16  Development Roadmap

Live checkable items → `master_tasks.md`. Phase descriptions:

| Phase | Focus | Deliverable |
|------:|-------|-------------|
| 0 | Requirements freeze | Final requirements document |
| 1 | Network validation | Network readiness report |
| 2 | Server foundation (Linux, Docker, Caddy, Django, SQLite, LiveKit) | All services running |
| 3 | Django foundation (teacher auth, student/device/class models, dashboard) | Working control panel |
| 4 | Device enrollment (detection, IP recording, enrollment page, request flow) | Complete enrollment system |
| 5 | PAT system (generate, cookie storage, server record, validate/expire/revoke, yearly rotation) | Persistent device identity |
| 6 | Anti-spam security (rate limit, temp block, expiry, unblock, security events) | Abuse-resistant enrollment |
| 7 | Class management (CRUD, URL, membership, dashboard, student access) | Classroom control system |
| 8 | LiveKit integration (deploy, token gen, publish/subscribe, room mgmt, reconnect; prove 1→1, 1→10, scale up) | Screen broadcast working |
| 9 | Attendance (join/leave events, duration, records, teacher view) | Attendance system |
| 10 | Security hardening (HTTPS, cookies, auth, IP, PAT, LiveKit token, blocklist, headers) | Security audit pass |
| 11 | Performance testing (10/25/50/100/150/200/250 viewers; CPU/RAM/net/latency/stability) | Capacity report |
| 12 | Real classroom load test (teacher workload + 50–250 students) | Validated capacity |
| 13 | Production deployment (static IP, auto-start, backups, monitoring, logs, accounts, PAT lifecycle) | Production-ready system |

Do not start Phase 8 before Phases 0–7 are done and verified.

---

## 17  Testing Requirements

| Area | Cases |
|------|-------|
| Device | new, existing, revoked, blocked |
| PAT | valid, invalid, expired, revoked |
| Access request | create, approve, reject, duplicate, spam |
| Blocking | temp block, expiry, manual unblock |
| Classes | authorized, unauthorized, blocked student, invalid LiveKit auth |
| Attendance | join, leave, duration |

---

## 18  Engineering Rules

1. Work incrementally — test/log/verify after every phase before moving on.
2. Do not hide errors — report what failed, why, how it was fixed.
3. Keep architecture simple — no infra without demonstrated need.
4. Media separation is mandatory — never `Teacher → Django → Video → Student`.
5. Security before convenience — never bypass auth for dev speed.
6. Do not rewrite working components unnecessarily.

Extended rules (commits, SPDX headers, comments, YAGNI, task planning) →
`AGENTS.md`.

---

## 19  Governance & Workflow

- **`AGENTS.md`** is the canonical rules file (read first). `CLAUDE.md` adds
  Claude-specific notes; on conflict `AGENTS.md` wins.
- Before each task: fetch current docs via Context7, write
  `planning/<task-slug>/implementation-plan.md` + `tasks.md` (git-ignored).
- After task: update `master_tasks.md` and code; planning docs are ephemeral.

---

## 20  Open Items

- **License**: not chosen; SPDX headers carry `FileCopyrightText` only.
- **GitHub push**: repo initialized locally; push manually.
- **NIC vs. 500-student target**: the confirmed max is 500, but a 1 Gbps NIC
  saturates at ~250 (§11). Either procure 2.5/10 Gbps networking or accept 250
  as the real ceiling. Phase 11 must not claim a number it has not tested.

---

## 21  Future (Post-V1 Only)

PostgreSQL · Redis · Django Channels · multicast · TURN · multiple servers ·
advanced monitoring · network segmentation · additional classroom features.

Core separation always holds: **Django = Control, LiveKit = Media.**
