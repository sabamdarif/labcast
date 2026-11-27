/* SPDX-License-Identifier: MIT */
/* SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com> */
/* Material 3 Expressive motion physics, pointer ripples, scroll states, tab pills, and overlay focus. */

(function () {
  "use strict";

  const RIPPLE_TARGETS = [
    ".btn",
    ".tab-btn",
    ".q-pill",
    ".leetcode-case-btn",
    ".drawer-tab-btn",
    ".left-pane-tab",
    ".progression-pill",
    ".role-slider__option",
    ".profile-dropdown__action",
    ".fab",
    ".fab-menu__item",
    ".m3-chip",
    ".pin-banner-copy-btn",
    ".url-copy-btn",
    ".lang-tab",
    ".markdown-tab-btn",
    ".m3-split-trigger"
  ].join(",");

  const prefersReducedMotion = () =>
    window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  const PRESS_MIN_MS = 150;
  let activePressTarget = null;

  function clearPress(target) {
    if (!target) return;
    window.clearTimeout(target._m3PressTimer);
    target.classList.remove("m3-press-active");
    if (activePressTarget === target) activePressTarget = null;
  }

  function releasePress(target) {
    if (!target) return;
    const elapsed = performance.now() - (target._m3PressStartedAt || 0);
    const remaining = Math.max(0, PRESS_MIN_MS - elapsed);
    window.clearTimeout(target._m3PressTimer);
    if (remaining === 0) {
      clearPress(target);
      return;
    }
    target._m3PressTimer = window.setTimeout(() => clearPress(target), remaining);
  }

  function triggerPress(target, autoRelease) {
    if (!target || prefersReducedMotion()) return;
    if (activePressTarget && activePressTarget !== target) {
      clearPress(activePressTarget);
    }
    window.clearTimeout(target._m3PressTimer);
    target._m3PressStartedAt = performance.now();
    target.classList.add("m3-press-active");
    activePressTarget = target;
    if (autoRelease) {
      releasePress(target);
    }
  }

  function triggerRipple(target, clientX, clientY) {
    if (!target || prefersReducedMotion()) return;
    const rect = target.getBoundingClientRect();
    if (!rect.width || !rect.height) return;

    const x = clientX !== undefined ? clientX - rect.left : rect.width / 2;
    const y = clientY !== undefined ? clientY - rect.top : rect.height / 2;
    const size = Math.max(rect.width, rect.height) * 2.25;

    target.style.setProperty("--m3-ripple-x", `${x}px`);
    target.style.setProperty("--m3-ripple-y", `${y}px`);
    target.style.setProperty("--m3-ripple-size", `${size}px`);

    target.classList.remove("m3-ripple-active");
    void target.offsetWidth;
    target.classList.add("m3-ripple-active");

    window.clearTimeout(target._m3RippleTimer);
    target._m3RippleTimer = window.setTimeout(() => {
      target.classList.remove("m3-ripple-active");
    }, 640);
  }

  document.addEventListener("pointerdown", (event) => {
    if (event.button !== 0) return;
    const target = event.target.closest(RIPPLE_TARGETS);
    if (!target || target.disabled || target.getAttribute("aria-disabled") === "true") return;
    triggerPress(target, false);
    triggerRipple(target, event.clientX, event.clientY);
  }, { passive: true });

  document.addEventListener("pointerup", () => {
    if (activePressTarget) releasePress(activePressTarget);
  }, { passive: true });

  document.addEventListener("pointercancel", () => {
    if (activePressTarget) releasePress(activePressTarget);
  }, { passive: true });

  document.addEventListener("keydown", (event) => {
    if (event.key !== "Enter" && event.key !== " ") return;
    const target = event.target.closest(RIPPLE_TARGETS);
    if (!target || target.disabled) return;
    triggerPress(target, true);
    triggerRipple(target);
  });

  // Scroll-linked tonal elevation & compacting chrome.
  let lastScrollY = window.scrollY || 0;
  let scrollTicking = false;

  function updateScrollState() {
    scrollTicking = false;
    const y = window.scrollY || 0;
    const body = document.body;
    if (!body) return;
    body.classList.toggle("is-scrolled", y > 4);
    if (y <= 16) {
      body.classList.remove("is-scrolling-down");
    } else if (y > lastScrollY + 6 && y > 72) {
      body.classList.add("is-scrolling-down");
    } else if (y < lastScrollY - 6) {
      body.classList.remove("is-scrolling-down");
    }
    lastScrollY = y;
  }

  window.addEventListener("scroll", () => {
    if (!scrollTicking) {
      scrollTicking = true;
      window.requestAnimationFrame(updateScrollState);
    }
  }, { passive: true });

  // Sliding pill indicator for tab strips and segmented selectors.
  function syncSingleIndicator(container, itemSelector, activeSelector) {
    const active = container.querySelector(activeSelector);
    let indicator = container.querySelector(":scope > .m3-slide-indicator");
    if (!active) {
      if (indicator) indicator.style.opacity = "0";
      return;
    }
    if (!indicator) {
      indicator = document.createElement("span");
      indicator.className = "m3-slide-indicator";
      indicator.setAttribute("aria-hidden", "true");
      container.prepend(indicator);
    }
    const left = active.offsetLeft;
    const top = active.offsetTop;
    const width = active.offsetWidth;
    const height = active.offsetHeight;
    if (!width || !height) return;
    indicator.style.opacity = "1";
    indicator.style.transform = `translate3d(${left}px, ${top}px, 0)`;
    indicator.style.width = `${width}px`;
    indicator.style.height = `${height}px`;
    container.classList.add("has-slide-indicator");
  }

  function syncAllIndicators() {
    document.querySelectorAll(".manage-tabs").forEach((el) => {
      syncSingleIndicator(el, ".tab-btn", ".tab-btn.active");
    });
    document.querySelectorAll(".role-slider__track").forEach((el) => {
      syncSingleIndicator(el, ".role-slider__option", ".role-slider__option.active");
    });
  }

  const tabObserver = new MutationObserver(() => {
    window.requestAnimationFrame(syncAllIndicators);
  });

  // FAB menus and split buttons.
  function closeAllFloatingMenus(except) {
    document.querySelectorAll(".fab-menu.is-open, .m3-split-btn.is-open").forEach((el) => {
      if (el === except) return;
      el.classList.remove("is-open");
      const toggle = el.querySelector("[data-fab-toggle], [data-split-toggle]");
      if (toggle) toggle.setAttribute("aria-expanded", "false");
    });
  }

  document.addEventListener("click", (event) => {
    const fabToggle = event.target.closest("[data-fab-toggle]");
    if (fabToggle) {
      const menu = fabToggle.closest(".fab-menu");
      if (!menu) return;
      const next = !menu.classList.contains("is-open");
      closeAllFloatingMenus(menu);
      menu.classList.toggle("is-open", next);
      fabToggle.setAttribute("aria-expanded", String(next));
      return;
    }

    const splitToggle = event.target.closest("[data-split-toggle]");
    if (splitToggle) {
      const split = splitToggle.closest(".m3-split-btn");
      if (!split) return;
      const next = !split.classList.contains("is-open");
      closeAllFloatingMenus(split);
      split.classList.toggle("is-open", next);
      splitToggle.setAttribute("aria-expanded", String(next));
      return;
    }

    if (!event.target.closest(".fab-menu, .m3-split-btn")) {
      closeAllFloatingMenus(null);
    }
  });

  // Accessible Escape handling for open modal overlays and floating menus.
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    closeAllFloatingMenus(null);
    const openOverlays = Array.from(document.querySelectorAll(".modal-overlay"))
      .filter((overlay) => {
        if (overlay.dataset.m3Static === "true") return false;
        const style = window.getComputedStyle(overlay);
        return style.display !== "none" && style.visibility !== "hidden";
      });
    const topOverlay = openOverlays[openOverlays.length - 1];
    if (topOverlay) {
      const closeBtn = topOverlay.querySelector(".modal-close");
      if (closeBtn) closeBtn.click();
    }
  });

  // Preserve button width and label for explicitly locked submit forms.
  document.addEventListener("submit", (event) => {
    const form = event.target;
    if (!(form instanceof HTMLFormElement) || event.defaultPrevented) return;
    if (!form.hasAttribute("data-m3-submit-lock")) return;
    const submitBtn = form.querySelector('button[type="submit"]:not([disabled])');
    if (!submitBtn) return;
    submitBtn.style.minWidth = `${submitBtn.offsetWidth}px`;
    submitBtn.classList.add("is-pending");
    submitBtn.setAttribute("aria-busy", "true");
    submitBtn.disabled = true;
  });

  function init() {
    updateScrollState();
    syncAllIndicators();
    document.querySelectorAll(".manage-tabs, .role-slider__track").forEach((el) => {
      tabObserver.observe(el, {
        subtree: true,
        attributes: true,
        attributeFilter: ["class", "aria-selected"]
      });
    });
  }

  window.addEventListener("resize", () => {
    window.requestAnimationFrame(syncAllIndicators);
  }, { passive: true });

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }

  window.M3Expressive = {
    syncTabs: syncAllIndicators,
    triggerRipple
  };
})();
