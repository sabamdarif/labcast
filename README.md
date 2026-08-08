# LabCast

A website-only classroom screen-broadcasting system for a college LAN. A teacher shares a screen/window/tab, and 100–250 student browsers watch it live over the LAN via LiveKit, with Django as the control plane and Caddy as the HTTPS entry point.

## Quick Start

### Prerequisites

- Docker + Docker Compose
- Linux server with 1 Gbps wired Ethernet

### Setup

```bash
git clone <your-repo-url>
cd labcast
cp .env.example .env
# Edit .env with your secrets and server IP
```

### Run

```bash
docker-compose up -d
```

Services:
- **Caddy** (HTTPS reverse proxy): https://localhost/
- **Django** (control plane): http://localhost:8000 (internal)
- **LiveKit** (media server): ws://localhost:7880 (internal)

### Health Check

```bash
curl -s https://localhost/health/
```

Expected response: `{"status": "ok", "version": "v1"}`

## Documentation

- `MASTER_PLAN.md` — Project overview and governance
- `master_tasks.md` — Live roadmap
- `docs/ARCHITECTURE.md` — Full technical specification
- `docs/SECURITY.md` — Security model (Phase 10)
- `docs/DEPLOYMENT.md` — Production deployment (Phase 13)

## Development

Per `AGENTS.md` (when created): YAGNI, native-first, signed commits, SPDX headers.

Phase 2 foundation is complete. Next: Phase 3 (Django models: Teacher, Student, Device, Class).

## License

Not yet chosen. See `MASTER_PLAN.md` §6.
