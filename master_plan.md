# LabCast — Master Plan

> Canonical architecture + governance. Task roadmap → `master_tasks.md`.
> Process/commit/code-style rules → `AGENTS.md`.

LabCast is a **browser-only classroom screen-broadcasting system** for a college
LAN. A teacher shares a screen/window/tab; 100–250 student browsers watch via
**LiveKit** (media plane). **Django** is the control plane (auth, device/PAT
authorization, classes, attendance, blocking). **Caddy** terminates HTTPS.
**SQLite** (WAL) stores application data.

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
| **Caddy** | HTTPS termination, reverse proxy, security headers, admin IP restriction |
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

### Access-request states

`PENDING` · `APPROVED` · `REJECTED` · `BLOCKED` · `EXPIRED` · `REVOKED`

### Anti-spam / abuse

Repeated requests from the same IP/device → rate limit → temporary block →
teacher sees block → teacher can unblock. Security events are logged.

### Blocklist record

Block ID, Device ID, IP, Reason, Created At, Expires At, Created By, Status.
Teacher/admin can manually lift a temporary block.

---

## 5  Class Session & Student Join

### Teacher flow

Login → Create Class → Generate Class URL → Start LiveKit session → Share screen
→ Monitor (approve/reject requests, block/unblock, view attendance) → End Class.

### Student join (returning)

Open LabCast → PAT detected & validated → device not blocked → class permission
OK → Django issues LiveKit token → student joins LiveKit room → receives screen.

### Student join (new)

Open LabCast → no valid PAT → enrollment flow (§4) → once approved, same as
returning flow.

### Authorization checks before token issuance

PAT valid · device not blocked · IP matches · class permission granted.

Knowing a class URL alone is **not** sufficient to bypass authorization.

---

## 6  Attendance

Django records per student-session: Student, Device, Class, Join Time, Leave
Time, Duration, Status. Teacher can view attendance per class.

---

## 7  Teacher Dashboard

View active students · pending requests · accept/reject requests · block/unblock
devices · revoke devices · create/start/stop classes · view attendance · view
security events.

---

## 8  Data Model (Conceptual Entities)

Teacher · Student · Device · PAT/DeviceToken · Class · ClassMembership ·
AccessRequest · Attendance · BlockRecord · SecurityEvent.

```
Teacher ── Class ──┬── AccessRequests
                   ├── Attendance
                   └── LiveKit Session

Device ──┬── IP Address
         ├── PAT
         ├── Student
         ├── Status / SecurityEvents
         └── BlockRecord
```

---

## 9  Security Model

Layered authorization: Network → IP auth → Device/PAT → Teacher approval →
Class auth → LiveKit token → WebRTC media.

Requirements: HTTPS · Secure + HttpOnly cookies · CSRF · PAT
validation/expiration/revocation · device auth · IP auth · class auth · LiveKit
token auth · rate limiting · temporary blocking · security-event logging ·
teacher/admin auth · security headers · admin IP restrictions.

---

## 10  Network Requirements

- Server: wired 1 Gbps Ethernet, static IP, sleep disabled. Wi-Fi **not** permitted.
- Switch: 1 Gbps server port; 1 Gbps classroom uplinks preferred.
- 100 Mbps is **not** sufficient for 100+ viewers.
- IP-based auth requires: unique fixed/DHCP-reserved addresses, no student
  network changes, no NAT between students and LabCast, Django sees real client
  IP, IPv6 consistently handled, no duplicate IPs.
- Recommended switch hardening: DHCP snooping, IP Source Guard, port security,
  DAD, VLAN isolation.

---

## 11  Capacity Planning

~1.5–2 Mbps per student. Add ~30 % margin.

| Students | 1.5 Mbps (raw/margin) | 2 Mbps (raw/margin) |
|-------:|----------------------:|--------------------:|
| 100 | 150 / ~200 Mbps | 200 / ~260 Mbps |
| 150 | 225 / ~300 Mbps | 300 / ~390 Mbps |
| 200 | 300 / ~400 Mbps | 400 / ~520 Mbps |
| 250 | 375 / ~490 Mbps | 500 / ~650 Mbps |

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

---

## 21  Future (Post-V1 Only)

PostgreSQL · Redis · Django Channels · multicast · TURN · multiple servers ·
advanced monitoring · network segmentation · additional classroom features.

Core separation always holds: **Django = Control, LiveKit = Media.**
