// SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
// Monaco editor integration, split-view resizing, and client-side code runner.

/* global require, monaco */

(function initEditorWorkspace() {
  const workspace = document.getElementById("student-workspace");
  if (!workspace) return;

  const videoPane = document.getElementById("workspace-video-pane");
  const editorPane = document.getElementById("workspace-editor-pane");
  const gutter = document.getElementById("workspace-gutter");
  const langSelect = document.getElementById("code-language");
  const runBtn = document.getElementById("btn-run-code");
  const runStatus = document.getElementById("run-status");
  const consoleOutput = document.getElementById("console-output");
  const clearConsoleBtn = document.getElementById("btn-clear-console");

  const collapseVideoBtn = document.getElementById("btn-collapse-video");
  const collapseEditorBtn = document.getElementById("btn-collapse-editor");
  const gutterRestoreBtn = document.getElementById("gutter-restore-btn");
  const gutterRestoreIcon = document.getElementById("gutter-restore-icon");

  const STARTER_CODE = {
    python: `# Python 3\nprint("Hello from LabCast!")\n\nfor i in range(1, 6):\n    print(f"Step {i}")\n`,
    c: `#include <stdio.h>\n\nint main() {\n    printf("Hello from LabCast C!\\n");\n    for (int i = 1; i <= 5; i++) {\n        printf("Step %d\\n", i);\n    }\n    return 0;\n}\n`,
    cpp: `#include <iostream>\n\nint main() {\n    std::cout << "Hello from LabCast C++!" << std::endl;\n    for (int i = 1; i <= 5; i++) {\n        std::cout << "Step " << i << std::endl;\n    }\n    return 0;\n}\n`,
    java: `public class Main {\n    public static void main(String[] args) {\n        System.out.println("Hello from LabCast Java!");\n        for (int i = 1; i <= 5; i++) {\n            System.out.println("Step " + i);\n        }\n    }\n}\n`,
  };

  const COMPILER_SPECS = {
    python: {
      name: "Python runtime",
      file: "python.min.js",
      url: "/static/vendor/compilers/python.min.js",
      estimatedBytes: 1148278,
    },
    c: {
      name: "C compiler",
      file: "c.wasm.js",
      url: "/static/vendor/compilers/c.wasm.js",
      estimatedBytes: 818479,
    },
    cpp: {
      name: "C++ compiler",
      file: "cpp.min.js",
      url: "/static/vendor/compilers/cpp.min.js",
      estimatedBytes: 5200,
    },
    java: {
      name: "Java runtime",
      file: "java.min.js",
      url: "/static/vendor/compilers/java.min.js",
      estimatedBytes: 3100,
    },
  };

  let monacoInstance = null;
  let codeWorker = null;
  let activeExecutionId = 0;
  let executionTimeoutTimer = null;

  // ---------------------------------------------------------------------------
  // Local storage helpers
  // ---------------------------------------------------------------------------
  function getSavedCode(lang) {
    return localStorage.getItem(`labcast_code_${lang}`) || STARTER_CODE[lang] || "";
  }

  function saveCode(lang, code) {
    try {
      localStorage.setItem(`labcast_code_${lang}`, code);
    } catch (_) {}
  }

  // ---------------------------------------------------------------------------
  // Monaco Initialization
  // ---------------------------------------------------------------------------
  function getMonacoTheme() {
    const theme = document.documentElement.getAttribute("data-theme") || "light";
    return theme === "dark" ? "vs-dark" : "vs";
  }

  function setupMonaco() {
    const initialLang = langSelect.value || "python";
    const initialCode = getSavedCode(initialLang);

    require.config({ paths: { vs: "/static/vendor/monaco/vs" } });

    require(["vs/editor/editor.main"], function () {
      const container = document.getElementById("monaco-host");
      if (!container) return;

      monacoInstance = monaco.editor.create(container, {
        value: initialCode,
        language: initialLang === "c" || initialLang === "cpp" ? "cpp" : initialLang,
        theme: getMonacoTheme(),
        automaticLayout: true,
        fontSize: 14,
        fontFamily: "'JetBrains Mono', monospace",
        minimap: { enabled: false },
        lineNumbers: "on",
        scrollBeyondLastLine: false,
        roundedSelection: true,
        tabSize: 4,
      });
      window.monacoInstance = monacoInstance;

      // Save code changes to local storage on edit
      monacoInstance.onDidChangeModelContent(() => {
        saveCode(langSelect.value, monacoInstance.getValue());
      });

      // Keyboard shortcut: Ctrl+Enter or Cmd+Enter to run
      monacoInstance.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.Enter, () => {
        executeCode();
      });

      // Observe theme changes on html tag
      const observer = new MutationObserver(() => {
        if (monacoInstance) {
          monaco.editor.setTheme(getMonacoTheme());
        }
      });
      observer.observe(document.documentElement, {
        attributes: true,
        attributeFilter: ["data-theme"],
      });
    });
  }

  // Language dropdown change
  if (langSelect) {
    langSelect.addEventListener("change", () => {
      const lang = langSelect.value;
      if (!monacoInstance) return;
      const model = monacoInstance.getModel();
      if (model) {
        monaco.editor.setModelLanguage(model, lang === "c" || lang === "cpp" ? "cpp" : lang);
      }
      monacoInstance.setValue(getSavedCode(lang));
    });
  }

  // ---------------------------------------------------------------------------
  // Worker Execution & On-Demand Compiler Downloader
  // ---------------------------------------------------------------------------
  function formatBytes(bytes) {
    if (!bytes || bytes <= 0) return "0 KB";
    if (bytes >= 1048576) {
      return (bytes / 1048576).toFixed(1) + " MB";
    }
    return Math.round(bytes / 1024) + " KB";
  }

  async function isCompilerCached(spec) {
    if (!spec) return true;
    try {
      if ("caches" in window) {
        const cache = await caches.open("labcast-compilers-v1");
        const match = await cache.match(spec.url);
        if (match) return true;
      }
      if (localStorage.getItem("labcast_cached_" + spec.file) === "true") {
        return true;
      }
    } catch (_) {}
    return false;
  }

  async function downloadCompilerWithProgress(spec, currentId) {
    if (!consoleOutput) return false;

    // Create progress panel container
    const panel = document.createElement("div");
    panel.className = "compiler-download-panel";
    panel.innerHTML = `
      <div class="compiler-download-header">
        <span class="compiler-download-title">
          <i class="fa-solid fa-cloud-arrow-down"></i> Downloading ${spec.name} (${spec.file})...
        </span>
        <span class="compiler-download-pct" id="compiler-download-pct">0%</span>
      </div>
      <div class="compiler-download-track">
        <div class="compiler-download-bar" id="compiler-download-bar" style="width: 0%;"></div>
      </div>
      <div class="compiler-download-stats">
        <span id="compiler-download-bytes">0 KB / ${formatBytes(spec.estimatedBytes)}</span>
        <span class="compiler-download-badge">Offline LAN Cache</span>
      </div>
    `;
    consoleOutput.appendChild(panel);

    const barEl = panel.querySelector("#compiler-download-bar");
    const pctEl = panel.querySelector("#compiler-download-pct");
    const bytesEl = panel.querySelector("#compiler-download-bytes");
    consoleOutput.scrollTop = consoleOutput.scrollHeight;

    try {
      const resp = await fetch(spec.url);
      if (!resp.ok) {
        throw new Error(`HTTP ${resp.status} ${resp.statusText}`);
      }
      const headerLen = resp.headers.get("content-length");
      const totalBytes = headerLen ? parseInt(headerLen, 10) : spec.estimatedBytes;

      const reader = resp.body ? resp.body.getReader() : null;
      const chunks = [];
      let loadedBytes = 0;

      if (reader) {
        while (true) {
          if (activeExecutionId !== currentId) {
            reader.cancel();
            return false;
          }
          const { done, value } = await reader.read();
          if (done) break;
          chunks.push(value);
          loadedBytes += value.length;

          const pct = totalBytes > 0 ? Math.min(100, Math.round((loadedBytes / totalBytes) * 100)) : 100;
          if (barEl) barEl.style.width = pct + "%";
          if (pctEl) pctEl.textContent = pct + "%";
          if (bytesEl) bytesEl.textContent = `${formatBytes(loadedBytes)} / ${formatBytes(totalBytes)} (${pct}%)`;
          if (runStatus) runStatus.textContent = `Downloading ${pct}%`;
        }
      } else {
        const blob = await resp.blob();
        chunks.push(new Uint8Array(await blob.arrayBuffer()));
        loadedBytes = blob.size;
      }

      if (barEl) barEl.style.width = "100%";
      if (pctEl) pctEl.textContent = "100%";
      if (bytesEl) bytesEl.textContent = `${formatBytes(loadedBytes)} / ${formatBytes(loadedBytes)} (100%)`;

      // Save into Cache API for offline persistent storage
      const finalBlob = new Blob(chunks, { type: "application/javascript" });
      if ("caches" in window) {
        try {
          const cache = await caches.open("labcast-compilers-v1");
          await cache.put(spec.url, new Response(finalBlob, {
            headers: {
              "Content-Type": "application/javascript",
              "Content-Length": String(loadedBytes),
            },
          }));
        } catch (_) {}
      }

      try {
        localStorage.setItem("labcast_cached_" + spec.file, "true");
      } catch (_) {}

      appendOutput(`[✓] ${spec.name} downloaded successfully (${formatBytes(loadedBytes)}).\n[✓] Saved to browser cache for offline LAN use.\nInitializing runtime...\n--------------------------------------------------\n`, false);
      return true;
    } catch (err) {
      appendOutput(`Download note: ${err.message || String(err)}\nUsing fallback runtime.\n`, true);
      return false;
    }
  }

  function initWorker() {
    if (codeWorker) {
      codeWorker.terminate();
    }
    codeWorker = new Worker("/static/js/workers/code_runner.js");

    codeWorker.onmessage = function (e) {
      const msg = e.data;
      if (msg.id !== activeExecutionId) return;

      if (msg.type === "stdout") {
        appendOutput(msg.text, false);
      } else if (msg.type === "stderr") {
        appendOutput(msg.text, true);
      } else if (msg.type === "done") {
        clearTimeout(executionTimeoutTimer);
        runBtn.disabled = false;
        runBtn.innerHTML = '<i class="fa-solid fa-play"></i> Run <kbd>Ctrl+Enter</kbd>';
        if (runStatus) {
          runStatus.textContent = `Completed in ${msg.durationMs}ms`;
        }
      }
    };

    codeWorker.onerror = function (err) {
      clearTimeout(executionTimeoutTimer);
      appendOutput(`Worker error: ${err.message || String(err)}\n`, true);
      runBtn.disabled = false;
      runBtn.innerHTML = '<i class="fa-solid fa-play"></i> Run <kbd>Ctrl+Enter</kbd>';
      if (runStatus) runStatus.textContent = "Error";
    };
  }

  function appendOutput(text, isErr) {
    if (!consoleOutput) return;
    if (consoleOutput.textContent === "Click 'Run' to execute code locally.") {
      consoleOutput.textContent = "";
    }
    if (isErr) {
      const span = document.createElement("span");
      span.className = "text-danger";
      span.textContent = text;
      consoleOutput.appendChild(span);
    } else {
      consoleOutput.appendChild(document.createTextNode(text));
    }
    consoleOutput.scrollTop = consoleOutput.scrollHeight;
  }

  async function executeCode() {
    if (!monacoInstance) return;
    const code = monacoInstance.getValue();
    const lang = langSelect.value;
    const spec = COMPILER_SPECS[lang];

    if (!codeWorker) initWorker();

    activeExecutionId++;
    const currentId = activeExecutionId;

    if (consoleOutput) {
      consoleOutput.textContent = "";
    }

    runBtn.disabled = true;
    runBtn.innerHTML = '<i class="fa-solid fa-rotate-right fa-spin"></i> Running…';

    const cached = await isCompilerCached(spec);
    if (!cached && spec) {
      if (runStatus) {
        runStatus.textContent = "Downloading compiler…";
      }
      await downloadCompilerWithProgress(spec, currentId);
      if (activeExecutionId !== currentId) return;
    }

    if (runStatus) {
      runStatus.textContent = "Running…";
    }

    // 10 second timeout guard against infinite loops
    clearTimeout(executionTimeoutTimer);
    executionTimeoutTimer = setTimeout(() => {
      if (activeExecutionId === currentId) {
        appendOutput("\n[Execution timed out: 10 second limit exceeded.]\n", true);
        initWorker(); // Kill frozen worker and spawn clean one
        runBtn.disabled = false;
        runBtn.innerHTML = '<i class="fa-solid fa-play"></i> Run <kbd>Ctrl+Enter</kbd>';
        if (runStatus) runStatus.textContent = "Timed out";
      }
    }, 10000);

    codeWorker.postMessage({
      id: currentId,
      language: lang,
      code: code,
      runtimeUrl: spec ? spec.url : null,
    });
  }

  if (runBtn) {
    runBtn.addEventListener("click", executeCode);
  }

  if (clearConsoleBtn && consoleOutput) {
    clearConsoleBtn.addEventListener("click", () => {
      consoleOutput.textContent = "Click 'Run' to execute code locally.";
      if (runStatus) runStatus.textContent = "";
    });
  }

  // ---------------------------------------------------------------------------
  // Resizable Split-View (Horizontal gutter dragging)
  // ---------------------------------------------------------------------------
  let isDraggingCol = false;

  function setSplitRatio(ratio) {
    const clamped = Math.max(0.2, Math.min(0.8, ratio));
    const percentLeft = (clamped * 100).toFixed(2);
    const percentRight = (100 - clamped * 100).toFixed(2);

    videoPane.style.flex = `0 0 calc(${percentLeft}% - 6px)`;
    videoPane.style.maxWidth = `calc(${percentLeft}% - 6px)`;
    editorPane.style.flex = `0 0 calc(${percentRight}% - 6px)`;
    editorPane.style.maxWidth = `calc(${percentRight}% - 6px)`;

    try {
      localStorage.setItem("labcast_editor_split", clamped.toString());
    } catch (_) {}

    if (monacoInstance) monacoInstance.layout();
  }

  // Load saved split ratio or default to 0.5
  const savedSplit = parseFloat(localStorage.getItem("labcast_editor_split") || "0.5");
  if (!isNaN(savedSplit) && window.innerWidth >= 900) {
    setSplitRatio(savedSplit);
  }

  function startColDrag(e) {
    if (window.innerWidth < 900) return;
    if (collapsedPane) return;
    isDraggingCol = true;
    document.body.classList.add("is-resizing", "is-resizing-col");
    if (e.preventDefault) e.preventDefault();
  }

  if (gutter) {
    gutter.addEventListener("mousedown", (e) => {
      if (collapsedPane) {
        restorePanes();
        e.preventDefault();
        return;
      }
      startColDrag(e);
    });
    gutter.addEventListener("touchstart", (e) => {
      if (collapsedPane) {
        restorePanes();
        e.preventDefault();
        return;
      }
      if (e.touches.length === 1) startColDrag(e.touches[0]);
    }, { passive: false });

    gutter.addEventListener("dblclick", () => {
      if (!collapsedPane) {
        setSplitRatio(0.5);
      }
    });
  }

  window.addEventListener("mousemove", (e) => {
    if (isDraggingCol) {
      const rect = workspace.getBoundingClientRect();
      const offset = e.clientX - rect.left;
      const ratio = offset / rect.width;
      setSplitRatio(ratio);
    }
  });

  window.addEventListener("touchmove", (e) => {
    if (isDraggingCol && e.touches.length === 1) {
      const rect = workspace.getBoundingClientRect();
      const offset = e.touches[0].clientX - rect.left;
      const ratio = offset / rect.width;
      setSplitRatio(ratio);
    }
  }, { passive: false });

  function endColDrag() {
    if (isDraggingCol) {
      isDraggingCol = false;
      document.body.classList.remove("is-resizing", "is-resizing-col");
      if (monacoInstance) monacoInstance.layout();
    }
  }

  window.addEventListener("mouseup", endColDrag);
  window.addEventListener("touchend", endColDrag);

  // ---------------------------------------------------------------------------
  // Resizable Console Drawer (Vertical gutter dragging)
  // ---------------------------------------------------------------------------
  const consoleGutter = document.getElementById("console-gutter");
  const consoleDrawer = document.getElementById("console-drawer");
  const consoleHeader = document.getElementById("console-header");
  const toggleConsoleBtn = document.getElementById("btn-toggle-console");
  const monacoHost = document.getElementById("monaco-host");
  let isDraggingRow = false;
  let startRowY = 0;
  let startConsoleHeight = 0;
  let startEditorPaneHeight = 0;
  const DEFAULT_CONSOLE_HEIGHT = 170;

  function updateMonacoLayout() {
    if (!monacoInstance || !monacoHost) return;
    const w = monacoHost.clientWidth;
    const h = monacoHost.clientHeight;
    if (w > 0 && h > 0) {
      monacoInstance.layout({ width: w, height: h });
    } else {
      monacoInstance.layout();
    }
  }

  function setConsoleHeight(height) {
    if (!consoleDrawer || !editorPane) return;
    const paneHeight = editorPane.clientHeight || editorPane.getBoundingClientRect().height;
    const minHeight = 32;
    const maxHeight = Math.max(minHeight + 60, paneHeight - 100);
    const clamped = Math.max(minHeight, Math.min(maxHeight, Math.round(height)));

    consoleDrawer.style.flex = `0 0 ${clamped}px`;
    consoleDrawer.style.height = `${clamped}px`;
    consoleDrawer.style.maxHeight = `${clamped}px`;

    try {
      if (clamped > 40) {
        localStorage.setItem("labcast_console_height", clamped.toString());
      }
    } catch (_) {}

    updateMonacoLayout();
  }

  const savedConsoleHeight = parseFloat(localStorage.getItem("labcast_console_height") || String(DEFAULT_CONSOLE_HEIGHT));
  if (!isNaN(savedConsoleHeight)) {
    setConsoleHeight(savedConsoleHeight);
  }

  function startRowDrag(clientY, target) {
    if (target && target.closest("button")) return;
    isDraggingRow = true;
    startRowY = clientY;
    startConsoleHeight = consoleDrawer.getBoundingClientRect().height;
    startEditorPaneHeight = editorPane.clientHeight || editorPane.getBoundingClientRect().height;
    document.body.classList.add("is-resizing", "is-resizing-row");
  }

  if (consoleGutter) {
    consoleGutter.addEventListener("mousedown", (e) => {
      startRowDrag(e.clientY, e.target);
      e.preventDefault();
    });
    consoleGutter.addEventListener("touchstart", (e) => {
      if (e.touches.length === 1) {
        startRowDrag(e.touches[0].clientY, e.target);
      }
    }, { passive: false });
    consoleGutter.addEventListener("dblclick", () => {
      setConsoleHeight(DEFAULT_CONSOLE_HEIGHT);
    });
  }

  if (consoleHeader) {
    consoleHeader.addEventListener("mousedown", (e) => {
      if (e.target.closest("button")) return;
      startRowDrag(e.clientY, e.target);
      e.preventDefault();
    });
    consoleHeader.addEventListener("touchstart", (e) => {
      if (e.target.closest("button")) return;
      if (e.touches.length === 1) {
        startRowDrag(e.touches[0].clientY, e.target);
      }
    }, { passive: false });
    consoleHeader.addEventListener("dblclick", (e) => {
      if (e.target.closest("button")) return;
      const curHeight = consoleDrawer.getBoundingClientRect().height;
      if (curHeight <= 40) {
        const saved = parseFloat(localStorage.getItem("labcast_console_height") || String(DEFAULT_CONSOLE_HEIGHT));
        setConsoleHeight(saved > 40 ? saved : DEFAULT_CONSOLE_HEIGHT);
      } else {
        setConsoleHeight(32);
      }
    });
  }

  if (toggleConsoleBtn) {
    toggleConsoleBtn.addEventListener("click", () => {
      const curHeight = consoleDrawer.getBoundingClientRect().height;
      if (curHeight <= 40) {
        const saved = parseFloat(localStorage.getItem("labcast_console_height") || String(DEFAULT_CONSOLE_HEIGHT));
        setConsoleHeight(saved > 40 ? saved : DEFAULT_CONSOLE_HEIGHT);
      } else {
        setConsoleHeight(32);
      }
    });
  }

  window.addEventListener("mousemove", (e) => {
    if (isDraggingRow) {
      const deltaY = startRowY - e.clientY;
      const minHeight = 32;
      const maxHeight = Math.max(minHeight + 60, startEditorPaneHeight - 100);
      const clamped = Math.max(minHeight, Math.min(maxHeight, Math.round(startConsoleHeight + deltaY)));
      consoleDrawer.style.flex = `0 0 ${clamped}px`;
      consoleDrawer.style.height = `${clamped}px`;
      consoleDrawer.style.maxHeight = `${clamped}px`;
      updateMonacoLayout();
    }
  });

  window.addEventListener("touchmove", (e) => {
    if (isDraggingRow && e.touches.length === 1) {
      const deltaY = startRowY - e.touches[0].clientY;
      const minHeight = 32;
      const maxHeight = Math.max(minHeight + 60, startEditorPaneHeight - 100);
      const clamped = Math.max(minHeight, Math.min(maxHeight, Math.round(startConsoleHeight + deltaY)));
      consoleDrawer.style.flex = `0 0 ${clamped}px`;
      consoleDrawer.style.height = `${clamped}px`;
      consoleDrawer.style.maxHeight = `${clamped}px`;
      updateMonacoLayout();
    }
  }, { passive: false });

  function endRowDrag() {
    if (isDraggingRow) {
      isDraggingRow = false;
      document.body.classList.remove("is-resizing", "is-resizing-row");
      const finalHeight = consoleDrawer.getBoundingClientRect().height;
      if (finalHeight > 40) {
        try {
          localStorage.setItem("labcast_console_height", Math.round(finalHeight).toString());
        } catch (_) {}
      }
      updateMonacoLayout();
    }
  }

  window.addEventListener("mouseup", endRowDrag);
  window.addEventListener("touchend", endRowDrag);

  // ---------------------------------------------------------------------------
  // Collapse and Restore Controls
  // ---------------------------------------------------------------------------
  let collapsedPane = null;

  const CHEVRON_RIGHT_SVG = '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="M9 18l6-6-6-6"/></svg>';
  const CHEVRON_LEFT_SVG = '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="M15 18l-6-6 6-6"/></svg>';

  function updateCollapseState() {
    if (collapsedPane === "video") {
      videoPane.classList.add("pane-collapsed");
      videoPane.classList.remove("pane-full");
      editorPane.classList.add("pane-full");
      editorPane.classList.remove("pane-collapsed");

      gutter.classList.add("gutter-collapsed-left");
      gutter.classList.remove("gutter-collapsed-right");

      if (gutterRestoreBtn && gutterRestoreIcon) {
        gutterRestoreIcon.innerHTML = CHEVRON_RIGHT_SVG;
        gutterRestoreBtn.title = "Restore Video";
        gutterRestoreBtn.setAttribute("aria-label", "Restore Video");
        gutterRestoreBtn.hidden = false;
      }

      if (collapseVideoBtn) {
        collapseVideoBtn.disabled = true;
      }
      if (collapseEditorBtn) {
        collapseEditorBtn.disabled = true;
        collapseEditorBtn.title = "Cannot collapse editor while video is collapsed";
      }
    } else if (collapsedPane === "editor") {
      editorPane.classList.add("pane-collapsed");
      editorPane.classList.remove("pane-full");
      videoPane.classList.add("pane-full");
      videoPane.classList.remove("pane-collapsed");

      gutter.classList.add("gutter-collapsed-right");
      gutter.classList.remove("gutter-collapsed-left");

      if (gutterRestoreBtn && gutterRestoreIcon) {
        gutterRestoreIcon.innerHTML = CHEVRON_LEFT_SVG;
        gutterRestoreBtn.title = "Restore Editor";
        gutterRestoreBtn.setAttribute("aria-label", "Restore Editor");
        gutterRestoreBtn.hidden = false;
      }

      if (collapseEditorBtn) {
        collapseEditorBtn.disabled = true;
      }
      if (collapseVideoBtn) {
        collapseVideoBtn.disabled = true;
        collapseVideoBtn.title = "Cannot collapse video while editor is collapsed";
      }
    } else {
      videoPane.classList.remove("pane-collapsed", "pane-full");
      editorPane.classList.remove("pane-collapsed", "pane-full");

      gutter.classList.remove("gutter-collapsed-left", "gutter-collapsed-right");

      if (gutterRestoreBtn) {
        gutterRestoreBtn.hidden = true;
      }

      if (collapseVideoBtn) {
        collapseVideoBtn.disabled = false;
        collapseVideoBtn.title = "Collapse video to code full screen";
      }
      if (collapseEditorBtn) {
        collapseEditorBtn.disabled = false;
        collapseEditorBtn.title = "Collapse editor for full screen video";
      }

      if (window.innerWidth >= 900) {
        const curSplit = parseFloat(localStorage.getItem("labcast_editor_split") || "0.5");
        setSplitRatio(curSplit);
      }
    }

    updateMonacoLayout();
  }

  function collapseVideo() {
    if (collapsedPane === "editor") return;
    collapsedPane = "video";
    updateCollapseState();
  }

  function collapseEditor() {
    if (collapsedPane === "video") return;
    collapsedPane = "editor";
    updateCollapseState();
  }

  function restorePanes() {
    collapsedPane = null;
    updateCollapseState();
  }

  if (collapseVideoBtn) {
    collapseVideoBtn.addEventListener("click", collapseVideo);
  }

  if (collapseEditorBtn) {
    collapseEditorBtn.addEventListener("click", collapseEditor);
  }

  if (gutterRestoreBtn) {
    gutterRestoreBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      restorePanes();
    });
  }

  // Handle window resizing
  window.addEventListener("resize", () => {
    if (window.innerWidth < 900) {
      videoPane.style.flex = "";
      videoPane.style.maxWidth = "";
      editorPane.style.flex = "";
      editorPane.style.maxWidth = "";
    } else {
      const curSplit = parseFloat(localStorage.getItem("labcast_editor_split") || "0.5");
      setSplitRatio(curSplit);
    }
    if (monacoInstance) monacoInstance.layout();
  });

  // Start editor
  setupMonaco();
  initWorker();
})();
