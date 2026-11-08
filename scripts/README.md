# Phase 8 Setup: LiveKit Client JS

The LiveKit browser client (`livekit-client.umd.min.js`) is required for teacher screen sharing and student viewing. Since this is a LAN deployment, the file must be downloaded once during setup.

## Download the JS bundle

Run this **once** with internet access before deploying to the classroom:

```bash
cd backend
uv run python ../scripts/helpers/download_livekit_client.py
```

The file is saved to `backend/static/js/livekit-client.umd.min.js` (~1MB) and served by Django.

## Verify the file exists

```bash
ls -lh backend/static/js/livekit-client.umd.min.js
```

If the file is missing at runtime, the teacher and student broadcast pages will fail silently (browser console will show "LivekitClient is not defined").

## Manual download (if script fails)

```bash
curl -o backend/static/js/livekit-client.umd.min.js \
  https://cdn.jsdelivr.net/npm/livekit-client/dist/livekit-client.umd.min.js
```

## Why vendor instead of CDN?

The classroom LAN has no internet access during classes. All assets must be served locally.
