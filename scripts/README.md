<!--
SPDX-License-Identifier: MIT
SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
Refresh assets for offline classrooms.
-->

# Refresh offline assets

From the repository root, run `./scripts/update-assets.sh --no-commit` with
internet access to update the vendored browser assets. The helpers resolve
releases at download time. Monaco and Pyodide use the newest stable releases
with the browser files required by the editor and exam worker. Unkernel's
browser SDK and Alpine image come from the same GitHub release and are checked
against its published digests.

## LiveKit client bundle

The LiveKit browser client (`livekit-client.umd.min.js`) is required for teacher screen sharing and student viewing. Since this is a LAN deployment, the file must be downloaded once during setup.

### Download the JS bundle

Run this **once** with internet access before deploying to the classroom:

```bash
cd backend
uv run python ../scripts/helpers/download_livekit_client.py
```

The file is saved to `backend/static/js/livekit-client.umd.min.js` (~1MB) and served by Django.

### Verify the file exists

```bash
ls -lh backend/static/js/livekit-client.umd.min.js
```

If the file is missing at runtime, the teacher and student broadcast pages will fail silently (browser console will show "LivekitClient is not defined").

### Manual download (if script fails)

```bash
curl -o backend/static/js/livekit-client.umd.min.js \
  https://cdn.jsdelivr.net/npm/livekit-client/dist/livekit-client.umd.min.js
```

### Why vendor instead of CDN?

The classroom LAN has no internet access during classes. All assets must be served locally.
