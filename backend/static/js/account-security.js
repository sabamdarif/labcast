// SPDX-License-Identifier: MIT
// SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
// Download recovery codes from the one-time display without storing them.
"use strict";
document.querySelector("[data-download-recovery]")?.addEventListener("click", () => {
  const codes = document.getElementById("recovery_codes");
  if (!codes?.value) return;
  const url = URL.createObjectURL(new Blob([codes.value], { type: "text/plain" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = "labcast-recovery-codes.txt";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});
document.addEventListener("allauth.error", (event) => {
  event.preventDefault();
  let notice = document.getElementById("passkey-error");
  if (!notice) {
    notice = document.createElement("p");
    notice.id = "passkey-error";
    notice.setAttribute("role", "alert");
    const panel = document.querySelector(".account-panel, #teacher-account-options");
    panel?.append(notice);
  }
  notice.textContent = event.detail?.exception?.name === "NotAllowedError"
    ? "The passkey request was cancelled or timed out. Try again or choose another sign-in method."
    : "Could not use that passkey. Try again or choose another sign-in method.";
});
