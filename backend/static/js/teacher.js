// SPDX-FileCopyrightText: 2026 DEV_Faizan <238895052+faizanfatmi@users.noreply.github.com>
// Teacher screen-share publisher + manage modal.
// LIVEKIT_URL, LIVEKIT_TOKEN, ROOM_ID (the class code), CSRF injected by Django.

/* global LIVEKIT_URL, LIVEKIT_TOKEN, ROOM_ID, CSRF, TURN_ICE_SERVERS, LivekitClient */

const { Room, RoomEvent, createLocalScreenTracks } = LivekitClient;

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
    const pv = document.getElementById("preview");
    if (pv) pv.style.display = "none";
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
    tracks = await createLocalScreenTracks({ audio: false });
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

  await _room.localParticipant.publishTrack(screenTrack);

  const preview = document.getElementById("preview");
  if (preview) {
    preview.srcObject = new MediaStream([screenTrack.mediaStreamTrack]);
    preview.style.display = "block";
    preview.play().catch(() => {});
  }

  setStatus("Broadcasting", true);
  const stb = stopBtn();
  if (stb) stb.disabled = false;

  screenTrack.mediaStreamTrack.onended = stopBroadcast;
}

async function stopBroadcast() {
  const stb = stopBtn();
  if (stb) stb.disabled = true;
  if (_room) {
    await _room.disconnect();
    _room = null;
  }
  const pv = document.getElementById("preview");
  if (pv) pv.style.display = "none";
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
