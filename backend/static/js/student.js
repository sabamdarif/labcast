// SPDX-License-Identifier: MIT
// SPDX-FileCopyrightText: 2026 DEV_Faizan <238895052+faizanfatmi@users.noreply.github.com>
// SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
// Student subscribe-only viewer for LabCast.
// Event-driven signaling for status changes, unload beacons, traps back navigation.
// LIVEKIT_URL, LIVEKIT_TOKEN, ROOM_ID, STATUS_URL injected by Django template.

/* global LIVEKIT_URL, LIVEKIT_TOKEN, ROOM_ID, STATUS_URL, TURN_ICE_SERVERS, LivekitClient, CSRF, JOIN_TOKEN */

const { Room, RoomEvent, Track } = LivekitClient;

let _activeRoom = null;
let _isBlocked = false;
let _blockedReason = null;
let _isLeaving = false;
let stopBlockedEvents;

function watchBlockedStatus() {
  if (stopBlockedEvents) return;
  stopBlockedEvents = window.watchRoom(window.CLASS_EVENTS_URL, async () => {
    const response = await fetch(STATUS_URL, { cache: "no-store" });
    if ([403, 404].includes(response.status)) {
      stopBlockedEvents?.();
      _isLeaving = true;
      location.reload();
      return;
    }
    if (!response.ok) return;
    const state = await response.json();
    if (state.status === "ENDED") {
      _isLeaving = true;
      location.reload();
    } else if (state.student_status === "banned") {
      handleStudentBlocked("banned");
    } else if (state.student_status === "active") {
      handleStudentUnbanned();
    }
  });
}

function handleStudentBlocked(reasonType) {
  const isBanned = reasonType === "banned";
  if (_isBlocked && (!isBanned || _blockedReason === "banned")) return;
  _isBlocked = true;
  _blockedReason = reasonType;
  window._isBlocked = true;

  watchBlockedStatus();

  const modal = document.getElementById("student-blocked-modal");
  const title = document.getElementById("blocked-modal-title");
  const reason = document.getElementById("blocked-modal-reason");
  const icon = document.getElementById("blocked-modal-icon");
  const statusEl = document.getElementById("status");
  const container = document.getElementById("video-container");

  if (title) {
    title.textContent = isBanned ? "Access Banned" : "Session Removed";
  }
  if (reason) {
    reason.textContent = isBanned
      ? "Your roll number has been banned from this class by the teacher."
      : "You have been removed from this class session by the teacher.";
  }
  if (icon) {
    icon.className = isBanned
      ? "fa-solid fa-shield-halved"
      : "fa-solid fa-circle-xmark";
  }
  if (modal) {
    modal.style.display = "flex";
  }
  if (statusEl) {
    statusEl.textContent = isBanned
      ? "Banned from class"
      : "Removed from class";
  }
  if (container) {
    container.innerHTML = `<p class="text-danger" style="text-align: center; padding: 2rem;">${isBanned ? "Access banned by instructor." : "Removed from class by instructor."}</p>`;
  }

  if (_activeRoom) {
    try {
      _activeRoom.disconnect();
    } catch (_) {}
  }
}
window.handleStudentBlocked = handleStudentBlocked;

function handleStudentUnbanned() {
  if (!_isBlocked) return;
  stopBlockedEvents?.();
  stopBlockedEvents = null;
  _isBlocked = false;
  _blockedReason = null;
  window._isBlocked = false;

  const modal = document.getElementById("student-blocked-modal");
  const title = document.getElementById("blocked-modal-title");
  const reason = document.getElementById("blocked-modal-reason");
  const icon = document.getElementById("blocked-modal-icon");
  const statusEl = document.getElementById("status");
  const container = document.getElementById("video-container");

  if (title) title.textContent = "Ban Lifted";
  if (reason)
    reason.textContent = "The teacher lifted your ban. Rejoining class...";
  if (icon) icon.className = "fa-solid fa-circle-check text-success";
  if (statusEl) statusEl.textContent = "Ban lifted";
  if (container) {
    container.innerHTML =
      '<p class="text-success" style="text-align: center; padding: 2rem;">Ban lifted. Reloading...</p>';
  }
  setTimeout(() => {
    _isLeaving = true;
    location.reload();
  }, 1000);
}
window.handleStudentUnbanned = handleStudentUnbanned;

(function setupNavigationPrompt() {
  window.addEventListener("beforeunload", (e) => {
    if (_isBlocked || window._isBlocked || _isLeaving) return;
    e.preventDefault();
    e.returnValue = "";
  });

  window.addEventListener("pagehide", () => {
    if (_isBlocked || window._isBlocked || _isLeaving) return;
    const token = typeof window.JOIN_TOKEN !== "undefined" ? window.JOIN_TOKEN : (typeof JOIN_TOKEN !== "undefined" ? JOIN_TOKEN : "");
    const csrf = typeof window.CSRF !== "undefined" ? window.CSRF : (typeof CSRF !== "undefined" ? CSRF : "");
    const roomId = typeof window.ROOM_ID !== "undefined" ? window.ROOM_ID : (typeof ROOM_ID !== "undefined" ? ROOM_ID : "");
    if (!roomId) return;
    const data = new FormData();
    if (token) data.append("join_token", token);
    if (csrf) data.append("csrfmiddlewaretoken", csrf);
    navigator.sendBeacon(`/classes/${roomId}/beacon/leave/`, data);
  });
})();

