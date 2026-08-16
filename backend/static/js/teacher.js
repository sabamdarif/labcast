// SPDX-FileCopyrightText: 2026 DEV_Faizan <238895052+faizanfatmi@users.noreply.github.com>
// Teacher screen-share publisher for LabCast.
// Connects to the LiveKit room and publishes a screen capture track.
// LIVEKIT_URL and LIVEKIT_TOKEN are injected by the Django template.

/* global LIVEKIT_URL, LIVEKIT_TOKEN, LivekitClient */

const { Room, RoomEvent, createLocalScreenTracks } = LivekitClient;

const statusEl = () => document.getElementById("status");
const statusDot = () => document.getElementById("status-dot");
const viewerEl = () => document.getElementById("viewer-count");
const startBtn = () => document.getElementById("start-btn");
const stopBtn = () => document.getElementById("stop-btn");

function setStatus(text, active) {
  statusEl().textContent = text;
  statusDot().className = active ? "dot active" : "dot";
}

let _room = null;

async function startBroadcast() {
  startBtn().disabled = true;
  setStatus("Connecting…", false);

  _room = new Room();

  // Update viewer count on participant events
  const updateCount = () => {
    viewerEl().textContent = _room.remoteParticipants.size;
  };
  _room.on(RoomEvent.ParticipantConnected, updateCount);
  _room.on(RoomEvent.ParticipantDisconnected, updateCount);

  _room.on(RoomEvent.Disconnected, () => {
    setStatus("Disconnected", false);
    startBtn().disabled = false;
    stopBtn().disabled = true;
    document.getElementById("preview").style.display = "none";
  });

  try {
    await _room.connect(LIVEKIT_URL, LIVEKIT_TOKEN);
  } catch (err) {
    setStatus("Connection failed: " + err.message, false);
    startBtn().disabled = false;
    return;
  }

  let tracks;
  try {
    tracks = await createLocalScreenTracks({ audio: false });
  } catch (err) {
    // User cancelled the screen picker or permission denied
    setStatus("Screen capture cancelled", false);
    await _room.disconnect();
    startBtn().disabled = false;
    return;
  }

  const screenTrack = tracks.find((t) => t.kind === "video");
  if (!screenTrack) {
    setStatus("No video track returned", false);
    await _room.disconnect();
    startBtn().disabled = false;
    return;
  }

  await _room.localParticipant.publishTrack(screenTrack);

  // Show self-preview
  const preview = document.getElementById("preview");
  preview.srcObject = new MediaStream([screenTrack.mediaStreamTrack]);
  preview.style.display = "block";
  preview.play().catch(() => {});

  setStatus("Broadcasting", true);
  stopBtn().disabled = false;

  // If the user stops screen share from the browser's native UI
  screenTrack.mediaStreamTrack.onended = stopBroadcast;
}

async function stopBroadcast() {
  stopBtn().disabled = true;
  if (_room) {
    await _room.disconnect();
    _room = null;
  }
  document.getElementById("preview").style.display = "none";
  setStatus("Stopped", false);
  startBtn().disabled = false;
}

// Wire up stop button
document.addEventListener("DOMContentLoaded", () => {
  stopBtn().onclick = stopBroadcast;
  startBroadcast();
});
