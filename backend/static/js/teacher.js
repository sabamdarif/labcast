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
// Manage modal
// ---------------------------------------------------------------------------
function openManage() {
  const modal = document.getElementById("manage-modal");
  if (!modal) return;
  modal.style.display = "flex";
  fetchRoster();
  fetchRequests();
  fetchBlocked();
}

function closeManage() {
  const modal = document.getElementById("manage-modal");
  if (modal) modal.style.display = "none";
}

function switchTab(name) {
  document.querySelectorAll(".tab-btn").forEach(b => b.classList.toggle("active", b.dataset.tab === name));
  document.querySelectorAll(".tab-panel").forEach(p => p.classList.toggle("active", p.id === "tab-" + name));
}

// ---- Roster ----
async function fetchRoster() {
  if (!ROOM_ID) return;
  try {
    const r = await fetch("/classes/" + ROOM_ID + "/roster/");
    const data = await r.json();
    const tbody = document.getElementById("roster-body");
    if (!tbody) return;
    if (data.count === 0) {
      tbody.innerHTML = '<tr><td colspan="5" class="text-sm text-muted">No systems joined.</td></tr>';
    } else {
      tbody.innerHTML = data.students.map(s =>
        `<tr>
          <td>${s.name}</td>
          <td>${s.roll_number}</td>
          <td>${s.machine_number}</td>
          <td>${s.os || "—"}</td>
          <td><button class="btn btn-sm btn-ghost" onclick="blockDevice(${s.device_id})">Block</button></td>
        </tr>`
      ).join("");
    }
  } catch (_) {}
}

// ---- Pending requests ----
async function fetchRequests() {
  if (!ROOM_ID) return;
  try {
    const r = await fetch("/classes/" + ROOM_ID + "/requests/");
    const data = await r.json();
    const tbody = document.getElementById("requests-body");
    if (!tbody) return;
    if (data.count === 0) {
      tbody.innerHTML = '<tr><td colspan="4" class="text-sm text-muted">No pending requests.</td></tr>';
    } else {
      tbody.innerHTML = data.requests.map(req =>
        `<tr>
          <td class="mono text-sm">${req.ip || "—"}</td>
          <td class="text-sm">${req.name || "—"}</td>
          <td class="text-sm">${req.roll_number || "—"}</td>
          <td>
            <button class="btn btn-sm btn-primary" onclick="approveRequest(${req.id})">Approve</button>
            <button class="btn btn-sm btn-ghost" onclick="rejectRequest(${req.id})">Reject</button>
          </td>
        </tr>`
      ).join("");
    }
  } catch (_) {}
}

// ---- Blocked ----
async function fetchBlocked() {
  if (!ROOM_ID) return;
  try {
    const r = await fetch("/classes/" + ROOM_ID + "/blocked/");
    const data = await r.json();
    const tbody = document.getElementById("blocked-body");
    if (!tbody) return;
    if (data.count === 0) {
      tbody.innerHTML = '<tr><td colspan="3" class="text-sm text-muted">No blocked devices.</td></tr>';
    } else {
      tbody.innerHTML = data.devices.map(d =>
        `<tr>
          <td class="mono text-sm">${d.ip || "—"}</td>
          <td class="text-sm">${d.reason || "—"}</td>
          <td><button class="btn btn-sm btn-primary" onclick="unblockDevice(${d.id})">Unblock</button></td>
        </tr>`
      ).join("");
    }
  } catch (_) {}
}

// ---- Actions ----
async function approveRequest(id) {
  if (!ROOM_ID) return;
  try {
    await fetch("/classes/" + ROOM_ID + "/api/approve/" + id + "/", {method: "POST", headers: {"X-CSRFToken": CSRF}});
    fetchRequests();
  } catch (_) {}
}

async function rejectRequest(id) {
  if (!ROOM_ID) return;
  try {
    await fetch("/classes/" + ROOM_ID + "/api/reject/" + id + "/", {method: "POST", headers: {"X-CSRFToken": CSRF}});
    fetchRequests();
  } catch (_) {}
}

async function blockDevice(deviceId) {
  if (!ROOM_ID) return;
  const reason = prompt("Block reason:", "");
  if (reason === null) return;
  try {
    await fetch("/classes/" + ROOM_ID + "/api/block/" + deviceId + "/", {method: "POST", headers: {"X-CSRFToken": CSRF}});
    fetchRoster();
    fetchBlocked();
  } catch (_) {}
}

async function unblockDevice(deviceId) {
  if (!ROOM_ID) return;
  try {
    await fetch("/classes/" + ROOM_ID + "/api/unblock/" + deviceId + "/", {method: "POST", headers: {"X-CSRFToken": CSRF}});
    fetchBlocked();
  } catch (_) {}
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
