# Phase 8 Implementation Summary

## Overview
LiveKit integration complete. Teacher can publish screen, students subscribe (enforced by token grants). All 18 Phase 8 tests pass, 131 total tests green.

## What was implemented

### 1. LiveKit Server Configuration
- **`livekit/config/livekit.yaml`** — server config with keys matching .env
- Keys set via `LIVEKIT_KEYS` env var in docker-compose (single source of truth)

### 2. Token Generation (`broadcast/token.py`)
- `teacher_token()` — can_publish=True, can_subscribe=True
- `student_token()` — can_publish=False, can_subscribe=True (R5 enforced at grant level)
- `browser_livekit_url()` — derives WebSocket URL from request host or `LIVEKIT_PUBLIC_URL`

### 3. Teacher Publishing (`broadcast/views.py`)
- `TeacherBroadcastView` — requires `TeacherDeviceRequiredMixin` (PAT + login, R15)
- Only works for ACTIVE classes
- Route: `GET /broadcast/<room_id>/teach/`

### 4. Student Subscription
- `ClassJoinView` updated — "joined" state passes `livekit_token` and `livekit_url` to template
- Token uses device identity and student's display name from Attendance record

### 5. Frontend
- **`templates/broadcast/teacher.html`** — teacher screen share page
- **`templates/classes/join.html`** — updated "joined" state with video player
- **`static/js/teacher.js`** — LiveKit publisher (screen capture, viewer count, reconnection)
- **`static/js/student.js`** — LiveKit subscriber (auto-connects, handles reconnection)
- **`scripts/download_livekit_client.py`** — downloads livekit-client JS for offline use

### 6. Settings
- Added `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`, `LIVEKIT_PUBLIC_URL` to settings
- Defaults: devkey/devsecret (must match livekit.yaml)

### 7. Tests (`tests/test_phase8.py`)
- Token format validation (JWT with 3 parts)
- Token grants inspection (can_publish True/False)
- TeacherBroadcastView access control (PAT + login required, rejects student PATs)
- ClassJoinView token injection in "joined" state
- Browser URL derivation (from setting or request host)

## Architecture Decisions (Ponytail)

1. **No explicit room management** — LiveKit creates rooms implicitly on first join, cleans up empty rooms automatically
2. **Browser URL derived from request** — works out of the box in dev, production can set `LIVEKIT_PUBLIC_URL`
3. **Vendored JS** — livekit-client downloaded once for offline LAN use (no CDN at runtime)
4. **8-hour token TTL** — sufficient for classroom sessions, reduces complexity vs. refresh logic
5. **Subscribe-only enforced by grant** — not just UI hiding, students physically cannot publish per R5

## What's NOT done (out of scope for ponytail)

- Room deletion API call when class ends (LiveKit cleans up automatically)
- Server-side room management (creating/listing rooms via REST API)
- Token refresh logic (8-hour TTL is sufficient)
- TURN server config (LAN deployment, no public internet traversal)
- Recording/transcription (explicitly out of scope per R2)

## Setup Requirements

1. **Download livekit-client JS** (once with internet):
   ```bash
   cd backend
   uv run python ../scripts/download_livekit_client.py
   ```

2. **Verify keys match** — `LIVEKIT_API_KEY`/`LIVEKIT_API_SECRET` in .env must match keys in `livekit/config/livekit.yaml` (or use `LIVEKIT_KEYS` env var override)

3. **Set public URL in production** (optional):
   ```bash
   LIVEKIT_PUBLIC_URL=ws://192.168.1.100:7880
   ```

## Testing Status

- ✅ 18 Phase 8 tests pass
- ✅ 131 total tests pass
- ✅ Ruff/Pyright/Mypy clean
- ⏳ Prove 1→1 and 1→10 requires actual classroom hardware

## Next Steps (Phase 9)

- Attendance join/leave event capture
- Session duration calculation
- Teacher attendance view
