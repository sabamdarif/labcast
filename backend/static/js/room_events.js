// SPDX-License-Identifier: MIT
// SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
// Refresh authorized room state after a server notification or reconnect.

window.watchRoom = function (url, refresh, delay = 0) {
  const source = new EventSource(url);
  let running = false;
  let pending = false;
  let timer;

  function schedule() {
    pending = true;
    if (running || timer) return;
    timer = setTimeout(async () => {
      timer = null;
      running = true;
      pending = false;
      try {
        await refresh();
      } catch (error) {
        console.warn("Room state unavailable:", error);
      } finally {
        running = false;
        if (pending) schedule();
      }
    }, delay);
  }

  source.addEventListener("change", schedule);
  source.addEventListener("error", () => {
    if (source.readyState === EventSource.CLOSED) schedule();
  });
  return () => {
    clearTimeout(timer);
    pending = false;
    source.close();
  };
};