function attachVideoControls(container, videoEl) {
  const existing = container.querySelector(".video-controls");
  if (existing) existing.remove();

  const controls = document.createElement("div");
  controls.className = "video-controls";

  const fsEnterIcon =
    '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M8 3H5a2 2 0 0 0-2 2v3m18 0V5a2 2 0 0 0-2-2h-3m0 18h3a2 2 0 0 0 2-2v-3M3 16v3a2 2 0 0 0 2 2h3"></path></svg>';
  const fsExitIcon =
    '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M8 3v3a2 2 0 0 1-2 2H3m18 0h-3a2 2 0 0 1-2-2V3m0 18v-3a2 2 0 0 1 2-2h3M3 16h3a2 2 0 0 1 2 2v3"></path></svg>';
  const pipIcon =
    '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="4" width="20" height="16" rx="2"></rect><rect x="12" y="11" width="8" height="7" rx="1" fill="currentColor" fill-opacity="0.3"></rect></svg>';

  const pipSupported =
    "pictureInPictureEnabled" in document ||
    "requestPictureInPicture" in videoEl;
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
    const isFs =
      document.fullscreenElement === container ||
      document.fullscreenElement === videoEl;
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

let challengeRevision = window.INITIAL_CHALLENGE_REVISION;
let challengeRequest;

function applyChallenge(revision, question) {
  if (revision <= challengeRevision || _isBlocked) return;
  challengeRevision = revision;
  if (question) {
    window.onLiveQuestionPublished(question);
  } else {
    window.onLiveQuestionWithdrawn();
  }
}

function refreshChallenge(minimumRevision = challengeRevision) {
  if (_isBlocked || challengeRequest?.revision === minimumRevision) return;
  challengeRequest?.controller.abort();
  const controller = new AbortController();
  const request = { revision: minimumRevision, controller };
  challengeRequest = request;
  fetch(window.ACTIVE_QUESTION_API_URL, { signal: controller.signal, cache: "no-store" })
    .then((response) => {
      if (!response.ok) throw new Error("Challenge state unavailable");
      return response.json();
    })
    .then((state) => {
      if (request !== challengeRequest || state.revision < minimumRevision) return;
      const question = state.question;
      if (question && state.submission) {
        question.has_submitted = true;
        question.verdict = state.submission.verdict;
        question.browser_check = state.submission.browser_check;
        question.submitted_code = state.submission.code;
        question.submitted_language = state.submission.language;
      }
      applyChallenge(state.revision, question);
    })
    .catch((error) => {
      if (error.name !== "AbortError") console.warn(error);
    })
    .finally(() => {
      if (challengeRequest === request) challengeRequest = null;
    });
}

function receiveChallengeMetadata(metadata) {
  if (!metadata || _isBlocked) return;
  let state;
  try {
    state = JSON.parse(metadata);
  } catch (_) {
    return;
  }
  if (!Number.isSafeInteger(state?.revision) || state.revision <= challengeRevision) return;
  if (state.question || state.question_id === null) {
    challengeRequest?.controller.abort();
    challengeRequest = null;
    applyChallenge(state.revision, state.question);
  } else {
    refreshChallenge(state.revision);
  }
}

async function connectViewer() {
  const statusEl = document.getElementById("status");
  const container = document.getElementById("video-container");
  const defaultPlaceholderHTML = container ? container.innerHTML : "";
  let videoElement;

  if (statusEl) statusEl.textContent = "Connecting…";

  const turnServers = TURN_ICE_SERVERS || [];
  const room = new Room(
    { adaptiveStream: true, ...(turnServers.length && { rtcConfig: { iceServers: turnServers } }) },
  );
  _activeRoom = room;

  room.on(RoomEvent.TrackSubscribed, (track, _pub, _participant) => {
    if (track.kind !== Track.Kind.Video) return;
    const el = track.attach();
    videoElement = el;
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

  window.getLiveVideoElement = () => videoElement;

  room.on(RoomEvent.TrackUnsubscribed, (track) => {
    track.detach();
    if (track.kind === Track.Kind.Video) {
      videoElement?.remove();
      videoElement = null;
      const pip = document.getElementById("floating-pip-container");
      if (pip) pip.style.display = "none";
      if (container) container.innerHTML = defaultPlaceholderHTML;
      if (statusEl) statusEl.textContent = "Connected";
    }
  });

  room.on(RoomEvent.Disconnected, (reason) => {
    if (_isBlocked) return;
    const isRoomDeleted =
      reason === 5 ||
      reason === 10 ||
      (typeof LivekitClient.DisconnectReason !== "undefined" &&
        (reason === LivekitClient.DisconnectReason.ROOM_DELETED ||
          reason === LivekitClient.DisconnectReason.ROOM_CLOSED));
    if (isRoomDeleted) {
      _isLeaving = true;
      location.reload();
      return;
    }
    const isRemoved =
      reason === 4 ||
      (typeof LivekitClient.DisconnectReason !== "undefined" &&
        reason === LivekitClient.DisconnectReason.PARTICIPANT_REMOVED);
    if (isRemoved) {
      handleStudentBlocked("kicked");
      return;
    }
    if (statusEl) statusEl.textContent = "Disconnected (refresh to reconnect).";
    if (container)
      container.innerHTML = defaultPlaceholderHTML;
  });

  room.on(RoomEvent.Reconnecting, () => {
    if (statusEl) statusEl.textContent = "Reconnecting…";
  });
  room.on(RoomEvent.RoomMetadataChanged, receiveChallengeMetadata);
  room.on(RoomEvent.Reconnected, () => {
    receiveChallengeMetadata(room.metadata);
    if (!challengeRequest) refreshChallenge();
    if (statusEl) statusEl.textContent = "Watching";
  });

  try {
    await room.connect(LIVEKIT_URL, LIVEKIT_TOKEN);
    receiveChallengeMetadata(room.metadata);
    if (statusEl) statusEl.textContent = "Connected";
  } catch (err) {
    if (statusEl) statusEl.textContent = "Connection failed: " + err.message;
  }
}

document.addEventListener("DOMContentLoaded", connectViewer);
