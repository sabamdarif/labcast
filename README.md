# LabCast

A browser-only classroom screen-broadcasting system for a college LAN. A teacher
shares a screen/window/tab, and 100 to 250 student browsers watch it live via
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
- Either **Docker + Docker Compose** (default) or nothing but `uv` for the
  native run mode, see [Running without Docker](#running-without-docker)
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

| Variable                                 | What to set                                                                                       |
| ---------------------------------------- | ------------------------------------------------------------------------------------------------- |
| `SECRET_KEY`                             | `python3 -c "import secrets; print(secrets.token_urlsafe(64))"`                                   |
| `ALLOWED_HOSTS`                          | Add your server's LAN IP, e.g. `192.168.1.100,localhost,127.0.0.1`                                |
| `LIVEKIT_API_KEY` / `LIVEKIT_API_SECRET` | Replace `devkey`/`devsecret` with strong random values (must match `livekit/config/livekit.yaml`) |
| `LIVEKIT_URL`                            | `ws://livekit:7880` (container-to-container, leave as-is)                                         |
| `CADDY_EMAIL`                            | Your email for Let's Encrypt (only matters if you enable HTTPS later)                             |

**LiveKit node IP: two places, kept in sync by the script.** LiveKit does
**not** expand environment variables inside `livekit/config/livekit.yaml`,
so `node_ip: ${LIVEKIT_NODE_IP}` would be rejected as an invalid IP and the
container crash-loops, so the literal there must also be mirrored in `.env`'s
`LIVEKIT_NODE_IP`. You don't maintain that by hand: `./labcast check` (which
`up` runs on every start) detects this machine's address, rewrites both
files, and recreates the livekit container if it was running. So instead of
the old "edit two files whenever DHCP moves the lease" ritual:

```bash
./labcast up          # detects and syncs automatically
```

Overrides:

- `NODE_IP=<ip> ./labcast up`: force a specific address once.
- On a **public host**, set `LIVEKIT_NODE_IP=<public-ip>` in `.env`: a
  public declaration is honoured and never replaced by the machine's
  private interface address.

### 2. Download the LiveKit browser client

The LAN has no internet during class, so the JS SDK is vendored.

```bash
cd backend
uv run python ../scripts/helpers/download_livekit_client.py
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
./labcast add-teacher --username saba --password 1234
```

That is the only way teacher accounts are created; there is no admin panel.

The server is now running. Three services:

| Service | Port            | Purpose                          |
| ------- | --------------- | -------------------------------- |
| Caddy   | 80 (LAN)        | Reverse proxy, HTTPS termination |
| Django  | 8000 (internal) | Control plane                    |
| LiveKit | 7880-7883       | WebRTC media                     |

## Makefile commands

The `Makefile` wraps Docker Compose with pre-flight checks, self-signed TLS,
hostname registration, and a URL cheat sheet. Run these from the repo root.

### Recommended sequence

```bash
make up        # typical start: checks, cert, hosts, launch, URLs, logs
make down      # stop the server (containers removed, data volume kept)
make restart   # down then up, for config/.env changes
make logs      # follow live logs while the server runs
make check     # re-run the pre-flight checks anytime
make urls      # re-print the accessible URLs whenever you need them
```

