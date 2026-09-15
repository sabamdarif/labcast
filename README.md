# LabCast

A browser-only classroom screen-broadcasting system for a college LAN. A teacher
shares a screen/window/tab, and 100–250 student browsers watch it live via
LiveKit WebRTC with Django as the control plane.

**Django = control, LiveKit = media.** Django never carries video.

## Architecture

```
College LAN
    │
Central Switch
    │
┌───┴──────────────────────────┐
│   Main Server (fixed IP)     │
│  ┌──────┐ ┌──────┐ ┌──────┐  │
│  │Caddy │ │Django│ │LiveKit│  │
│  │HTTPS │ │Ctrl  │ │SFU   │  │
│  └──┬───┘ └──┬───┘ └──┬───┘  │
└─────┼────────┼────────┼──────┘
      │        │        │
   HTTPS    API      WebRTC
      └────────┴────────┘
         Student Browsers
```

**Hard limit:** ~250 students on a 1 Gbps NIC. 500 requires 2.5/10 Gbps.

## Prerequisites

- Linux server with **wired 1 Gbps Ethernet**, static IP, sleep disabled
- Docker + Docker Compose
- A central switch with all classrooms and the server home-run to it
- Students and server on the same LAN, no NAT between them
- Chrome/Edge/Firefox on teacher and student machines

## Setup

### 1. Clone and configure

```bash
git clone <your-repo-url> && cd labcast
cp .env.example .env
```

Edit `.env` with your secrets and server IP. At minimum:

| Variable | What to set |
|----------|-------------|
| `SECRET_KEY` | `python3 -c "import secrets; print(secrets.token_urlsafe(64))"` |
| `ALLOWED_HOSTS` | Add your server's LAN IP, e.g. `192.168.1.100,localhost,127.0.0.1` |
| `LIVEKIT_API_KEY` / `LIVEKIT_API_SECRET` | Replace `devkey`/`devsecret` with strong random values (must match `livekit/config/livekit.yaml`) |
| `LIVEKIT_URL` | `ws://livekit:7880` (container-to-container, leave as-is) |
| `CADDY_EMAIL` | Your email for Let's Encrypt (only matters if you enable HTTPS later) |

**LiveKit node IP — two places, kept in sync by the script.** LiveKit does
**not** expand environment variables inside `livekit/config/livekit.yaml`,
so `node_ip: ${LIVEKIT_NODE_IP}` would be rejected as an invalid IP and the
container crash-loops — the literal there must also be mirrored in `.env`'s
`LIVEKIT_NODE_IP`. You don't maintain that by hand: `./labcast check` (which
`up` runs on every start) detects this machine's address, rewrites both
files, and recreates the livekit container if it was running. So instead of
the old "edit two files whenever DHCP moves the lease" ritual:

```bash
./labcast up          # detects and syncs automatically
```

Overrides:

- `NODE_IP=<ip> ./labcast up` — force a specific address once.
- On a **public host**, set `LIVEKIT_NODE_IP=<public-ip>` in `.env`: a
  public declaration is honoured and never replaced by the machine's
  private interface address.

### 2. Download the LiveKit browser client

The LAN has no internet during class, so the JS SDK is vendored.

```bash
cd backend
uv run python ../scripts/download_livekit_client.py
cd ..
```

This downloads `backend/static/js/livekit-client.umd.min.js` (~1 MB). Run once
with internet access before deploying.

### 3. Build and start

```bash
docker compose up -d
```

Or, if you want the server to check the system, generate a TLS cert, and
register a hostname for you:

```bash
make up
```

