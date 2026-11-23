// SPDX-License-Identifier: MIT
// SPDX-FileCopyrightText: 2026 DEV_Faizan <238895052+faizanfatmi@users.noreply.github.com>
// SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
// Keep the teacher in the room while screen sharing starts and stops.

/* global LIVEKIT_URL, LIVEKIT_TOKEN, TURN_ICE_SERVERS, LivekitClient */

const { Room, RoomEvent, Track, ScreenSharePresets, createLocalScreenTracks } = LivekitClient;
const shareButton = document.getElementById("start-btn");
const stopButton = document.getElementById("stop-btn");
const preview = document.getElementById("preview");
const previewWrapper = document.getElementById("preview-wrapper");
const room = new Room({
  dynacast: true,
  ...(TURN_ICE_SERVERS.length && { rtcConfig: { iceServers: TURN_ICE_SERVERS } }),
});

let connecting;
let screenTrack;

function setStatus(text, active = false) {
  document.getElementById("status").textContent = text;
  document.getElementById("status-dot").classList.toggle("active", active);
}

function updateCount() {
  document.getElementById("viewer-count").textContent = room.remoteParticipants.size;
}

function connectRoom() {
  if (room.state === LivekitClient.ConnectionState.Connected) return Promise.resolve();
  connecting ??= room.connect(LIVEKIT_URL, LIVEKIT_TOKEN, { autoSubscribe: false })
    .finally(() => { connecting = null; });
  return connecting;
}

async function stopBroadcast() {
  if (!screenTrack) return;
  const track = screenTrack;
  screenTrack = null;
  track.mediaStreamTrack.onended = null;
  track.stop();
  preview.pause();
  preview.srcObject = null;
  previewWrapper.style.display = "none";
  stopButton.disabled = true;
  try {
    await room.localParticipant.unpublishTrack(track);
  } catch (error) {
    console.warn("Could not unpublish screen:", error);
  } finally {
    shareButton.disabled = false;
  }
  setStatus("Ready");
}

async function startBroadcast() {
  shareButton.disabled = true;
  let track;
  try {
    [track] = await createLocalScreenTracks({
      audio: false,
      resolution: ScreenSharePresets.h1080fps15.resolution,
      contentHint: "detail",
    });
  } catch (error) {
    shareButton.disabled = false;
    setStatus(error.name === "NotAllowedError" ? "Screen capture cancelled" : "Screen capture failed");
    return;
  }

  try {
    await connectRoom();
    await room.localParticipant.publishTrack(track, {
      name: "screen_share",
      source: Track.Source.ScreenShare,
      simulcast: true,
      degradationPreference: "maintain-resolution",
      videoCodec: "vp8",
      screenShareEncoding: ScreenSharePresets.h1080fps15.encoding,
      screenShareSimulcastLayers: [ScreenSharePresets.h360fps3, ScreenSharePresets.h720fps5],
    });
    screenTrack = track;
    preview.srcObject = new MediaStream([track.mediaStreamTrack]);
    previewWrapper.style.display = "block";
    preview.play().catch(() => {});
    stopButton.disabled = false;
    setStatus("Broadcasting", true);
    track.mediaStreamTrack.onended = stopBroadcast;
    if (track.mediaStreamTrack.readyState === "ended") await stopBroadcast();
  } catch (error) {
    track?.stop();
    shareButton.disabled = false;
    setStatus("Could not share screen");
    console.warn("Screen share failed:", error);
  }
}

room.on(RoomEvent.ParticipantConnected, updateCount);
room.on(RoomEvent.ParticipantDisconnected, updateCount);
room.on(RoomEvent.Connected, updateCount);
room.on(RoomEvent.Reconnecting, () => setStatus("Reconnecting…"));
room.on(RoomEvent.Reconnected, () => {
  updateCount();
  setStatus(screenTrack ? "Broadcasting" : "Ready", Boolean(screenTrack));
});
room.on(RoomEvent.Disconnected, () => {
  updateCount();
  stopBroadcast().finally(() => setStatus("Disconnected"));
});

window.startBroadcast = startBroadcast;
stopButton.addEventListener("click", () => {
  if (window.confirm(stopButton.dataset.confirm)) stopBroadcast();
});
connectRoom().catch(() => setStatus("Room connection unavailable"));