| Command           | What it does                                                                                                                                                                                           |
| ----------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `make up`         | Runs everything needed for a first start: **check → cert → hosts → start → URLs → live logs**. Press `Ctrl+C` to stop viewing logs; services keep running.                                             |
| `make check`      | Pre-flight: Docker installed & running, Compose available, ports free, `.env` present with a real `SECRET_KEY`, LiveKit JS bundle downloaded, config files exist. Exits non-zero if anything is wrong. |
| `make cert`       | Generates a 10-year self-signed TLS certificate into `certs/` (git-ignored) if missing. **Idempotent**: does nothing if the cert already exists. Use `make cert-force` to regenerate.                 |
| `make cert-force` | Removes the existing cert and regenerates it. Needed after changing the `DOMAIN` variable.                                                                                                             |
| `make hosts`      | Adds `127.0.0.1 <DOMAIN>` to `/etc/hosts` so the hostname resolves locally. Needs passwordless `sudo`; otherwise it prints the line to add manually.                                                   |
| `make urls`       | Prints every URL you can reach: HTTP/HTTPS, IP-based and domain-based, LiveKit dashboard.                                                                                                              |
| `make down`       | Stops and removes containers. The `data` volume (SQLite DB) is **kept**.                                                                                                                               |
| `make restart`    | `down` then `up`, use after editing `.env` or `docker-compose.yml`. `caddy/Caddyfile` and `livekit/config/livekit.yaml` are handled by `up` itself (see below).                                       |
| `make logs`       | `docker compose logs -f`: live output of all three services.                                                                                                                                          |

The hostname is configurable:

```bash
make DOMAIN=myclass.bcrec.com up
```

