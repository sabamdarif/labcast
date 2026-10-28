/* SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com> */
/* LabCast — Unified Landing & Authentication UX Logic */

document.addEventListener('DOMContentLoaded', function () {
  // ===== 1. Role Slider & Form Switching =====
  var roleOptions = document.querySelectorAll('.role-slider__option');
  var roleIndicator = document.getElementById('role-indicator');
  var allAuthForms = document.querySelectorAll('.auth-form');
  var authPanel = document.querySelector('.auth-panel');

  // Determine initial role from dataset, URL param, hash, or default to 'student'
  var urlParams = new URLSearchParams(window.location.search);
  var roleParam = urlParams.get('role');
  var hash = window.location.hash.toLowerCase();

  var currentRole = 'student';
  if (authPanel && authPanel.dataset.activeRole) {
    currentRole = authPanel.dataset.activeRole;
  } else if (roleParam === 'teacher' || hash === '#teacher') {
    currentRole = 'teacher';
  } else if (roleParam === 'student' || hash === '#student') {
    currentRole = 'student';
  }

  function showActiveForm() {
    allAuthForms.forEach(function (form) {
      if (form.dataset.role === currentRole) {
        form.classList.add('active');
        // Autofocus primary field
        var focusInput = form.querySelector('input:not([type="hidden"]):not([disabled])');
        if (focusInput && document.activeElement && document.activeElement.tagName !== 'INPUT') {
          focusInput.focus();
        }
      } else {
        form.classList.remove('active');
      }
    });

    roleOptions.forEach(function (opt) {
      opt.classList.toggle('active', opt.dataset.role === currentRole);
    });

    if (roleIndicator) {
      if (currentRole === 'teacher') {
        roleIndicator.classList.add('teacher');
      } else {
        roleIndicator.classList.remove('teacher');
      }
    }
  }

  // Initialize role
  showActiveForm();

  roleOptions.forEach(function (option) {
    option.addEventListener('click', function () {
      var newRole = this.dataset.role;
      if (newRole === currentRole) return;
      currentRole = newRole;
      showActiveForm();
    });
  });

  // ===== 2. OS Auto-Detection for Student Join =====
  function detectOS() {
    var p = (navigator.userAgentData && navigator.userAgentData.platform) || navigator.platform || '';
    if (p.indexOf('Win') !== -1) return 'Windows';
    if (p.indexOf('Linux') !== -1) return 'Linux';
    if (p.indexOf('Mac') !== -1) return 'macOS';
    var ua = navigator.userAgent || '';
    if (ua.indexOf('Android') !== -1) return 'Android';
    if (ua.indexOf('iPhone') !== -1 || ua.indexOf('iPad') !== -1) return 'iOS';
    return 'Other';
  }

  var osFields = document.querySelectorAll('input[name="os"]');
  var detected = detectOS();
  osFields.forEach(function (field) {
    field.value = detected;
  });

  // ===== 3. Theme Toggle System =====
  function getPreferredTheme() {
    var stored = localStorage.getItem('labcast_theme') || localStorage.getItem('labsphere_theme');
    if (stored) return stored;
    return (window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches) ? 'dark' : 'light';
  }

  function applyTheme(theme) {
    document.documentElement.setAttribute('data-theme', theme);
    localStorage.setItem('labcast_theme', theme);

    var toggles = document.querySelectorAll('.theme-toggle');
    toggles.forEach(function (btn) {
      btn.setAttribute('aria-label', theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode');
      var icon = btn.querySelector('.theme-toggle__icon');
      if (icon) {
        icon.textContent = theme === 'dark' ? '☀️' : '🌙';
      }
      var text = btn.querySelector('.theme-toggle__text');
      if (text) {
        text.textContent = theme === 'dark' ? 'Light' : 'Dark';
      }
    });
  }

  applyTheme(getPreferredTheme());

  document.addEventListener('click', function (e) {
    var toggleBtn = e.target.closest('.theme-toggle');
    if (toggleBtn) {
      var current = document.documentElement.getAttribute('data-theme') || 'light';
      var next = current === 'dark' ? 'light' : 'dark';
      applyTheme(next);
    }
  });

  if (window.matchMedia) {
    window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', function (e) {
      if (!localStorage.getItem('labcast_theme')) {
        applyTheme(e.matches ? 'dark' : 'light');
      }
    });
  }

  // ===== 4. Toast Notifications =====
  function dismissToast(toast) {
    if (!toast || !toast.isConnected) return;
    toast.classList.add('dismissing');
    toast.addEventListener('animationend', function () {
      toast.remove();
    }, { once: true });
    setTimeout(function () {
      if (toast.isConnected) {
        toast.remove();
      }
    }, 350);
  }

  document.querySelectorAll('.toast').forEach(function (toast) {
    var dismissBtn = toast.querySelector('.toast__dismiss');
    if (dismissBtn) {
      dismissBtn.addEventListener('click', function () {
        dismissToast(toast);
      });
    }
    setTimeout(function () {
      if (toast.parentNode) {
        dismissToast(toast);
      }
    }, 5000);
  });

  // ===== 5. Navigation Scroll Effect & Mobile Menu =====
  var nav = document.querySelector('.landing-nav');
  if (nav) {
    window.addEventListener('scroll', function () {
      nav.classList.toggle('scrolled', window.scrollY > 10);
    });
  }

  var navToggle = document.querySelector('.landing-nav__toggle');
  var navLinks = document.querySelector('.landing-nav__links');
  if (navToggle && navLinks) {
    navToggle.addEventListener('click', function () {
      navLinks.classList.toggle('open');
      var isOpen = navLinks.classList.contains('open');
      navToggle.setAttribute('aria-expanded', isOpen);
    });

    navLinks.querySelectorAll('a').forEach(function (link) {
      link.addEventListener('click', function () {
        navLinks.classList.remove('open');
        navToggle.setAttribute('aria-expanded', 'false');
      });
    });
  }

  // ===== 6. Smooth Scroll for In-Page Anchors =====
  document.querySelectorAll('a[href^="#"]').forEach(function (anchor) {
    anchor.addEventListener('click', function (e) {
      var targetId = this.getAttribute('href');
      if (targetId === '#') return;
      var target = document.querySelector(targetId);
      if (target) {
        e.preventDefault();
        target.scrollIntoView({ behavior: 'smooth', block: 'center' });
        if (targetId === '#auth' && authPanel) {
          authPanel.style.boxShadow = '0 0 0 3px rgba(37, 99, 235, 0.25), ' + getComputedStyle(authPanel).boxShadow;
          setTimeout(function () {
            authPanel.style.boxShadow = '';
          }, 1500);
        }
      }
    });
  });
});
