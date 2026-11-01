// SPDX-FileCopyrightText: 2026 DEV_Faizan <238895052+faizanfatmi@users.noreply.github.com>
// SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
// Teacher screen-share publisher + manage modal.
// LIVEKIT_URL, LIVEKIT_TOKEN, ROOM_ID (the class code), CSRF injected by Django.

/* global LIVEKIT_URL, LIVEKIT_TOKEN, ROOM_ID, CSRF, TURN_ICE_SERVERS, LivekitClient */

const { Room, RoomEvent, Track, ScreenSharePresets, createLocalScreenTracks } = LivekitClient;

const statusEl = () => document.getElementById("status");
const statusDot = () => document.getElementById("status-dot");
const viewerEl = () => document.getElementById("viewer-count");
const startBtn = () => document.getElementById("start-btn");
const stopBtn = () => document.getElementById("stop-btn");

function setStatus(text, active) {
  const el = statusEl();
  if (el) el.textContent = text;
  const dot = statusDot();
  if (dot) dot.className = active ? "dot active" : "dot";
}

let _room = null;

async function startBroadcast() {
  const sb = startBtn();
  if (sb) sb.disabled = true;
  setStatus("Connecting…", false);

  // Cloudflare TURN servers (if configured) let off-LAN viewers relay media.
  // Only pass rtcConfig when there is actually something to add: handing the SDK
  // an explicit iceServers list replaces its built-in defaults rather than
  // extending them, which would strip STUN from a LAN-only deployment.
  const turnServers = TURN_ICE_SERVERS || [];
  _room = new Room(
    turnServers.length ? { rtcConfig: { iceServers: turnServers } } : {}
  );

  const updateCount = () => {
    const ve = viewerEl();
    if (ve) ve.textContent = _room.remoteParticipants.size;
  };
  _room.on(RoomEvent.ParticipantConnected, updateCount);
  _room.on(RoomEvent.ParticipantDisconnected, updateCount);

  _room.on(RoomEvent.Disconnected, () => {
    setStatus("Disconnected", false);
    if (sb) sb.disabled = false;
    const stb = stopBtn();
    if (stb) stb.disabled = true;
    hidePreview();
  });

  try {
    await _room.connect(LIVEKIT_URL, LIVEKIT_TOKEN);
  } catch (err) {
    setStatus("Connection failed: " + err.message, false);
    if (sb) sb.disabled = false;
    return;
  }

  let tracks;
  try {
    tracks = await createLocalScreenTracks({
      audio: false,
      resolution: ScreenSharePresets.h1080fps30.resolution,
      contentHint: "motion",
    });
  } catch (err) {
    setStatus("Screen capture cancelled", false);
    await _room.disconnect();
    if (sb) sb.disabled = false;
    return;
  }

  const screenTrack = tracks.find((t) => t.kind === "video");
  if (!screenTrack) {
    setStatus("No video track returned", false);
    await _room.disconnect();
    if (sb) sb.disabled = false;
    return;
  }

  screenTrack.mediaStreamTrack.contentHint = "motion";

  await _room.localParticipant.publishTrack(screenTrack, {
    name: "screen_share",
    source: Track.Source.ScreenShare,
    simulcast: false,
    degradationPreference: "maintain-framerate",
    videoCodec: "vp8",
    screenShareEncoding: {
      maxBitrate: 3_000_000,
      maxFramerate: 30,
    },
  });

  setupPreview(screenTrack);

  setStatus("Broadcasting", true);
  const stb = stopBtn();
  if (stb) stb.disabled = false;

  screenTrack.mediaStreamTrack.onended = stopBroadcast;
}

function setupPreview(screenTrack) {
  const preview = document.getElementById("preview");
  const wrapper = document.getElementById("preview-wrapper");
  if (preview) {
    preview.srcObject = new MediaStream([screenTrack.mediaStreamTrack]);
  }
  if (wrapper) {
    wrapper.style.display = "block";
  }
}

function hidePreview() {
  const pv = document.getElementById("preview");
  if (pv) {
    pv.pause();
    pv.srcObject = null;
    pv.style.display = "none";
  }
  const wrapper = document.getElementById("preview-wrapper");
  if (wrapper) wrapper.style.display = "none";
  const btn = document.getElementById("preview-toggle-btn");
  if (btn) btn.textContent = "Show Preview";
}

function togglePreview() {
  const pv = document.getElementById("preview");
  const btn = document.getElementById("preview-toggle-btn");
  if (!pv) return;
  if (pv.style.display === "none" || !pv.style.display) {
    pv.style.display = "block";
    pv.play().catch(() => {});
    if (btn) btn.textContent = "Hide Preview";
  } else {
    pv.style.display = "none";
    pv.pause();
    if (btn) btn.textContent = "Show Preview";
  }
}
window.togglePreview = togglePreview;

async function stopBroadcast() {
  const stb = stopBtn();
  if (stb) stb.disabled = true;
  if (_room) {
    await _room.disconnect();
    _room = null;
  }
  hidePreview();
  setStatus("Stopped", false);
  const sb = startBtn();
  if (sb) sb.disabled = false;
}

// ---------------------------------------------------------------------------
// Init
// ---------------------------------------------------------------------------
document.addEventListener("DOMContentLoaded", () => {
  const sb = stopBtn();
  if (sb) sb.onclick = stopBroadcast;
  // Auto-start the share when landing on the broadcast page (has start-btn).
  if (startBtn()) startBroadcast();
});

// Roster refresh is defined inline on the class page; nothing else is global.
