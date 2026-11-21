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