See [Makefile commands](#makefile-commands) below.

### 4. Create your first teacher account

```bash
docker compose exec django uv run manage.py createsuperuser
```

The server is now running. Three services:

| Service | Port | Purpose |
|---------|------|---------|
| Caddy | 80 (LAN) | Reverse proxy, HTTPS termination |
| Caddy (admin) | 8443 (localhost only) | Admin plane — unreachable from LAN |
| Django | 8000 (internal) | Control plane |
| LiveKit | 7880–7883 | WebRTC media |

## Makefile commands

The `Makefile` wraps Docker Compose with pre-flight checks, self-signed TLS,
hostname registration, and a URL cheat sheet. Run these from the repo root.

### Recommended sequence

```bash
make up        # typical start — checks, cert, hosts, launch, URLs, logs
make down      # stop the server (containers removed, data volume kept)
make restart   # down then up — for config/.env changes
make logs      # follow live logs while the server runs
make check     # re-run the pre-flight checks anytime
make urls      # re-print the accessible URLs whenever you need them
```

| Command | What it does |
|---------|--------------|
| `make up` | Runs everything needed for a first start: **check → cert → hosts → start → URLs → live logs**. Press `Ctrl+C` to stop viewing logs; services keep running. |
| `make check` | Pre-flight: Docker installed & running, Compose available, ports free, `.env` present with a real `SECRET_KEY`, LiveKit JS bundle downloaded, config files exist. Exits non-zero if anything is wrong. |
| `make cert` | Generates a 10-year self-signed TLS certificate into `certs/` (git-ignored) if missing. **Idempotent** — does nothing if the cert already exists. Use `make cert-force` to regenerate. |
| `make cert-force` | Removes the existing cert and regenerates it. Needed after changing the `DOMAIN` variable. |
| `make hosts` | Adds `127.0.0.1 <DOMAIN>` to `/etc/hosts` so the hostname resolves locally. Needs passwordless `sudo`; otherwise it prints the line to add manually. |
| `make urls` | Prints every URL you can reach: HTTP/HTTPS, IP-based and domain-based, admin panel, LiveKit dashboard. |
| `make down` | Stops and removes containers. The `data` volume (SQLite DB) is **kept**. |
| `make restart` | `down` then `up` — use after editing `.env`, `docker-compose.yml`, or `caddy/Caddyfile`. |
| `make logs` | `docker compose logs -f` — live output of all three services. |

The hostname is configurable:

```bash
make DOMAIN=myclass.bcrec.com up
```

Crash recovery is handled by Docker itself: every service runs with
`restart: unless-stopped`, so a crashed container comes back automatically
(and the Django container's health check gates it). No manual babysitting.

### First start gotcha

Services report healthy only after their health checks pass (~30–60 s). If
`make up` reports a service stuck unhealthy, check its logs:

```bash
docker compose logs <service>
```

The two historical culprits on a fresh install: LiveKit API key/secret must be
set in both `.env` **and** `livekit/config/livekit.yaml` (same key name, and
the key format is `devkey: devsecret` with a space after the colon), and the
LiveKit browser client must have been downloaded (`scripts/download_livekit_client.py`).

## First-time configuration

All done from the server itself (SSH in, use a browser on the server, or curl):

### Register known lab machines

The admin panel at **`https://localhost:8443/admin-panel/`** lets you:

- **Register teacher devices** — the machine gets a teacher PAT (bearer token).
  Publishing a screen requires **teacher PAT + Django login** (R15). A stolen
  cookie alone can't publish; a stolen password alone can't publish from an
  unregistered device.
- **Manage lab IPs** — add the IP ranges of your lab machines. A student at a
  registered IP who spams join requests gets a block that auto-expires at next
  midnight (seating changes daily). An unregistered IP (student's own laptop)
  blocks indefinitely until a teacher lifts it.
- **Remove/revoke devices** — invalidates their PAT immediately.

The admin panel is **only reachable from the server itself** (published as
`127.0.0.1:8443`). The kernel refuses LAN connections before any code runs
(master_plan.md §9). Remote administration means SSH to the server and use it
locally.

### Django stock admin (break-glass only)

`https://localhost:8443/admin/` — Django's built-in admin. Available locally for
emergencies only. The LAN-facing Caddy at port 80 returns a blank abort for any
`/admin*` path.

## Usage

### Teacher flow

1. **Log in** at `http://<server-ip>/accounts/login/` with teacher credentials.
2. **Dashboard** at `http://<server-ip>/dashboard/` — see pending access
   requests, active classes, enrolled devices.
3. **Create a class** at `http://<server-ip>/classes/new/`.
4. **Start the class** from the class detail page. A unique room URL is
   generated — share it with students.
5. **Broadcast** at `http://<server-ip>/broadcast/<room-id>/teach/` — grants
   screen-sharing permission in the browser. Only the teacher publishes.
6. **Monitor** from the dashboard: joined count, live roster (name/roll/machine
   per student), pending requests, blocked devices. Approve/reject requests,
   kick or block individual devices.
7. **Stop the class** from the class detail page. Attendance records are
   closed automatically.

### Student flow

1. **Open the class URL** (`http://<server-ip>/class/<room-id>/`) in a browser.
2. **First visit** → device enrollment page. The teacher must approve the
   request. Once approved, a PAT is issued as a `Secure; HttpOnly; SameSite`
   cookie — the device is now authorized.
3. **Returning visit** → PAT detected → fill the identity form (name, roll
   number, machine number). This is required **every** join, never prefilled
   — students don't use fixed machines.
4. **Watch the screen** — the browser auto-connects to the LiveKit room and
   displays the teacher's shared screen.
5. **Leave** via the "Leave class" button on the page.

### Attendance

The teacher can view attendance per class at
`http://<server-ip>/classes/<room-id>/attendance/` — name/roll/machine, join
time, leave time, duration.

## Route reference

| Path | Who | What |
|------|-----|------|
| `/health/` | Any | Health check → `{"status":"ok"}` |
| `/accounts/login/` | Anyone | Teacher login |
| `/accounts/logout/` | Teacher | Logout |
| `/dashboard/` | Teacher | Main dashboard |
| `/dashboard/requests/` | Teacher | Pending enrollment requests |
| `/dashboard/requests/<pk>/approve/` | Teacher | Approve a device |
| `/dashboard/requests/<pk>/reject/` | Teacher | Reject a device |
| `/dashboard/blocks/` | Teacher | Blocked devices |
| `/dashboard/blocks/<pk>/unblock/` | Teacher | Unblock a device |
| `/dashboard/security-events/` | Teacher | Security event log |
| `/enroll/` | Student | Device enrollment |
| `/enroll/status/` | Student | Enrollment status check |
| `/classes/` | Teacher | Class list |
| `/classes/new/` | Teacher | Create a class |
| `/classes/<room_id>/` | Teacher | Class detail / live roster |
| `/classes/<room_id>/start/` | Teacher | Start a class |
| `/classes/<room_id>/stop/` | Teacher | Stop a class |
| `/classes/<room_id>/attendance/` | Teacher | Attendance records |
| `/classes/<room_id>/joined/<pk>/kick/` | Teacher | Kick a student |
| `/classes/<room_id>/joined/<pk>/block/` | Teacher | Block a student device |
| `/class/<room_id>/` | Student | Join/watch a class |
| `/class/<room_id>/leave/` | Student | Leave a class |
| `/broadcast/<room_id>/teach/` | Teacher | Screen share UI |
| `/admin-panel/` | Admin (localhost only) | Register teacher devices, manage lab IPs |
| `/admin/` | Admin (localhost only) | Django stock admin (break-glass) |

## Multi-device testing (Cloudflare Tunnel + TURN)

The normal deployment is LAN-only. To test from a device on a different
network — server on home wifi, phone on cellular — put a Cloudflare quick
tunnel in front of Caddy and give browsers a TURN relay for the media.

Signaling and control need nothing special: Caddy already proxies `/livekit`
and the browser derives the WebSocket URL from the request's `Host` header.
Media is the hard part — LiveKit advertises the LAN `rtc.node_ip` for the UDP
stream, and a Cloudflare tunnel carries only HTTP/WS/TCP, not arbitrary UDP.
Off-LAN clients therefore need a TURN relay.

### 1. Create a Cloudflare TURN key (one-time)

1. Create a free Cloudflare account.
2. Go to <https://dash.cloudflare.com/?to=/:account/calls>.
3. Create a TURN key.
4. Put its ID and API token in `.env`:

   ```bash
   CLOUDFLARE_TURN_KEY_ID=your-key-id
   CLOUDFLARE_TURN_API_TOKEN=your-api-token
   ```

5. Restart the server so the new settings load.

If those two variables are empty, the backend returns no extra ICE servers and
everything behaves exactly as before — LAN-only is unaffected.

### 2. Start the tunnel

```bash
./labcast tunnel
```

This starts `cloudflared`, prints a public URL like
`https://abc123.trycloudflare.com`, writes that origin into
`CSRF_TRUSTED_ORIGINS` in `.env`, and restarts Django so the setting loads.
Open the printed teacher/student links on any device, on any network — phone on
cellular, laptop on another wifi, all joining the one server you launched.

Stop it with `./labcast tunnel-stop` (or `Ctrl+C`). Run it again for a fresh
URL; the command rewrites `.env` each time, so you never hand-edit it.

For a stable hostname instead of a random quick-tunnel URL, create a named
tunnel in the Cloudflare dashboard and pass its token:

```bash
TUNNEL_TOKEN=<your-token> ./labcast tunnel
```

`cloudflared` is pointed at `http://localhost:8080` — Caddy's tunnel listener,
published to the host's loopback only. That listener is the one place
`X-Forwarded-*` headers are believed, so `cloudflared`'s
`X-Forwarded-Proto: https` reaches Django intact and `SECURE_SSL_REDIRECT`
doesn't bounce the tunnel back to plain HTTP. The LAN-facing ports (80/443)
trust no proxy headers at all. Override the port with
`TUNNEL_PORT=<n> ./labcast tunnel` if you moved it.

`./scripts/tunnel.sh` remains available as the raw, unwrapped wrapper around
`cloudflared` if you want to manage the `.env` step yourself.

### 3. Allow the tunnel origin (automatic)

`./labcast tunnel` does this for you. If you started `cloudflared` manually,
add the tunnel URL to `.env` and restart:

```bash
CSRF_TRUSTED_ORIGINS=https://abc123.trycloudflare.com
```

There is no wildcard for `*.trycloudflare.com` — add each URL you get.

### 4. Open it on your devices

- Teacher: `https://abc123.trycloudflare.com/accounts/login/`
- Student: `https://abc123.trycloudflare.com/join/`

### What to check

- DevTools → Network → WS: a `wss://<tunnel-host>/livekit` connection opens.
- ICE candidates include a `relay` candidate when TURN is in use.
- With the TURN variables removed, signaling still works but video may fail if
  NAT blocks the direct UDP path — that confirms TURN is doing its job.

## Development

### Run checks before every commit

```bash
./check-before-commit
```

Runs ruff, pyright, mypy, and pytest in order. All four must pass.

### Tests

```bash
cd backend
uv run pytest
```

### Add a dependency

```bash
cd backend
uv add <package>
```

### Migrations

Applied automatically on container start. To create new ones:

```bash
docker compose exec django uv run manage.py makemigrations
```

### Key settings

- **Python:** 3.13+, managed with `uv`
- **Django:** 6.1, SQLite WAL mode
- **LiveKit:** WebRTC SFU, token-based room access
- **PATs:** 256-bit CSPRNG, stored SHA-256 hashed, IP-bound, yearly expiry

## Project layout

```
labcast/
├── backend/
│   ├── config/         — Django settings, URLs, WSGI
│   ├── accounts/       — User model, auth, dashboard
│   ├── devices/        — Device enrollment, PATs, admin panel
│   ├── classes/        — Class CRUD, join/leave, kick/block
│   ├── attendance/     — Join/leave events, duration records
│   ├── security/       — Block records, security events
│   ├── broadcast/      — LiveKit token generation, teacher view
│   ├── templates/      — HTML templates
│   ├── static/         — CSS, JS (vendored), fonts
│   └── Dockerfile
├── caddy/Caddyfile
├── livekit/config/livekit.yaml
├── docker-compose.yml
├── scripts/            — Download helpers (LiveKit client, icons)
├── data/               — SQLite database (local SSD only)
├── master_plan.md      — Full architecture and governance
└── master_tasks.md     — Live roadmap
```

## Security model

Authorization is layered: **Network → IP → PAT → teacher approval → class
auth → LiveKit token → WebRTC**. Each layer is enforced independently.

- PATs are hashed (SHA-256) at rest, never in plaintext — a DB leak yields no
  usable tokens.
- Teacher PAT + Django login required to publish. Neither alone is sufficient.
- Admin plane is socket-bound to localhost — the kernel rejects LAN connections
  before any application code runs.
- Blocked devices have their PAT revoked and all `PENDING` access requests
  closed.
- Security events are logged for: device blocked, device unblocked, PAT IP
  mismatch.

## License

MIT. See [LICENSE](LICENSE).
