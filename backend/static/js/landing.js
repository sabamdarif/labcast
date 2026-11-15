/* SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com> */
/* LabCast: Unified Access Portal Logic */

document.addEventListener("DOMContentLoaded", function () {
  var authCard = document.getElementById("auth");
  var roleOptions = document.querySelectorAll(".role-slider__option");
  var allAuthForms = document.querySelectorAll(".auth-form");
  var portalTitle = document.getElementById("portal-title");
  var portalSubtitle = document.getElementById("portal-subtitle");
  var navRoleToggle = document.getElementById("nav-role-toggle");

  var urlParams = new URLSearchParams(window.location.search);
  var roleParam = urlParams.get("role");
  var currentRole = "student";

  if (authCard && authCard.dataset.activeRole) {
    currentRole = authCard.dataset.activeRole;
  } else if (roleParam === "teacher" || window.location.hash === "#teacher") {
    currentRole = "teacher";
  }

  function setRole(newRole) {
    currentRole = newRole;
    document.getElementById("teacher-account-options").hidden = currentRole !== "teacher";

    allAuthForms.forEach(function (form) {
      if (form.dataset.role === currentRole) {
        form.classList.add("active");
        var focusInput = form.querySelector(
          'input:not([type="hidden"]):not([disabled])',
        );
        if (
          focusInput &&
          document.activeElement &&
          document.activeElement.tagName !== "INPUT"
        ) {
          focusInput.focus();
        }
      } else {
        form.classList.remove("active");
      }
    });

    roleOptions.forEach(function (btn) {
      var isActive = btn.dataset.role === currentRole;
      btn.classList.toggle("active", isActive);
      btn.setAttribute("aria-selected", isActive ? "true" : "false");
    });

    if (currentRole === "teacher") {
      if (portalTitle) portalTitle.textContent = "Teacher Sign In";
      if (portalSubtitle)
        portalSubtitle.textContent =
          "Sign in with your instructor account to broadcast and manage classes";
      if (navRoleToggle) navRoleToggle.textContent = "Student Access";
    } else {
      if (portalTitle) portalTitle.textContent = "Join a class or exam";
      if (portalSubtitle)
        portalSubtitle.textContent =
          "Enter the room code and private passcode from your teacher";
      if (navRoleToggle) navRoleToggle.textContent = "Teacher Sign In";
    }
  }

  roleOptions.forEach(function (btn) {
    btn.addEventListener("click", function () {
      setRole(this.dataset.role);
    });
  });

  var roleSliderTrack = document.querySelector(".role-slider__track");
  if (roleSliderTrack) {
    roleSliderTrack.addEventListener("keydown", function (e) {
      if (e.key === "ArrowLeft" || e.key === "ArrowUp") {
        e.preventDefault();
        setRole("student");
        var studentBtn = roleSliderTrack.querySelector('[data-role="student"]');
        if (studentBtn) studentBtn.focus();
      } else if (e.key === "ArrowRight" || e.key === "ArrowDown") {
        e.preventDefault();
        setRole("teacher");
        var teacherBtn = roleSliderTrack.querySelector('[data-role="teacher"]');
        if (teacherBtn) teacherBtn.focus();
      }
    });
  }

  if (navRoleToggle) {
    navRoleToggle.addEventListener("click", function () {
      setRole(currentRole === "student" ? "teacher" : "student");
    });
  }

  setRole(currentRole);

  var pinContainer = document.getElementById("pin-inputs");
  var hiddenCodeInput = document.getElementById("student-code");

  if (pinContainer && hiddenCodeInput) {
    var pinDigits = Array.from(pinContainer.querySelectorAll(".pin-digit"));

    function syncHiddenCode() {
      var code = pinDigits
        .map(function (d) {
          return d.value.trim();
        })
        .join("");
      hiddenCodeInput.value = code;
    }

    if (hiddenCodeInput.value) {
      var initialCode = hiddenCodeInput.value
        .replace(/[^0-9a-zA-Z]/g, "")
        .slice(0, 6);
      initialCode.split("").forEach(function (ch, idx) {
        if (pinDigits[idx]) pinDigits[idx].value = ch;
      });

      var passcodeInput = document.getElementById("guest-passcode");
      var rollInput = document.getElementById("student-roll");
      if (passcodeInput && passcodeInput.value && rollInput) {
        rollInput.focus();
      } else if (passcodeInput && !passcodeInput.value) {
        passcodeInput.focus();
      }
    }

    pinDigits.forEach(function (digit, index) {
      digit.addEventListener("input", function () {
        var clean = digit.value.replace(/[^0-9a-zA-Z]/g, "");
        digit.value = clean ? clean[clean.length - 1] : "";
        syncHiddenCode();

        if (digit.value && index < pinDigits.length - 1) {
          pinDigits[index + 1].focus();
          pinDigits[index + 1].select();
        }
      });

      digit.addEventListener("keydown", function (e) {
        if (e.key === "Backspace") {
          if (!digit.value && index > 0) {
            pinDigits[index - 1].focus();
            pinDigits[index - 1].value = "";
            syncHiddenCode();
          }
        } else if (e.key === "ArrowLeft" && index > 0) {
          pinDigits[index - 1].focus();
        } else if (e.key === "ArrowRight" && index < pinDigits.length - 1) {
          pinDigits[index + 1].focus();
        }
      });

      digit.addEventListener("paste", function (e) {
        e.preventDefault();
        var paste = (e.clipboardData || window.clipboardData).getData("text");
        var clean = paste.replace(/[^0-9a-zA-Z]/g, "").slice(0, 6);
        if (!clean) return;

        clean.split("").forEach(function (char, i) {
          if (pinDigits[i]) pinDigits[i].value = char;
        });
        syncHiddenCode();

        var focusTarget = Math.min(clean.length, pinDigits.length - 1);
        pinDigits[focusTarget].focus();
      });

      digit.addEventListener("focus", function () {
        digit.select();
      });
    });

    var studentForm = document.getElementById("student-form");
    if (studentForm) {
      studentForm.addEventListener("submit", function () {
        syncHiddenCode();
      });
    }
  }

  function detectOS() {
    var p =
      (navigator.userAgentData && navigator.userAgentData.platform) ||
      navigator.platform ||
      "";
    if (p.indexOf("Win") !== -1) return "Windows";
    if (p.indexOf("Linux") !== -1) return "Linux";
    if (p.indexOf("Mac") !== -1) return "macOS";
    var ua = navigator.userAgent || "";
    if (ua.indexOf("Android") !== -1) return "Android";
    if (ua.indexOf("iPhone") !== -1 || ua.indexOf("iPad") !== -1) return "iOS";
    return "Other";
  }

  var osFields = document.querySelectorAll('input[name="os"]');
  var detectedOS = detectOS();
  osFields.forEach(function (field) {
    field.value = detectedOS;
  });

  document.querySelectorAll(".toast").forEach(function (toast) {
    var dismissBtn = toast.querySelector(".toast__dismiss");
    if (dismissBtn) {
      dismissBtn.addEventListener("click", function () {
        toast.remove();
      });
    }
    setTimeout(function () {
      if (toast.parentNode) {
        toast.remove();
      }
    }, 5000);
  });

  var helpLink = document.getElementById("help-link");
  var reportLink = document.getElementById("report-link");
  var helpModal = document.getElementById("help-modal");
  var reportModal = document.getElementById("report-modal");

  if (helpLink && helpModal) {
    helpLink.addEventListener("click", function (e) {
      e.preventDefault();
      helpModal.style.display = "flex";
    });
  }

  if (reportLink && reportModal) {
    reportLink.addEventListener("click", function (e) {
      e.preventDefault();
      reportModal.style.display = "flex";
    });
  }

  window.closeHelpModal = function () {
    if (helpModal) helpModal.style.display = "none";
  };

  window.closeReportModal = function () {
    if (reportModal) reportModal.style.display = "none";
  };

  window.addEventListener("click", function (e) {
    if (e.target === helpModal) closeHelpModal();
    if (e.target === reportModal) closeReportModal();
  });
});


(() => {
  const secret = location.hash.slice(1);
  if (!/^[A-Za-z0-9_-]{24}$/.test(secret)) return;
  history.replaceState(null, "", location.pathname + location.search);
  const form = document.getElementById("student-form");
  if (!form) return;
  form.elements.passcode.value = secret;
  form.elements.code.value = "";
  HTMLFormElement.prototype.submit.call(form);
})();