Crash recovery is handled by Docker itself: every service runs with
`restart: unless-stopped`, so a crashed container comes back automatically
(and the Django container's health check gates it). No manual babysitting.

### Editing mounted config files

`caddy/Caddyfile` and `livekit/config/livekit.yaml` are single-file bind mounts,
and Docker pins a bind mount to the file's **inode**. Editors that save by
writing a temp file and renaming it leave a new inode on the host while the
container keeps reading the old one, so the edit appears to do nothing, even
after `caddy reload`. `./labcast up` / `./labcast check` compare the host and
container inodes and recreate the affected service when they differ, so just
edit the file and re-run `./labcast up`.

### First start gotcha

Services report healthy only after their health checks pass (~30-60 s). If
`make up` reports a service stuck unhealthy, check its logs:

```bash
docker compose logs <service>
```

The two historical culprits on a fresh install: LiveKit API key/secret must be
set in both `.env` **and** `livekit/config/livekit.yaml` (same key name, and
the key format is `devkey: devsecret` with a space after the colon), and the
LiveKit browser client must have been downloaded (`scripts/helpers/download_livekit_client.py`).

## Running without Docker

`NO_DOCKER=1` runs Caddy, LiveKit, and Django as ordinary processes on this
machine. You do not need to install anything first: `up` checks for each
dependency and installs what is missing after asking.

```bash
NO_DOCKER=1 ./labcast up
```

What it looks for, and what it does when a tool is absent:

| Dependency       | Used for                                  | If missing                                                                   |
| ---------------- | ----------------------------------------- | ---------------------------------------------------------------------------- |
| `uv`             | installs the Python deps from `uv.lock`   | installs via the standalone installer, then the OS package manager           |
| `caddy`          | TLS + proxies `/livekit` to LiveKit       | OS package manager, else downloads the official release into `.labcast/bin/` |
| `livekit-server` | screen-share media + signaling            | downloads the pinned release into `.labcast/bin/`                            |
| `certutil`       | trusting the self-signed cert in browsers | OS package manager; otherwise import `labcast.crt` by hand (optional)        |

Every check is idempotent: a tool already on `PATH`, or already vendored in
`.labcast/bin/`, is used as-is and nothing is re-downloaded. A vendored
`livekit-server` is version-pinned, so an older copy is replaced.

Answers to the prompts can be pre-granted for unattended setup:

```bash
NO_DOCKER=1 ASSUME_YES=1 ./labcast up
```

**Ports.** Binding `:80`/`:443` needs root, so the native run uses ports above 1024. Override any of them:

| What            | Default | Variable            |
| --------------- | ------- | ------------------- |
| HTTP            | 8080    | `HOST_HTTP_PORT`    |
| HTTPS           | 8443    | `HOST_HTTPS_PORT`   |
| Tunnel listener | 8081    | `HOST_TUNNEL_PORT`  |
| Django          | 8000    | `HOST_DJANGO_PORT`  |
| LiveKit         | 7880    | `HOST_LIVEKIT_PORT` |

```bash
NO_DOCKER=1 HOST_HTTP_PORT=9000 ./labcast up
```

**Native layout.** Everything the run generates lives in `.labcast/`
(gitignored): vendored binaries in `bin/`, its own Python venv in `venv/`, pid
files in `run/`, and logs in `log/`. The venv is deliberately separate from
`backend/.venv`: Docker populates that one as root, so sharing it would break
whichever mode ran second. `./labcast logs` tails the native logs;
`Ctrl+C` stops everything.

**The database is not shared with Docker.** Docker keeps SQLite on the `data`
volume at `/data/labcast.db`; the native run uses `backend/data/labcast.db`.
Two SQLite writers on one file corrupt it, so each mode has its own. To move
data across, copy the file while the other mode is stopped.

**`SECURE_SSL_REDIRECT` / `SECURE_COOKIES`** are honoured from `.env` in both
modes. They already default to `False` in `.env.example`, which is what keeps
the plain-http port usable; set them to `True` when the site is only reachable
over HTTPS.

## First-time configuration

Create teacher accounts from the server:

```bash
./labcast add-teacher --username saba --password 1234
```

Each teacher then signs in at `/accounts/login/`, creates a batch (their cohort,
e.g. `2025-29`), and uploads that batch's student list as a CSV of two columns:

```csv
roll,name
21CS014,Saba Khan
21CS022,Ali Raza
```

A header row is optional. Rows missing a roll or name are skipped and reported,
and re-uploading a corrected file updates names without creating duplicates.

## Usage

### Teacher flow

1. **Log in** at `http://<server-ip>/accounts/login/` (teacher tab).
2. **Create a batch** at `http://<server-ip>/dashboard/batches/`, one per cohort,
   with its student list uploaded once.
3. **Create a class** from the batch page. Each class gets a fresh 6-digit code.
4. **Start the class** to broadcast and manage at `/classes/<code>/`. The page
   prompts for screen-sharing permission, displays projector details, and shows
   the live roster with kick and ban controls. Only the teacher publishes.
5. **Stop the class**. Afterwards the class page shows who attended, on what
   date, and who was absent.

### Student flow

1. **Open** `http://<server-ip>/` and enter the class code plus your roll number.
2. The roll must be on that batch's roster. The name is read from the roster,
   so students never type their own identity, so it cannot be faked.
3. **Watch**: the browser connects to the LiveKit room and shows the teacher's
   screen.
4. **Leave** with the "Leave class" button.

A roll that is not on the roster is refused, and a teacher can ban a roll from
a batch to keep it out.

### Attendance

Open any past class from its batch. The teacher sees every student on the
roster marked present or absent, the class date, and the present/total count.

## Route reference

| Path                                | Who     | What                                             |
| ----------------------------------- | ------- | ------------------------------------------------ |
| `/health/`                          | Any     | Health check → `{"status":"ok"}`                 |
| `/accounts/login/`                  | Anyone  | Unified portal: student code+roll, teacher login |
| `/accounts/logout/`                 | Teacher | Logout                                           |
| `/dashboard/`                       | Teacher | Batches, live class, class history               |
| `/dashboard/batches/`               | Teacher | Batch list; create batch + upload roster CSV     |
| `/dashboard/batches/<pk>/`          | Teacher | Batch roster, classes, bans; create a class      |
| `/dashboard/batches/<pk>/roster/`   | Teacher | Upload/replace the roster CSV                    |
| `/dashboard/batches/<pk>/ban/`      | Teacher | Ban a roll number                                |
| `/classes/<code>/`                  | Teacher | Unified class broadcast, live roster, attendance |
| `/classes/<code>/start/`            | Teacher | Start a class                                    |
| `/classes/<code>/stop/`             | Teacher | Stop a class                                     |
| `/classes/<code>/roster/`           | Teacher | Live roster (JSON)                               |
| `/classes/<code>/joined/<pk>/kick/` | Teacher | Remove a student                                 |
| `/classes/<code>/joined/<pk>/ban/`  | Teacher | Ban and remove a student                         |
| `/broadcast/<code>/teach/`          | Teacher | Screen share redirect (to `/classes/<code>/`)    |
| `/<code>/`                          | Student | Join/watch a class                               |
| `/join/`                            | Student | Enter class code + roll number                   |
| `/class/<code>/leave/`              | Student | Leave a class                                    |

## Multi-device testing (Cloudflare Tunnel + TURN)

The normal deployment is LAN-only. To test from a device on a different
network (server on home wifi, phone on cellular), put a Cloudflare quick
tunnel in front of Caddy and give browsers a TURN relay for the media.

Signaling and control need nothing special: Caddy already proxies `/livekit`
and the browser derives the WebSocket URL from the request's `Host` header.
Media is the hard part: LiveKit advertises the LAN `rtc.node_ip` for the UDP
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
everything behaves exactly as before; LAN-only is unaffected.

### 2. Start the tunnel

```bash
./labcast tunnel
```

This starts `cloudflared`, prints a public URL like
`https://abc123.trycloudflare.com`, writes that origin into
`CSRF_TRUSTED_ORIGINS` in `.env`, and restarts Django so the setting loads.
Open the printed teacher/student links on any device, on any network (phone on
cellular, laptop on another wifi, all joining the one server you launched).

Stop it with `./labcast tunnel-stop` (or `Ctrl+C`). Run it again for a fresh
URL; the command rewrites `.env` each time, so you never hand-edit it.

For a stable hostname instead of a random quick-tunnel URL, create a named
tunnel in the Cloudflare dashboard and pass its token:

```bash
TUNNEL_TOKEN=<your-token> ./labcast tunnel
```

`cloudflared` is pointed at `http://localhost:8080`, Caddy's tunnel listener,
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

There is no wildcard for `*.trycloudflare.com`; add each URL you get.

### 4. Open it on your devices

- Teacher: `https://abc123.trycloudflare.com/accounts/login/`
- Student: `https://abc123.trycloudflare.com/join/`

### What to check

- DevTools → Network → WS: a `wss://<tunnel-host>/livekit` connection opens.
- ICE candidates include a `relay` candidate when TURN is in use.
- With the TURN variables removed, signaling still works but video may fail if
  NAT blocks the direct UDP path; that confirms TURN is doing its job.

## Development

### Run checks before every commit

```bash
./check-before-commit.py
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
- **Identity:** Django sessions for teachers and students; no device tokens

## Project layout

```
labcast/
├── backend/
│   ├── config/         : Django settings, URLs, WSGI
│   ├── accounts/       : User model, auth, dashboard
│   ├── classes/        : Batches, rosters, class CRUD, join/leave
│   ├── attendance/     : Join/leave events, duration records
│   ├── security/       : Roll-number bans, security events
│   ├── broadcast/      : LiveKit token generation, teacher view
│   ├── templates/      : HTML templates
│   ├── static/         : CSS, JS (vendored), fonts
│   └── Dockerfile
├── caddy/Caddyfile
├── livekit/config/livekit.yaml
├── docker-compose.yml
├── scripts/            : Download helpers (LiveKit client, icons)
├── data/               : SQLite database (local SSD only)
└── labcast             : Management script (check, start, tunnel, accounts)
```

## Security model

Authorization: **teacher login → class membership → LiveKit token → WebRTC**.

- Students are identified by a Django session plus a roll number that must
  exist on the class's batch roster. The display name is read from the roster,
  so a student cannot claim someone else's identity.
- Publishing requires a teacher login and `is_teacher`. There is no separate
  device credential.
- Bans are per-batch and keyed on roll number, so one cohort's ban cannot
  affect another teacher's batch.
- Security events are logged for bans and unbans.

## License

MIT. See [LICENSE](LICENSE).
