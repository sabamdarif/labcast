// SPDX-FileCopyrightText: 2026 DEV_Faizan <238895052+faizanfatmi@users.noreply.github.com>
// Student subscribe-only viewer for LabCast.
// Connects to the LiveKit room and renders the teacher's screen track.
// LIVEKIT_URL and LIVEKIT_TOKEN are injected by the Django template.

/* global LIVEKIT_URL, LIVEKIT_TOKEN, LivekitClient */

const { Room, RoomEvent, Track } = LivekitClient;

async function connectViewer() {
  const statusEl = document.getElementById("status");
  const container = document.getElementById("video-container");

  statusEl.textContent = "Connecting…";

  const room = new Room();

  room.on(RoomEvent.TrackSubscribed, (track, _pub, _participant) => {
    if (track.kind !== Track.Kind.Video) return;
    // Replace placeholder with the live video element
    const el = track.attach();
    el.style.width = "100%";
    el.style.display = "block";
    el.setAttribute("playsinline", "");
    container.innerHTML = "";
    container.appendChild(el);
    statusEl.textContent = "Watching";
  });

  room.on(RoomEvent.TrackUnsubscribed, (track) => {
    track.detach();
    if (track.kind === Track.Kind.Video) {
      container.innerHTML =
        '<p style="color:#aaa;padding:1em">Broadcast paused or ended.</p>';
      statusEl.textContent = "Waiting for broadcast…";
    }
  });

  room.on(RoomEvent.Disconnected, () => {
    statusEl.textContent = "Disconnected — refresh to reconnect.";
  });

  // Reconnection is handled automatically by the LiveKit client SDK.
  // On a successful reconnect the TrackSubscribed events re-fire.
  room.on(RoomEvent.Reconnecting, () => {
    statusEl.textContent = "Reconnecting…";
  });
  room.on(RoomEvent.Reconnected, () => {
    statusEl.textContent = "Watching";
  });

  try {
    await room.connect(LIVEKIT_URL, LIVEKIT_TOKEN);
    statusEl.textContent = "Connected — waiting for broadcast…";
  } catch (err) {
    statusEl.textContent = "Connection failed: " + err.message;
  }
}

document.addEventListener("DOMContentLoaded", connectViewer);
