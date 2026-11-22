/* SPDX-License-Identifier: MIT */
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
      if (portalTitle) portalTitle.textContent = "Student Sign In";
      if (portalSubtitle)
        portalSubtitle.textContent =
          "Sign in with the email on your batch roster";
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

  var studentForm = document.getElementById("student-form");
  var studentErrorBanner = document.getElementById("student-error-banner");
  var studentErrorText = document.getElementById("student-error-text");
  var studentBtn = document.getElementById("student-signin-btn");

  if (studentForm) {
    studentForm.addEventListener("submit", async function (e) {
      e.preventDefault();
      if (studentErrorBanner) {
        studentErrorBanner.style.display = "none";
        if (studentErrorText) studentErrorText.textContent = "";
      }
      if (studentBtn) {
        studentBtn.disabled = true;
        studentBtn.textContent = "Signing in...";
      }

      try {
        var formData = new FormData(studentForm);
        var csrfToken = studentForm.querySelector("[name=csrfmiddlewaretoken]")?.value || "";
        var resp = await fetch(studentForm.action, {
          method: "POST",
          body: formData,
          headers: {
            "X-Requested-With": "XMLHttpRequest",
            "Accept": "application/json",
            "X-CSRFToken": csrfToken,
          },
        });
        var data = await resp.json().catch(function () { return {}; });
        if (!resp.ok) {
          if (studentErrorBanner && studentErrorText) {
            studentErrorText.textContent = data.error || "Could not sign in. Check your credentials.";
            studentErrorBanner.style.display = "flex";
          }
          return;
        }
        if (data.redirect) {
          window.location.href = data.redirect;
        }
      } catch (_) {
        if (studentErrorBanner && studentErrorText) {
          studentErrorText.textContent = "Network error. Please try again.";
          studentErrorBanner.style.display = "flex";
        }
      } finally {
        if (studentBtn) {
          studentBtn.disabled = false;
          studentBtn.textContent = "Sign in";
        }
      }
    });
  }

  var teacherForm = document.getElementById("teacher-form");
  var teacherErrorBanner = document.getElementById("teacher-error-banner");
  var teacherErrorText = document.getElementById("teacher-error-text");
  var teacherBtn = document.getElementById("teacher-signin-btn");

  if (teacherForm) {
    teacherForm.addEventListener("submit", async function (e) {
      e.preventDefault();
      if (teacherErrorBanner) {
        teacherErrorBanner.style.display = "none";
        if (teacherErrorText) teacherErrorText.textContent = "";
      }
      var origContent = teacherBtn ? teacherBtn.innerHTML : "";
      if (teacherBtn) {
        teacherBtn.disabled = true;
        teacherBtn.textContent = "Signing in...";
      }

      try {
        var formData = new FormData(teacherForm);
        var csrfToken = teacherForm.querySelector("[name=csrfmiddlewaretoken]")?.value || "";
        var resp = await fetch(teacherForm.action, {
          method: "POST",
          body: formData,
          headers: {
            "X-Requested-With": "XMLHttpRequest",
            "Accept": "application/json",
            "X-CSRFToken": csrfToken,
          },
        });
        var data = await resp.json().catch(function () { return {}; });
        if (!resp.ok) {
          if (teacherErrorBanner && teacherErrorText) {
            teacherErrorText.textContent = data.error || "Invalid email or password.";
            teacherErrorBanner.style.display = "flex";
          }
          return;
        }
        if (data.redirect) {
          window.location.href = data.redirect;
        }
      } catch (_) {
        if (teacherErrorBanner && teacherErrorText) {
          teacherErrorText.textContent = "Network error. Please try again.";
          teacherErrorBanner.style.display = "flex";
        }
      } finally {
        if (teacherBtn) {
          teacherBtn.disabled = false;
          teacherBtn.innerHTML = origContent;
        }
      }
    });
  }
});
