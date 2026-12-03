// SPDX-License-Identifier: MIT
// SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
// Share one terminal and its scrollback between the guest PTY and WASM runs.

(() => {
  function programText(value) {
    return value.replace(/\x1b\[[\d:;]*m|[\x00-\x07\x0b\x0c\x0e-\x1f\x7f-\x9f]/g,
      (part) => part.length === 1 ? "" : part,
    ).replace(/\r?\n/g, "\r\n");
  }

  function create(panel, base) {
    const host = panel.querySelector(".console-output");
    const status = panel.querySelector("[data-linux-status]");
    let terminal;
    let fitAddon;
    let resizeObserver;
    let themeObserver;
    let loading;
    let worker;
    let starting = false;
    let disposed = false;
    let shellReady = false;
    let pendingOutput;
    let finishPaint;
    let queue = Promise.resolve();
    let foreground;

    function theme() {
      const style = getComputedStyle(host);
      return {background: style.backgroundColor, foreground: style.color, cursor: style.color};
    }

    function fit() {
      if (host.clientWidth && host.clientHeight) fitAddon?.fit();
    }

    function load() {
      loading ??= Promise.all([
        import(`${base}vendor/terminal/xterm/xterm.mjs`),
        import(`${base}vendor/terminal/xterm/addon-fit.mjs`),
      ]).then(([{Terminal}, {FitAddon}]) => {
        if (disposed) return;
        terminal = new Terminal({
          fontFamily: getComputedStyle(host).getPropertyValue("--font-mono").trim(),
          fontSize: 13,
          minimumContrastRatio: 4.5,
          theme: theme(),
          scrollback: 3000,
        });
        fitAddon = new FitAddon();
        terminal.loadAddon(fitAddon);
        terminal.open(host);
        terminal.textarea.setAttribute("aria-label", "Linux terminal input");
        terminal.attachCustomKeyEventHandler((event) =>
          !(event.key === "Enter" && (event.ctrlKey || event.metaKey)),
        );
        terminal.onData((value) => {
          if (foreground) {
            if (value === "\x03" || value === "\x1b") foreground.stop();
            if (value === "\x0c") clear();
          } else if (shellReady) {
            worker.postMessage({type: "input", value});
          }
        });
        terminal.onBinary((value) => {
          if (shellReady && !foreground) {
            worker.postMessage({type: "input", value: Uint8Array.from(value, (c) => c.charCodeAt(0))});
          }
        });
        terminal.onResize((size) => worker?.postMessage({type: "resize", size}));
        resizeObserver = new ResizeObserver(fit);
        resizeObserver.observe(host);
        themeObserver = new MutationObserver(() => {
          if (terminal) terminal.options.theme = theme();
        });
        themeObserver.observe(document.documentElement, {attributeFilter: ["data-theme"]});
        document.fonts.ready.then(fit);
        fit();
      });
      return loading;
    }

    function schedule(action) {
      queue = queue.then(async () => {
        if (disposed) return;
        await load();
        if (!disposed) await action();
      }).catch(() => {
        if (!disposed) status.textContent = "Terminal display could not load. Reload to try again.";
      });
    }

    function paint(data) {
      if (disposed) return Promise.resolve();
      return new Promise((resolve) => {
        finishPaint = () => {
          finishPaint = undefined;
          resolve();
        };
        terminal.write(data, finishPaint);
      });
    }

    function paintShell(source, bytes) {
      schedule(async () => {
        if (source !== worker) return;
        await paint(bytes);
        if (source === worker) source.postMessage({type: "painted"});
      });
    }

    function stopShell(source, message) {
      if (source !== worker) return;
      source.terminate();
      worker = undefined;
      shellReady = false;
      pendingOutput = undefined;
      status.textContent = message;
      if (!foreground) {
        schedule(() => terminal.buffer.active.type === "alternate" ? paint("\x1b[?1049l") : undefined);
      }
    }

    async function startShell() {
      if (disposed || worker || starting) return;
      if (typeof WebAssembly.Suspending !== "function" || typeof WebAssembly.promising !== "function") {
        status.textContent = "Linux requires a browser with WebAssembly JSPI support.";
        return;
      }
      starting = true;
      status.textContent = "Starting Alpine…";
      try {
        await load();
        if (disposed) return;
        const source = new Worker(`${base}js/workers/linux_terminal.js`, {type: "module"});
        worker = source;
        source.onmessage = ({data}) => {
          if (source !== worker) return;
          if (data.type === "ready") {
            shellReady = true;
            status.textContent = "";
          } else if (data.type === "output") {
            if (foreground) pendingOutput = data.bytes;
            else paintShell(source, data.bytes);
          } else if (data.type === "exit") {
            stopShell(source, "Linux session ended.");
          } else if (data.type === "error") {
            stopShell(source, `Linux could not run: ${data.message}`);
          }
        };
        source.onerror = () => stopShell(source, "Could not load the Linux worker.");
        source.postMessage({
          type: "start", size: {cols: terminal.cols, rows: terminal.rows},
          networkPath: panel.dataset.networkPath,
        });
      } catch (error) {
        if (!disposed) status.textContent = `Linux could not start: ${error.message}`;
      } finally {
        starting = false;
      }
    }

    function focus() {
      if (!disposed) load().then(() => terminal?.focus()).catch(() => {});
    }

    function clear() {
      if (foreground) foreground.batch = undefined;
      schedule(() => terminal.clear());
    }

    panel.addEventListener("keydown", (event) => {
      if (event.target.classList.contains("term-input") && event.ctrlKey && event.key === "l") {
        event.preventDefault();
        clear();
      }
    });

    function begin(stop) {
      if (!disposed) foreground = {stop, hasOutput: false};
    }

    function prepareOutput(run) {
      schedule(async () => {
        run.fullscreen = terminal.buffer.active.type === "alternate";
        if (run.fullscreen) await paint("\x1b[?1049l");
        if (disposed) return;
        const buffer = terminal.buffer.active;
        const cursorLine = buffer.baseY + buffer.cursorY;
        let first = cursorLine;
        let last = cursorLine;
        while (first && buffer.getLine(first)?.isWrapped) first--;
        while (buffer.getLine(last + 1)?.isWrapped) last++;
        run.shellLine = "";
        for (let line = first; line <= last; line++) {
          run.shellLine += buffer.getLine(line)?.translateToString(line === last) || "";
        }
        run.shellRowsBelowCursor = last - cursorLine;
        run.shellColumn = buffer.cursorX;
        await paint(run.shellLine ? "\x1b[0m\r\n" : "\x1b[0m\r");
      });
    }

    function output(value, error = false) {
      if (!foreground || !value) return;
      const run = foreground;
      const text = programText(value);
      if (!text) return;
      if (!run.hasOutput) {
        run.hasOutput = true;
        prepareOutput(run);
      }
      run.textEndedWithLine = text.endsWith("\n");
      const chunk = error ? `\x1b[31m${text}\x1b[0m` : text;
      if (run.batch) {
        run.batch.push(chunk);
        return;
      }
      const batch = [chunk];
      run.batch = batch;
      schedule(() => {
        if (run.batch === batch) run.batch = undefined;
        return paint(batch.join(""));
      });
    }

    function end() {
      if (!foreground) return;
      const run = foreground;
      foreground = undefined;
      if (run.hasOutput) {
        schedule(async () => {
          await paint(run.textEndedWithLine ? "\x1b[0m" : "\x1b[0m\r\n");
          if (run.fullscreen && worker) {
            await paint("\x1b[?1049h");
            worker?.postMessage({type: "redraw"});
          } else if (run.shellLine) {
            const up = run.shellRowsBelowCursor ? `\x1b[${run.shellRowsBelowCursor}A` : "";
            const right = run.shellColumn ? `\x1b[${run.shellColumn}C` : "";
            await paint(`${run.shellLine}\r${up}${right}`);
          }
        });
      }
      if (pendingOutput) {
        paintShell(worker, pendingOutput);
        pendingOutput = undefined;
      }
    }

    function result(details) {
      output(details.stdout);
      output(details.stderr, true);
      for (const note of details.diagnostics) {
        output(`${note.severity}${note.line ? ` · Line ${note.line}` : ""}: ${note.message}\n`,
          note.severity === "error");
      }
      if (details.status === "cancelled") {
        output("^C\n");
      } else if (details.message && !details.stderr && !details.diagnostics.length) {
        output(`${details.message}\n`, true);
      }
      end();
    }

    function dispose() {
      if (disposed) return;
      disposed = true;
      visibilityObserver.disconnect();
      resizeObserver?.disconnect();
      themeObserver?.disconnect();
      worker?.terminate();
      worker = undefined;
      shellReady = false;
      pendingOutput = undefined;
      foreground = undefined;
      finishPaint?.();
      terminal?.dispose();
      terminal = undefined;
      fitAddon = undefined;
      status.textContent = "";
      host.replaceChildren();
    }

    const visibilityObserver = new IntersectionObserver((entries) => {
      if (entries.at(-1).intersectionRatio > 0) startShell();
    }, {threshold: 0.01});
    visibilityObserver.observe(host);
    window.addEventListener("pagehide", dispose, {once: true});
    window.addEventListener("pageshow", (event) => {
      if (event.persisted) location.reload();
    });
    return {begin, output, end, result, focus, dispose};
  }

  window.BrowserTerminal = {create};
})();
