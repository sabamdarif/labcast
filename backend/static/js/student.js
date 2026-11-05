// SPDX-FileCopyrightText: 2026 DEV_Faizan <238895052+faizanfatmi@users.noreply.github.com>
// SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
// Student subscribe-only viewer for LabCast.
// Polls class status, auto-refreshes on state change, traps back navigation.
// LIVEKIT_URL, LIVEKIT_TOKEN, ROOM_ID, STATUS_URL injected by Django template.

/* global LIVEKIT_URL, LIVEKIT_TOKEN, ROOM_ID, STATUS_URL, TURN_ICE_SERVERS, LivekitClient */

const { Room, RoomEvent, Track } = LivekitClient;

// ---------------------------------------------------------------------------
// No-back trap: student cannot navigate back until class ends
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
// Status polling: reload when class state changes
// ---------------------------------------------------------------------------
if (STATUS_URL) {
  setInterval(async () => {
    try {
      const r = await fetch(STATUS_URL);
      const d = await r.json();
      if (d.status === "ENDED") location.reload();
      if (typeof window.onClassStatusUpdate === "function") {
        window.onClassStatusUpdate(d);
      }
    } catch (_) {}
  }, 3000);
}

function attachVideoControls(container, videoEl) {
  const existing = container.querySelector(".video-controls");
  if (existing) existing.remove();

  const controls = document.createElement("div");
  controls.className = "video-controls";

  const fsEnterIcon = '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M8 3H5a2 2 0 0 0-2 2v3m18 0V5a2 2 0 0 0-2-2h-3m0 18h3a2 2 0 0 0 2-2v-3M3 16v3a2 2 0 0 0 2 2h3"></path></svg>';
  const fsExitIcon = '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M8 3v3a2 2 0 0 1-2 2H3m18 0h-3a2 2 0 0 1-2-2V3m0 18v-3a2 2 0 0 1 2-2h3M3 16h3a2 2 0 0 1 2 2v3"></path></svg>';
  const pipIcon = '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="4" width="20" height="16" rx="2"></rect><rect x="12" y="11" width="8" height="7" rx="1" fill="currentColor" fill-opacity="0.3"></rect></svg>';

  const pipSupported = "pictureInPictureEnabled" in document || "requestPictureInPicture" in videoEl;
  if (pipSupported) {
    const pipBtn = document.createElement("button");
    pipBtn.type = "button";
    pipBtn.className = "video-control-btn";
    pipBtn.title = "Picture-in-Picture";
    pipBtn.setAttribute("aria-label", "Picture-in-Picture");
    pipBtn.innerHTML = pipIcon;
    pipBtn.addEventListener("click", async (e) => {
      e.stopPropagation();
      try {
        if (document.pictureInPictureElement) {
          await document.exitPictureInPicture();
        } else if (videoEl.requestPictureInPicture) {
          await videoEl.requestPictureInPicture();
        }
      } catch (_) {}
    });
    controls.appendChild(pipBtn);
  }

  const fsBtn = document.createElement("button");
  fsBtn.type = "button";
  fsBtn.className = "video-control-btn";
  fsBtn.title = "Fullscreen";
  fsBtn.setAttribute("aria-label", "Fullscreen");
  fsBtn.innerHTML = fsEnterIcon;

  function updateFsIcon() {
    const isFs = document.fullscreenElement === container || document.fullscreenElement === videoEl;
    fsBtn.innerHTML = isFs ? fsExitIcon : fsEnterIcon;
    fsBtn.title = isFs ? "Exit Fullscreen" : "Fullscreen";
    fsBtn.setAttribute("aria-label", isFs ? "Exit Fullscreen" : "Fullscreen");
  }

  function toggleFullscreen() {
    if (!document.fullscreenElement) {
      const target = container.requestFullscreen ? container : videoEl;
      if (target.requestFullscreen) {
        target.requestFullscreen().catch(() => {});
      } else if (videoEl.webkitEnterFullscreen) {
        videoEl.webkitEnterFullscreen();
      }
    } else {
      if (document.exitFullscreen) {
        document.exitFullscreen().catch(() => {});
      }
    }
  }

  fsBtn.addEventListener("click", (e) => {
    e.stopPropagation();
    toggleFullscreen();
  });

  videoEl.addEventListener("dblclick", () => {
    toggleFullscreen();
  });

  document.addEventListener("fullscreenchange", updateFsIcon);

  controls.appendChild(fsBtn);
  container.appendChild(controls);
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
    el.style.height = "100%";
    el.style.objectFit = "contain";
    el.style.display = "block";
    el.muted = true;
    el.setAttribute("playsinline", "");
    el.addEventListener("pause", () => {
      el.play().catch(() => {});
    });
    if ("mediaSession" in navigator) {
      try {
        navigator.mediaSession.setActionHandler("pause", null);
        navigator.mediaSession.setActionHandler("play", () => {
          el.play().catch(() => {});
        });
      } catch (_) {}
    }
    if (container) {
      container.innerHTML = "";
      container.appendChild(el);
      attachVideoControls(container, el);
    }
    if (statusEl) statusEl.textContent = "Watching";
  });

  room.on(RoomEvent.DataReceived, (payload) => {
    try {
      const str = new TextDecoder().decode(payload);
      const data = JSON.parse(str);
      if (data.type === "QUESTION_PUBLISHED" && typeof window.onLiveQuestionPublished === "function") {
        window.onLiveQuestionPublished(data.question);
      } else if (data.type === "QUESTION_WITHDRAWN" && typeof window.onLiveQuestionWithdrawn === "function") {
        window.onLiveQuestionWithdrawn(data.question_id);
      }
    } catch (err) {
      console.warn("LiveKit data received error:", err);
    }
  });

  window.getLiveVideoElement = () => (container ? container.querySelector("video") : null);

  room.on(RoomEvent.TrackUnsubscribed, (track) => {
    track.detach();
    if (track.kind === Track.Kind.Video && container) {
      container.innerHTML = "<p>Broadcast paused or ended.</p>";
    }
    if (statusEl) statusEl.textContent = "";
  });

  room.on(RoomEvent.Disconnected, () => {
    if (statusEl) statusEl.textContent = "Disconnected (refresh to reconnect).";
    if (container) container.innerHTML = "<p>Disconnected (refresh to reconnect).</p>";
  });

  room.on(RoomEvent.Reconnecting, () => {
    if (statusEl) statusEl.textContent = "Reconnecting…";
  });
  room.on(RoomEvent.Reconnected, () => {
    if (statusEl) statusEl.textContent = "Watching";
  });

  try {
    await room.connect(LIVEKIT_URL, LIVEKIT_TOKEN);
    if (statusEl) statusEl.textContent = "Connected";
  } catch (err) {
    if (statusEl) statusEl.textContent = "Connection failed: " + err.message;
    if (container) container.innerHTML = "<p>Connection failed: " + err.message + "</p>";
  }
}

document.addEventListener("DOMContentLoaded", connectViewer);