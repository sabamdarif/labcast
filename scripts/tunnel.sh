#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
# Start a Cloudflare quick tunnel in front of LabCast for cross-network testing.
# Usage: ./scripts/tunnel.sh
#
# Prints a public https://<random>.trycloudflare.com URL. Add that origin to
# CSRF_TRUSTED_ORIGINS in .env and restart Django before POSTing through it.
#
# Targets Caddy's dedicated tunnel listener (8080), not the LAN-facing port 80.
# That listener is published to the host's loopback only and is the one place
# X-Forwarded-* headers are trusted, which is what lets cloudflared's
# X-Forwarded-Proto: https reach Django instead of being overwritten.

set -euo pipefail

PORT="${TUNNEL_PORT:-8080}"
CADDY_URL="http://localhost:${PORT}"

echo "Starting Cloudflare Tunnel -> ${CADDY_URL}"
echo "Make sure LabCast is running (make up) before sharing the URL."
echo

cloudflared tunnel --url "${CADDY_URL}" --no-autoupdate
