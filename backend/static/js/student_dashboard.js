// SPDX-License-Identifier: MIT
// SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
// Swap student dashboard history tabs, filters, and pages without a full reload.

(() => {
  const section = document.getElementById("student-history-section");
  if (!section) return;

  const CONTROL_SELECTOR = [
    'nav[aria-label="Session history"] a',
    'nav[aria-label="Filter attendance"] a',
    'nav[aria-label="History pages"] a',
  ].join(",");

  let activeRequest = null;

  async function loadHistory(url, {pushState = true, focusHref = null} = {}) {
    activeRequest?.abort();
    const controller = new AbortController();
    activeRequest = controller;
    section.setAttribute("aria-busy", "true");
    try {
      const response = await fetch(url, {
        headers: {"X-History-Partial": "1"},
        signal: controller.signal,
      });
      if (response.redirected || !response.ok) {
        window.location.assign(url);
        return;
      }
      const html = await response.text();
      if (controller.signal.aborted) return;
      section.innerHTML = html;
      if (pushState) window.history.pushState(null, "", url);
      if (focusHref) {
        const match = Array.from(section.querySelectorAll(CONTROL_SELECTOR))
          .find((link) => link.getAttribute("href") === focusHref);
        match?.focus({preventScroll: true});
      }
    } catch (error) {
      if (error.name !== "AbortError") window.location.assign(url);
    } finally {
      if (activeRequest === controller) {
        activeRequest = null;
        section.removeAttribute("aria-busy");
      }
    }
  }

  section.addEventListener("click", (event) => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || event.button !== 0) {
      return;
    }
    const link = event.target.closest(CONTROL_SELECTOR);
    if (!link) return;
    event.preventDefault();
    loadHistory(link.href, {focusHref: link.getAttribute("href")});
  });

  window.addEventListener("popstate", () => {
    loadHistory(window.location.href, {pushState: false});
  });
})();
