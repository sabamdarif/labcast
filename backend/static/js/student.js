// SPDX-FileCopyrightText: 2026 DEV_Faizan <238895052+faizanfatmi@users.noreply.github.com>
// Student subscribe-only viewer for LabCast.
// Polls class status, auto-refreshes on state change, traps back navigation.
// LIVEKIT_URL, LIVEKIT_TOKEN, ROOM_ID, STATUS_URL injected by Django template.

/* global LIVEKIT_URL, LIVEKIT_TOKEN, ROOM_ID, STATUS_URL, TURN_ICE_SERVERS, LivekitClient */

const { Room, RoomEvent, Track } = LivekitClient;

// ---------------------------------------------------------------------------
// No-back trap — student can't navigate back until class ends
// ---------------------------------------------------------------------------
(function trapBack() {
  history.pushState(null, null, location.href);
  window.addEventListener("popstate", () => {
    history.pushState(null, null, location.href);
  });
  window.addEventListener("beforeunload", (e) => {
    e.preventDefault();
    e.returnValue = "";
  });
})();

// ---------------------------------------------------------------------------
// Status polling — reload when class state changes
// ---------------------------------------------------------------------------
if (STATUS_URL) {
  setInterval(async () => {
    try {
      const r = await fetch(STATUS_URL);
      const d = await r.json();
      if (d.status === "ENDED") location.reload();
    } catch (_) {}
  }, 3000);
}

// ---------------------------------------------------------------------------
// LiveKit viewer
// ---------------------------------------------------------------------------
async function connectViewer() {
  const statusEl = document.getElementById("status");
  const container = document.getElementById("video-container");

  if (statusEl) statusEl.textContent = "Connecting…";

  // Cloudflare TURN servers (if configured) let off-LAN viewers relay media.
  // Only pass rtcConfig when there is actually something to add: handing the SDK
  // an explicit iceServers list replaces its built-in defaults rather than
  // extending them, which would strip STUN from a LAN-only deployment.
  const turnServers = TURN_ICE_SERVERS || [];
  const room = new Room(
    turnServers.length ? { rtcConfig: { iceServers: turnServers } } : {}
  );

  room.on(RoomEvent.TrackSubscribed, (track, _pub, _participant) => {
    if (track.kind !== Track.Kind.Video) return;
    const el = track.attach();
    el.style.width = "100%";
    el.style.display = "block";
    el.setAttribute("playsinline", "");
    if (container) {
      container.innerHTML = "";
      container.appendChild(el);
    }
    if (statusEl) statusEl.textContent = "Watching";
  });

  room.on(RoomEvent.TrackUnsubscribed, (track) => {
    track.detach();
    if (track.kind === Track.Kind.Video && container) {
      container.innerHTML = "<p>Broadcast paused or ended.</p>";
    }
    if (statusEl) statusEl.textContent = "Waiting for broadcast…";
  });

  room.on(RoomEvent.Disconnected, () => {
    if (statusEl) statusEl.textContent = "Disconnected — refresh to reconnect.";
  });

  room.on(RoomEvent.Reconnecting, () => {
    if (statusEl) statusEl.textContent = "Reconnecting…";
  });
  room.on(RoomEvent.Reconnected, () => {
    if (statusEl) statusEl.textContent = "Watching";
  });

  try {
    await room.connect(LIVEKIT_URL, LIVEKIT_TOKEN);
    if (statusEl) statusEl.textContent = "Connected — waiting for broadcast…";
  } catch (err) {
    if (statusEl) statusEl.textContent = "Connection failed: " + err.message;
  }
}

document.addEventListener("DOMContentLoaded", connectViewer);