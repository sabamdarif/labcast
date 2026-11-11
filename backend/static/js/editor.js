// SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
// Monaco editor integration, split-view resizing, LeetCode challenge runner, and code runner.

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
  const btnStopExecution = document.getElementById("btn-stop-execution");
  let isExecuting = false;

  const collapseVideoBtn = document.getElementById("btn-collapse-video");
  const collapseEditorBtn = document.getElementById("btn-collapse-editor");
  const gutterRestoreBtn = document.getElementById("gutter-restore-btn");
  const gutterRestoreIcon = document.getElementById("gutter-restore-icon");

  const downloadOverlay = document.getElementById("compiler-download-overlay");
  const downloadCompilerIcon = document.getElementById(
    "download-compiler-icon",
  );
  const downloadTitleText = document.getElementById("download-title-text");
  const downloadCompilerName = document.getElementById(
    "download-compiler-name",
  );
  const downloadCompilerFile = document.getElementById(
    "download-compiler-file",
  );
  const downloadCompilerFileWrapper = document.getElementById(
    "download-compiler-file-wrapper",
  );
  const downloadBar = document.getElementById("compiler-download-bar");
  const downloadPct = document.getElementById("compiler-download-pct");
  const downloadBytes = document.getElementById("compiler-download-bytes");
  const compilerDownloadBadge = document.getElementById(
    "compiler-download-badge",
  );

  const STARTER_CODE = {
    python: `# Python 3\nprint("Hello from LabCast!")\n\nfor i in range(1, 6):\n    print(f"Step {i}")\n`,
    c: `#include <stdio.h>\n\nint main() {\n    printf("Hello from LabCast C!\\n");\n    for (int i = 1; i <= 5; i++) {\n        printf("Step %d\\n", i);\n    }\n    return 0;\n}\n`,
    cpp: `#include <iostream>\n\nint main() {\n    std::cout << "Hello from LabCast C++!" << std::endl;\n    for (int i = 1; i <= 5; i++) {\n        std::cout << "Step " << i << std::endl;\n    }\n    return 0;\n}\n`,
    java: `public class Main {\n    public static void main(String[] args) {\n        System.out.println("Hello from LabCast Java!");\n        for (int i = 1; i <= 5; i++) {\n            System.out.println("Step " + i);\n        }\n    }\n}\n`,
  };

  const COMPILER_SPECS = {
    python: {
      name: "Pyodide Python 3 runtime",
      file: "pyodide.asm.wasm",
      url: "/static/vendor/compilers/pyodide/pyodide.asm.wasm",
      estimatedBytes: 10170000,
    },
    c: {
      name: "Clang C compiler",
      file: "clang",
      url: "/static/vendor/compilers/clang/clang",
      estimatedBytes: 35750000,
    },
    cpp: {
      name: "Clang C++ compiler",
      file: "clang",
      url: "/static/vendor/compilers/clang/clang",
      estimatedBytes: 35750000,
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

  const T = window.LabCastTypes || {};
  const LD = window.LeetCodeDrawer || {};
  const TE = window.TestEvaluator || {};

  let activeQuestion = window.INITIAL_ACTIVE_QUESTION || null;
  let currentMode = "scratchpad";
  let activeTestcaseIndex = 0;
  let activeResultCaseIndex = 0;
  let lastChallengeResults = [];

  const tabBtnStream = document.getElementById("tab-btn-stream");
  const tabBtnChallenge = document.getElementById("tab-btn-challenge");
  const challengeTabTitle = document.getElementById("challenge-tab-title");
  const btnTogglePip = document.getElementById("btn-toggle-pip");
  const videoContainer = document.getElementById("video-container");
  const challengeSpecsContainer = document.getElementById(
    "challenge-specs-container",
  );
  const challengeMarkdownView = document.getElementById(
    "challenge-markdown-view",
  );
  const challengeSampleCasesContainer = document.getElementById(
    "challenge-sample-cases-container",
  );
  const floatingPipContainer = document.getElementById(
    "floating-pip-container",
  );
  const btnCloseFloatingPip = document.getElementById("btn-close-floating-pip");

  const editorModeToggle = document.getElementById("editor-mode-toggle");
  const btnModeScratchpad = document.getElementById("btn-mode-scratchpad");
  const btnModeChallenge = document.getElementById("btn-mode-challenge");
  const btnSubmitSolution = document.getElementById("btn-submit-solution");
  const btnResetCode = document.getElementById("btn-reset-code");

  const scratchpadConsoleView = document.getElementById(
    "scratchpad-console-view",
  );
  const leetcodeDrawerHost = document.getElementById("leetcode-drawer-host");
  const tabTestcaseBtn = document.getElementById("tab-btn-testcase");
  const tabResultsBtn = document.getElementById("tab-btn-test-results");
  const drawerTestcase = document.getElementById("drawer-tab-testcase");
  const drawerResults = document.getElementById("drawer-tab-results");
  const testcaseTabsContainer = document.getElementById(
    "testcase-tabs-container",
  );
  const testcaseParamsDisplay = document.getElementById(
    "testcase-params-display",
  );
  const resultStatusBanner = document.getElementById("result-status-banner");
  const resultCaseTabsContainer = document.getElementById(
    "result-case-tabs-container",
  );
  const resultCaseDetail = document.getElementById("result-case-detail");

  function getSavedCode(lang) {
    return (
      localStorage.getItem(`labcast_code_${lang}`) || STARTER_CODE[lang] || ""
    );
  }

  function saveCode(lang, code) {
    try {
      localStorage.setItem(`labcast_code_${lang}`, code);
    } catch (_) {}
  }

  function getRoomId() {
    if (typeof ROOM_ID !== "undefined" && ROOM_ID) return String(ROOM_ID);
    if (window.ROOM_ID) return String(window.ROOM_ID);
    const m = window.location.pathname.match(/\/(?:classes\/)?(\d+)/);
    return m ? m[1] : "";
  }

  function getChallengeCode(q, lang) {
    if (!q) return "";
    const key = `labcast_class_${getRoomId()}_q${q.id}_${lang}`;
    const saved = localStorage.getItem(key);
    if (saved) return saved;
    if (q.submitted_code && q.submitted_language === lang)
      return q.submitted_code;
    return T.getQuestionStarterCode ? T.getQuestionStarterCode(q, lang) : "";
  }

  function saveChallengeCode(qId, lang, code) {
    if (!qId) return;
    try {
      localStorage.setItem(
        `labcast_class_${getRoomId()}_q${qId}_${lang}`,
        code,
      );
    } catch (_) {}
  }

  function getMonacoTheme() {
    const theme =
      document.documentElement.getAttribute("data-theme") || "light";
    return theme === "dark" ? "vs-dark" : "vs";
  }

  function setupMonaco() {
    const initialLang = langSelect.value || "python";
    const initialCode =
      currentMode === "challenge" && activeQuestion
        ? getChallengeCode(activeQuestion, initialLang)
        : getSavedCode(initialLang);

    require.config({ paths: { vs: "/static/vendor/monaco/vs" } });

    require(["vs/editor/editor.main"], function () {
      const container = document.getElementById("monaco-host");
      if (!container) return;

      monacoInstance = monaco.editor.create(container, {
        value: initialCode,
        language:
          initialLang === "c" || initialLang === "cpp" ? "cpp" : initialLang,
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

      monacoInstance.onDidChangeModelContent(() => {
        if (currentMode === "challenge" && activeQuestion) {
          saveChallengeCode(
            activeQuestion.id,
            langSelect.value,
            monacoInstance.getValue(),
          );
        } else {
          saveCode(langSelect.value, monacoInstance.getValue());
        }
      });

      monacoInstance.addCommand(
        monaco.KeyMod.CtrlCmd | monaco.KeyCode.Enter,
        () => {
          if (currentMode === "challenge" && activeQuestion) {
            runChallengeTests();
          } else {
            executeCode();
          }
        },
      );

      monacoInstance.addCommand(
        monaco.KeyMod.CtrlCmd | monaco.KeyMod.Shift | monaco.KeyCode.Enter,
        () => {
          if (currentMode === "challenge" && activeQuestion) {
            submitChallengeSolution();
          }
        },
      );

      monacoInstance.onKeyDown((e) => {
        if ((e.ctrlKey || e.metaKey) && e.keyCode === monaco.KeyCode.KeyC) {
          if (isExecuting && monacoInstance.getSelection().isEmpty()) {
            e.preventDefault();
            e.stopPropagation();
            stopExecution("interrupted");
          }
        }
      });

      const observer = new MutationObserver(() => {
        if (monacoInstance) {
          monaco.editor.setTheme(getMonacoTheme());
        }
      });
      observer.observe(document.documentElement, {
        attributes: true,
        attributeFilter: ["data-theme"],
      });

      if (activeQuestion) {
        handleQuestionPublished(activeQuestion, true);
      }
    });
  }

  if (langSelect) {
    langSelect.addEventListener("change", () => {
      const lang = langSelect.value;
      if (!monacoInstance) return;
      const model = monacoInstance.getModel();
      if (model) {
        monaco.editor.setModelLanguage(
          model,
          lang === "c" || lang === "cpp" ? "cpp" : lang,
        );
      }
      if (currentMode === "challenge" && activeQuestion) {
        monacoInstance.setValue(getChallengeCode(activeQuestion, lang));
      } else {
        monacoInstance.setValue(getSavedCode(lang));
      }
    });
  }

  function formatBytes(bytes) {
    if (!bytes || bytes <= 0) return "0 KB";
    if (bytes >= 1048576) {
      return (bytes / 1048576).toFixed(1) + " MB";
    }
    return Math.round(bytes / 1024) + " KB";
  }

  function getLangDisplayName(lang) {
    if (lang === "python") return "Python 3";
    if (lang === "cpp") return "C++";
    if (lang === "c") return "C";
    if (lang === "java") return "Java";
    return (lang || "").toUpperCase();
  }

  function getLangBadge(lang) {
    if (lang === "python") return "Pyodide WebAssembly";
    if (lang === "c" || lang === "cpp") return "Clang WebAssembly";
    if (lang === "java") return "Java Runner";
    return "In-Browser Execution";
  }

  function showExecutionProgress(action, name, stageText, pct, badgeText) {
    if (!downloadOverlay) return;
    if (downloadCompilerIcon) {
      downloadCompilerIcon.className = "fa-solid fa-gear fa-spin";
    }
    if (downloadTitleText) {
      downloadTitleText.textContent = action || "Compiling & Running";
    }
    if (downloadCompilerName) {
      downloadCompilerName.textContent = name ? " " + name : "";
    }
    if (downloadCompilerFileWrapper) {
      downloadCompilerFileWrapper.style.display = "none";
    }
    if (downloadPct) {
      downloadPct.textContent = pct != null ? `${pct}%` : "";
    }
    if (downloadBar) {
      downloadBar.style.width = pct != null ? `${pct}%` : "100%";
      downloadBar.classList.add("is-animated");
    }
    if (downloadBytes) {
      downloadBytes.textContent = stageText || "Executing…";
    }
    if (compilerDownloadBadge) {
      compilerDownloadBadge.textContent = badgeText || "In-Browser Execution";
    }
    downloadOverlay.hidden = false;
  }

  function hideExecutionProgress() {
    if (!downloadOverlay) return;
    downloadOverlay.hidden = true;
    if (downloadBar) {
      downloadBar.classList.remove("is-animated");
    }
    if (downloadCompilerFileWrapper) {
      downloadCompilerFileWrapper.style.display = "";
    }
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
    if (downloadOverlay) {
      if (downloadCompilerIcon) {
        downloadCompilerIcon.className = "fa-solid fa-cloud-arrow-down";
      }
      if (downloadTitleText) {
        downloadTitleText.textContent = "Downloading";
      }
      if (downloadCompilerName) {
        downloadCompilerName.textContent = " " + spec.name;
      }
      if (downloadCompilerFile) {
        downloadCompilerFile.textContent = spec.file;
      }
      if (downloadCompilerFileWrapper) {
        downloadCompilerFileWrapper.style.display = "";
      }
      if (downloadBar) {
        downloadBar.style.width = "0%";
        downloadBar.classList.remove("is-animated");
      }
      if (downloadPct) downloadPct.textContent = "0%";
      if (downloadBytes) {
        downloadBytes.textContent = `0 KB / ${formatBytes(spec.estimatedBytes)}`;
      }
      if (compilerDownloadBadge) {
        compilerDownloadBadge.textContent = "Offline LAN Cache";
      }
      downloadOverlay.hidden = false;
    }

    try {
      const resp = await fetch(spec.url);
      if (!resp.ok) {
        throw new Error(`HTTP ${resp.status} ${resp.statusText}`);
      }
      const headerLen = resp.headers.get("content-length");
      const totalBytes = headerLen
        ? parseInt(headerLen, 10)
        : spec.estimatedBytes;

      const reader = resp.body ? resp.body.getReader() : null;
      const chunks = [];
      let loadedBytes = 0;

      if (reader) {
        while (true) {
          if (activeExecutionId !== currentId) {
            reader.cancel();
            hideExecutionProgress();
            return false;
          }
          const { done, value } = await reader.read();
          if (done) break;
          chunks.push(value);
          loadedBytes += value.length;

          const pct =
            totalBytes > 0
              ? Math.min(100, Math.round((loadedBytes / totalBytes) * 100))
              : 100;
          if (downloadBar) downloadBar.style.width = pct + "%";
          if (downloadPct) downloadPct.textContent = pct + "%";
          if (downloadBytes) {
            downloadBytes.textContent = `${formatBytes(loadedBytes)} / ${formatBytes(totalBytes)} (${pct}%)`;
          }
          if (runStatus) runStatus.textContent = `Downloading ${pct}%`;
        }
      } else {
        const blob = await resp.blob();
        chunks.push(new Uint8Array(await blob.arrayBuffer()));
        loadedBytes = blob.size;
      }

      if (downloadBar) downloadBar.style.width = "100%";
      if (downloadPct) downloadPct.textContent = "100%";
      if (downloadBytes) {
        downloadBytes.textContent = `${formatBytes(loadedBytes)} / ${formatBytes(loadedBytes)} (100%)`;
      }

      const finalBlob = new Blob(chunks, { type: "application/javascript" });
      if ("caches" in window) {
        try {
          const cache = await caches.open("labcast-compilers-v1");
          await cache.put(
            spec.url,
            new Response(finalBlob, {
              headers: {
                "Content-Type": "application/javascript",
                "Content-Length": String(loadedBytes),
              },
            }),
          );
        } catch (_) {}
      }

      try {
        localStorage.setItem("labcast_cached_" + spec.file, "true");
      } catch (_) {}

      const lang = langSelect ? langSelect.value : "";
      showExecutionProgress(
        "Compiling & Running",
        getLangDisplayName(lang),
        "Initializing compiler environment…",
        20,
        getLangBadge(lang),
      );
      return true;
    } catch (err) {
      hideExecutionProgress();
      appendOutput(
        `Download note: ${err.message || String(err)}\nUsing fallback runtime.\n`,
        true,
      );
      return false;
    }
  }

  function getCommandLineForLanguage(lang) {
    switch (lang) {
      case "python":
        return "python3 main.py";
      case "c":
        return "gcc main.c -o main && ./main";
      case "cpp":
        return "g++ main.cpp -o main && ./main";
      case "java":
        return "javac Main.java && java Main";
      default:
        return "run";
    }
  }

  function removeTerminalCursor() {
    if (!consoleOutput) return;
    const cursors = consoleOutput.querySelectorAll(".term-cursor");
    cursors.forEach((c) => c.remove());
  }

  function appendTerminalPrompt(cmd) {
    if (!consoleOutput) return;
    removeTerminalCursor();

    const promptLines = consoleOutput.querySelectorAll(".term-prompt-line");
    const lastPrompt =
      promptLines.length > 0 ? promptLines[promptLines.length - 1] : null;

    if (lastPrompt && !lastPrompt.querySelector(".term-cmd")) {
      lastPrompt.innerHTML = `<span class="term-prompt-text">student@labcast</span>:<span class="term-prompt-path">~</span><span class="term-prompt-char">$</span> <span class="term-cmd">${escapeHtml(cmd)}</span>`;
    } else {
      const promptLine = document.createElement("div");
      promptLine.className = "term-prompt-line";
      promptLine.innerHTML = `<span class="term-prompt-text">student@labcast</span>:<span class="term-prompt-path">~</span><span class="term-prompt-char">$</span> <span class="term-cmd">${escapeHtml(cmd)}</span>`;
      consoleOutput.appendChild(promptLine);
    }
    consoleOutput.appendChild(document.createTextNode("\n"));
    consoleOutput.scrollTop = consoleOutput.scrollHeight;
  }

  function appendTerminalDone(durationMs, exitCode) {
    if (!consoleOutput) return;
    removeTerminalCursor();
    const meta = document.createElement("div");
    meta.className = "term-meta";
    meta.textContent = `[Process completed in ${durationMs}ms with exit code ${exitCode}]`;
    consoleOutput.appendChild(meta);

    const nextPrompt = document.createElement("div");
    nextPrompt.className = "term-prompt-line";
    nextPrompt.innerHTML =
      '<span class="term-prompt-text">student@labcast</span>:<span class="term-prompt-path">~</span><span class="term-prompt-char">$</span> <span class="term-cursor"></span>';
    consoleOutput.appendChild(nextPrompt);
    consoleOutput.scrollTop = consoleOutput.scrollHeight;
  }

  function appendTerminalInterrupt() {
    if (!consoleOutput) return;
    removeTerminalCursor();
    const interrupt = document.createElement("div");
    interrupt.className = "term-interrupt";
    interrupt.innerHTML = "^C<br>KeyboardInterrupt: Program stopped by user (SIGINT)";
    consoleOutput.appendChild(interrupt);

    const nextPrompt = document.createElement("div");
    nextPrompt.className = "term-prompt-line";
    nextPrompt.innerHTML =
      '<span class="term-prompt-text">student@labcast</span>:<span class="term-prompt-path">~</span><span class="term-prompt-char">$</span> <span class="term-cursor"></span>';
    consoleOutput.appendChild(nextPrompt);
    consoleOutput.scrollTop = consoleOutput.scrollHeight;
  }

  function appendTerminalCancelPrompt() {
    if (!consoleOutput) return;
    removeTerminalCursor();

    const promptLines = consoleOutput.querySelectorAll(".term-prompt-line");
    const lastPrompt =
      promptLines.length > 0 ? promptLines[promptLines.length - 1] : null;

    if (lastPrompt && !lastPrompt.querySelector(".term-cmd")) {
      lastPrompt.innerHTML =
        '<span class="term-prompt-text">student@labcast</span>:<span class="term-prompt-path">~</span><span class="term-prompt-char">$</span> <span class="term-interrupt">^C</span>';
    } else {
      const cancelLine = document.createElement("div");
      cancelLine.className = "term-prompt-line";
      cancelLine.innerHTML =
        '<span class="term-prompt-text">student@labcast</span>:<span class="term-prompt-path">~</span><span class="term-prompt-char">$</span> <span class="term-interrupt">^C</span>';
      consoleOutput.appendChild(cancelLine);
    }
    consoleOutput.appendChild(document.createTextNode("\n"));

    const nextPrompt = document.createElement("div");
    nextPrompt.className = "term-prompt-line";
    nextPrompt.innerHTML =
      '<span class="term-prompt-text">student@labcast</span>:<span class="term-prompt-path">~</span><span class="term-prompt-char">$</span> <span class="term-cursor"></span>';
    consoleOutput.appendChild(nextPrompt);
    consoleOutput.scrollTop = consoleOutput.scrollHeight;
  }

  function clearTerminal() {
    if (!consoleOutput) return;
    consoleOutput.innerHTML = "";
    const prompt = document.createElement("div");
    prompt.className = "term-prompt-line";
    prompt.innerHTML =
      '<span class="term-prompt-text">student@labcast</span>:<span class="term-prompt-path">~</span><span class="term-prompt-char">$</span> <span class="term-cursor"></span>';
    consoleOutput.appendChild(prompt);
    if (runStatus) runStatus.textContent = "";
  }

  function parseAnsi(text) {
    const escaped = escapeHtml(text);
    const ansiRegex = /\x1b\[([0-9;]*)m/g;
    let result = "";
    let lastIndex = 0;
    let openSpan = false;
    let match;

    while ((match = ansiRegex.exec(escaped)) !== null) {
      result += escaped.substring(lastIndex, match.index);
      lastIndex = ansiRegex.lastIndex;
      const codes = match[1].split(";").map((c) => parseInt(c, 10) || 0);

      if (openSpan) {
        result += "</span>";
        openSpan = false;
      }

      const classes = [];
      for (const code of codes) {
        if (code === 0) {
          // Reset
        } else if (code === 1) {
          classes.push("term-ansi-bold");
        } else if (code === 2) {
          classes.push("term-ansi-dim");
        } else if (code === 31) {
          classes.push("term-ansi-red");
        } else if (code === 32) {
          classes.push("term-ansi-green");
        } else if (code === 33) {
          classes.push("term-ansi-yellow");
        } else if (code === 34) {
          classes.push("term-ansi-blue");
        } else if (code === 35) {
          classes.push("term-ansi-magenta");
        } else if (code === 36) {
          classes.push("term-ansi-cyan");
        } else if (code === 37) {
          classes.push("term-ansi-white");
        }
      }

      if (classes.length > 0) {
        result += `<span class="${classes.join(" ")}">`;
        openSpan = true;
      }
    }

    result += escaped.substring(lastIndex);
    if (openSpan) {
      result += "</span>";
    }
    return result.replace(/\x1b\[[0-9;]*[a-zA-Z]/g, "");
  }

  function appendOutput(text, isErr) {
    if (!consoleOutput) return;
    removeTerminalCursor();

    const span = document.createElement("span");
    if (isErr) {
      span.className = "text-danger";
    }
    span.innerHTML = parseAnsi(text);
    consoleOutput.appendChild(span);

    if (consoleOutput.childNodes.length > 3000) {
      while (consoleOutput.childNodes.length > 2000) {
        consoleOutput.removeChild(consoleOutput.firstChild);
      }
    }
    consoleOutput.scrollTop = consoleOutput.scrollHeight;
  }

  function stopExecution(reason) {
    if (!isExecuting) return;
    isExecuting = false;

    if (codeWorker) {
      try {
        codeWorker.terminate();
      } catch (_) {}
      codeWorker = null;
    }

    if (executionTimeoutTimer) {
      clearTimeout(executionTimeoutTimer);
      executionTimeoutTimer = null;
    }

    hideExecutionProgress();

    if (currentMode === "challenge") {
      if (typeof TE.stopAllTests === "function") {
        TE.stopAllTests();
      }
      if (resultStatusBanner) {
        resultStatusBanner.innerHTML =
          '<div class="text-xs text-danger"><i class="fa-solid fa-circle-xmark"></i> Tests stopped by user (SIGINT)</div>';
      }
      if (btnSubmitSolution) btnSubmitSolution.disabled = false;
    } else {
      appendTerminalInterrupt();
    }

    if (runBtn) {
      runBtn.disabled = false;
      runBtn.classList.remove("btn-danger");
      runBtn.classList.add("btn-primary");
      runBtn.innerHTML =
        currentMode === "challenge"
          ? '<i class="fa-solid fa-flask"></i> Run Tests <kbd>Ctrl+Enter</kbd>'
          : '<i class="fa-solid fa-play"></i> Run <kbd>Ctrl+Enter</kbd>';
    }

    if (btnStopExecution) {
      btnStopExecution.style.display = "none";
    }

    if (runStatus) {
      runStatus.textContent = "Stopped (SIGINT)";
    }

    initWorker();
  }

  function initWorker() {
    if (codeWorker) {
      codeWorker.terminate();
    }
    codeWorker = new Worker("/static/js/workers/code_runner.js");

    codeWorker.onmessage = function (e) {
      const msg = e.data;
      if (msg.id !== activeExecutionId) return;

      if (msg.type === "progress") {
        const lang = langSelect ? langSelect.value : "";
        showExecutionProgress(
          "Compiling & Running",
          getLangDisplayName(lang),
          msg.stage,
          msg.progress,
          msg.badge || getLangBadge(lang),
        );
        if (runStatus && msg.stage) {
          runStatus.textContent = msg.stage;
        }
      } else if (msg.type === "stdout") {
        hideExecutionProgress();
        appendOutput(msg.text, false);
      } else if (msg.type === "stderr") {
        hideExecutionProgress();
        appendOutput(msg.text, true);
      } else if (msg.type === "done") {
        hideExecutionProgress();
        clearTimeout(executionTimeoutTimer);
        isExecuting = false;
        if (runBtn) {
          runBtn.disabled = false;
          runBtn.classList.remove("btn-danger");
          runBtn.classList.add("btn-primary");
          runBtn.innerHTML =
            '<i class="fa-solid fa-play"></i> Run <kbd>Ctrl+Enter</kbd>';
        }
        if (btnStopExecution) {
          btnStopExecution.style.display = "none";
        }
        if (runStatus) {
          runStatus.textContent = `Completed in ${msg.durationMs}ms`;
        }
        appendTerminalDone(msg.durationMs, msg.exitCode ?? 0);
      }
    };

    codeWorker.onerror = function (err) {
      hideExecutionProgress();
      clearTimeout(executionTimeoutTimer);
      isExecuting = false;
      appendOutput(`Worker error: ${err.message || String(err)}\n`, true);
      if (runBtn) {
        runBtn.disabled = false;
        runBtn.classList.remove("btn-danger");
        runBtn.classList.add("btn-primary");
        runBtn.innerHTML =
          '<i class="fa-solid fa-play"></i> Run <kbd>Ctrl+Enter</kbd>';
      }
      if (btnStopExecution) {
        btnStopExecution.style.display = "none";
      }
      if (runStatus) runStatus.textContent = "Error";
      const nextPrompt = document.createElement("div");
      nextPrompt.className = "term-prompt-line";
      nextPrompt.innerHTML =
        '<span class="term-prompt-text">student@labcast</span>:<span class="term-prompt-path">~</span><span class="term-prompt-char">$</span> <span class="term-cursor"></span>';
      consoleOutput.appendChild(nextPrompt);
    };
  }

  async function executeCode() {
    if (!monacoInstance) return;
    if (isExecuting) {
      stopExecution("restart");
    }

    const code = monacoInstance.getValue();
    const lang = langSelect.value;
    const spec = COMPILER_SPECS[lang];

    if (!codeWorker) initWorker();

    activeExecutionId++;
    const currentId = activeExecutionId;
    isExecuting = true;

    if (runBtn) {
      runBtn.disabled = false;
      runBtn.classList.remove("btn-primary");
      runBtn.classList.add("btn-danger");
      runBtn.innerHTML =
        '<i class="fa-solid fa-stop"></i> Stop <kbd>Ctrl+C</kbd>';
    }
    if (btnStopExecution) {
      btnStopExecution.style.display = "inline-flex";
    }

    appendTerminalPrompt(getCommandLineForLanguage(lang));

    const cached = await isCompilerCached(spec);
    if (!cached && spec) {
      if (runStatus) {
        runStatus.textContent = "Downloading compiler…";
      }
      const downloaded = await downloadCompilerWithProgress(spec, currentId);
      if (activeExecutionId !== currentId || !downloaded) {
        if (isExecuting && activeExecutionId === currentId) {
          stopExecution("download-error");
        }
        return;
      }
    } else {
      showExecutionProgress(
        "Compiling & Running",
        getLangDisplayName(lang),
        "Preparing runtime environment…",
        15,
        getLangBadge(lang),
      );
    }

    if (runStatus) {
      runStatus.textContent = "Running…";
    }

    clearTimeout(executionTimeoutTimer);
    executionTimeoutTimer = setTimeout(() => {
      if (activeExecutionId === currentId && isExecuting) {
        hideExecutionProgress();
        isExecuting = false;
        appendOutput(
          "\n[Execution timed out: 25 second limit exceeded.]\n",
          true,
        );
        initWorker();
        if (runBtn) {
          runBtn.disabled = false;
          runBtn.classList.remove("btn-danger");
          runBtn.classList.add("btn-primary");
          runBtn.innerHTML =
            '<i class="fa-solid fa-play"></i> Run <kbd>Ctrl+Enter</kbd>';
        }
        if (btnStopExecution) {
          btnStopExecution.style.display = "none";
        }
        if (runStatus) runStatus.textContent = "Timed out";

        const nextPrompt = document.createElement("div");
        nextPrompt.className = "term-prompt-line";
        nextPrompt.innerHTML =
          '<span class="term-prompt-text">student@labcast</span>:<span class="term-prompt-path">~</span><span class="term-prompt-char">$</span> <span class="term-cursor"></span>';
        consoleOutput.appendChild(nextPrompt);
      }
    }, 25000);

    codeWorker.postMessage({
      id: currentId,
      language: lang,
      code: code,
      runtimeUrl: spec ? spec.url : null,
    });
  }

  if (runBtn) {
    runBtn.addEventListener("click", () => {
      if (isExecuting) {
        stopExecution("user-click");
        return;
      }
      if (currentMode === "challenge" && activeQuestion) {
        runChallengeTests();
      } else {
        executeCode();
      }
    });
  }

  if (btnStopExecution) {
    btnStopExecution.addEventListener("click", () => {
      stopExecution("user-stop");
    });
  }

  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#039;");
  }

  window.switchDrawerTab = function (tab) {
    if (tab === "testcase") {
      if (tabTestcaseBtn) tabTestcaseBtn.classList.add("active");
      if (tabResultsBtn) tabResultsBtn.classList.remove("active");
      if (drawerTestcase) drawerTestcase.style.display = "block";
      if (drawerResults) drawerResults.style.display = "none";
    } else {
      if (tabResultsBtn) tabResultsBtn.classList.add("active");
      if (tabTestcaseBtn) tabTestcaseBtn.classList.remove("active");
      if (drawerResults) drawerResults.style.display = "block";
      if (drawerTestcase) drawerTestcase.style.display = "none";
    }
  };

  function switchLeftPane(view) {
    if (view === "challenge" && activeQuestion) {
      if (tabBtnChallenge) tabBtnChallenge.classList.add("active");
      if (tabBtnStream) tabBtnStream.classList.remove("active");
      if (videoContainer) videoContainer.style.display = "none";
      if (challengeSpecsContainer)
        challengeSpecsContainer.style.display = "block";
    } else {
      if (tabBtnStream) tabBtnStream.classList.add("active");
      if (tabBtnChallenge) tabBtnChallenge.classList.remove("active");
      if (challengeSpecsContainer)
        challengeSpecsContainer.style.display = "none";
      if (videoContainer) videoContainer.style.display = "flex";
      returnVideoFromFloatingPip();
    }
  }

  function returnVideoFromFloatingPip() {
    if (!floatingPipContainer) return;
    floatingPipContainer.style.display = "none";
    const target = document.getElementById("floating-pip-video-target");
    const videoEl = window.getLiveVideoElement
      ? window.getLiveVideoElement()
      : target
        ? target.querySelector("video")
        : null;
    if (videoEl && videoContainer && target && target.contains(videoEl)) {
      videoContainer.appendChild(videoEl);
    }
  }

  function toggleFloatingPip() {
    if (!floatingPipContainer) return;
    const isFloating = floatingPipContainer.style.display !== "none";
    const videoEl = window.getLiveVideoElement
      ? window.getLiveVideoElement()
      : videoContainer
        ? videoContainer.querySelector("video")
        : null;

    if (isFloating) {
      returnVideoFromFloatingPip();
    } else {
      if (videoEl && videoContainer) {
        const target = document.getElementById("floating-pip-video-target");
        if (target) {
          target.innerHTML = "";
          target.appendChild(videoEl);
          floatingPipContainer.style.display = "block";
        }
      }
    }
  }

  async function togglePip() {
    const videoEl = window.getLiveVideoElement
      ? window.getLiveVideoElement()
      : videoContainer
        ? videoContainer.querySelector("video")
        : null;
    if (!videoEl) return;

    if (document.pictureInPictureElement) {
      try {
        await document.exitPictureInPicture();
        return;
      } catch (_) {}
    }

    if (
      "requestPictureInPicture" in videoEl &&
      document.pictureInPictureEnabled
    ) {
      try {
        await videoEl.requestPictureInPicture();
        return;
      } catch (_) {
      }
    }

    toggleFloatingPip();
  }

  function renderChallengeSpecs() {
    if (!activeQuestion) return;
    if (challengeTabTitle) {
      challengeTabTitle.textContent = activeQuestion.title || "Challenge";
    }
    if (challengeMarkdownView) {
      if (typeof marked !== "undefined" && marked.parse) {
        challengeMarkdownView.innerHTML = marked.parse(
          activeQuestion.description_markdown || "",
        );
      } else {
        challengeMarkdownView.textContent =
          activeQuestion.description_markdown || "";
      }
    }
    if (challengeSampleCasesContainer) {
      challengeSampleCasesContainer.innerHTML = "";
      const testCases = (activeQuestion.test_cases || []).filter(
        (tc) => !tc.is_hidden,
      );
      if (testCases.length === 0) {
        challengeSampleCasesContainer.innerHTML =
          "<p class='text-xs text-muted'>No public test cases provided.</p>";
      } else {
        testCases.forEach((tc, idx) => {
          const card = document.createElement("div");
          card.className = "testcase-result-card";
          let inner = `<strong>Example ${idx + 1}:</strong><br>`;
          if (activeQuestion.takes_input !== false) {
            const params = activeQuestion.parameters || [];
            if (params.length === 0) {
              inner += `<span class="text-muted">Input:</span> <code>${escapeHtml(tc.input_data || "(none)")}</code><br>`;
            } else {
              const paramParts = params.map((p) => {
                const val =
                  tc.input_params && tc.input_params[p.name] !== undefined
                    ? tc.input_params[p.name]
                    : "";
                return `${escapeHtml(p.name)} = ${escapeHtml(val)}`;
              });
              inner += `<span class="text-muted">Input:</span> <code>${paramParts.join(", ")}</code><br>`;
            }
          }
          inner += `<span class="text-muted">Output:</span> <code>${escapeHtml(tc.expected_output || "")}</code>`;
          card.innerHTML = inner;
          challengeSampleCasesContainer.appendChild(card);
        });
      }
    }
  }

  function renderDrawerTestcases() {
    if (LD && LD.renderTestcaseDrawer) {
      LD.renderTestcaseDrawer(
        testcaseTabsContainer,
        testcaseParamsDisplay,
        activeQuestion,
        activeTestcaseIndex,
        (newIdx) => {
          activeTestcaseIndex = newIdx;
          renderDrawerTestcases();
        },
      );
    }
  }

  function setChallengeMode(mode) {
    currentMode = mode;
    const lang = langSelect ? langSelect.value : "python";

    if (mode === "challenge") {
      if (btnModeChallenge) btnModeChallenge.classList.add("active");
      if (btnModeScratchpad) btnModeScratchpad.classList.remove("active");
      if (btnSubmitSolution) btnSubmitSolution.style.display = "";
      if (btnResetCode) btnResetCode.style.display = "";
      if (runBtn && !isExecuting) {
        runBtn.innerHTML =
          '<i class="fa-solid fa-flask"></i> Run Tests <kbd>Ctrl+Enter</kbd>';
      }
      if (scratchpadConsoleView) scratchpadConsoleView.style.display = "none";
      if (leetcodeDrawerHost) leetcodeDrawerHost.style.display = "block";

      if (monacoInstance && activeQuestion) {
        monacoInstance.setValue(getChallengeCode(activeQuestion, lang));
      }
      renderDrawerTestcases();
    } else {
      if (btnModeScratchpad) btnModeScratchpad.classList.add("active");
      if (btnModeChallenge) btnModeChallenge.classList.remove("active");
      if (btnSubmitSolution) btnSubmitSolution.style.display = "none";
      if (btnResetCode) btnResetCode.style.display = "none";
      if (runBtn && !isExecuting) {
        runBtn.innerHTML =
          '<i class="fa-solid fa-play"></i> Run <kbd>Ctrl+Enter</kbd>';
      }
      if (leetcodeDrawerHost) leetcodeDrawerHost.style.display = "none";
      if (scratchpadConsoleView) scratchpadConsoleView.style.display = "flex";

      if (monacoInstance) {
        monacoInstance.setValue(getSavedCode(lang));
      }
    }
    updateMonacoLayout();
  }

  function runChallengeTests(onComplete) {
    if (!activeQuestion || !monacoInstance) return;

    isExecuting = true;
    window.switchDrawerTab("results");
    if (resultStatusBanner) {
      resultStatusBanner.innerHTML =
        '<div class="text-xs text-muted"><i class="fa-solid fa-rotate-right fa-spin"></i> Running test cases...</div>';
    }
    if (runStatus) runStatus.textContent = "Testing…";
    if (runBtn) {
      runBtn.disabled = false;
      runBtn.classList.remove("btn-primary");
      runBtn.classList.add("btn-danger");
      runBtn.innerHTML =
        '<i class="fa-solid fa-stop"></i> Stop <kbd>Ctrl+C</kbd>';
    }
    if (btnStopExecution) {
      btnStopExecution.style.display = "inline-flex";
    }
    if (btnSubmitSolution) btnSubmitSolution.disabled = true;

    const code = monacoInstance.getValue();
    const lang = langSelect ? langSelect.value : "python";

    TE.runAllTests({
      question: activeQuestion,
      code: code,
      language: lang,
      onAllDone: (results, allPassed, durationMs) => {
        isExecuting = false;
        lastChallengeResults = results;
        activeResultCaseIndex = 0;
        if (runBtn) {
          runBtn.disabled = false;
          runBtn.classList.remove("btn-danger");
          runBtn.classList.add("btn-primary");
          runBtn.innerHTML =
            '<i class="fa-solid fa-flask"></i> Run Tests <kbd>Ctrl+Enter</kbd>';
        }
        if (btnStopExecution) {
          btnStopExecution.style.display = "none";
        }
        if (btnSubmitSolution) btnSubmitSolution.disabled = false;
        if (runStatus) {
          const passedCount = results.filter((r) => r.passed).length;
          runStatus.textContent = `${passedCount}/${results.length} passed (${durationMs}ms)`;
        }
        if (LD && LD.renderResults) {
          LD.renderResults(
            resultStatusBanner,
            resultCaseTabsContainer,
            resultCaseDetail,
            activeQuestion,
            results,
            activeResultCaseIndex,
            (newIdx) => {
              activeResultCaseIndex = newIdx;
              LD.renderResults(
                resultStatusBanner,
                resultCaseTabsContainer,
                resultCaseDetail,
                activeQuestion,
                lastChallengeResults,
                activeResultCaseIndex,
              );
            },
          );
        }
        if (typeof onComplete === "function") {
          onComplete(results, allPassed);
        }
      },
    });
  }

  function getCsrfCookie() {
    const match = document.cookie.match(/(^|;)\s*csrftoken\s*=\s*([^;]+)/);
    return match ? decodeURIComponent(match[2]) : "";
  }

  function getCsrfToken() {
    if (typeof CSRF !== "undefined" && CSRF) return CSRF;
    if (window.CSRF) return window.CSRF;
    return getCsrfCookie();
  }

  async function submitChallengeSolution() {
    if (!activeQuestion || !monacoInstance) return;
    const roomId = getRoomId();
    if (!roomId) return;

    if (btnSubmitSolution) {
      btnSubmitSolution.disabled = true;
      btnSubmitSolution.innerHTML =
        '<i class="fa-solid fa-rotate-right fa-spin"></i> Submitting…';
    }

    runChallengeTests(async (results, allPassed) => {
      const code = monacoInstance.getValue();
      const lang = langSelect ? langSelect.value : "python";
      const submitUrl = `/classes/${encodeURIComponent(roomId)}/questions/${activeQuestion.id}/submit/`;

      try {
        const resp = await fetch(submitUrl, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": getCsrfToken(),
          },
          body: JSON.stringify({
            language: lang,
            code: code,
            passed: allPassed,
            test_results: results,
          }),
        });
        const data = await resp.json();
        if (resp.ok && data.status === "ok") {
          activeQuestion.submitted_code = code;
          activeQuestion.submitted_language = lang;
          activeQuestion.submission_passed = allPassed;
          if (runStatus) {
            runStatus.textContent = allPassed
              ? "Submitted: All Passed!"
              : "Submitted";
          }
          if (btnSubmitSolution) {
            btnSubmitSolution.innerHTML = allPassed
              ? '<i class="fa-solid fa-check"></i> Solved'
              : '<i class="fa-solid fa-paper-plane"></i> Submitted';
          }
        } else {
          if (runStatus)
            runStatus.textContent = data.error || "Submission failed";
          if (btnSubmitSolution) {
            btnSubmitSolution.innerHTML =
              '<i class="fa-solid fa-paper-plane"></i> Submit';
          }
        }
      } catch (err) {
        if (runStatus)
          runStatus.textContent = "Error submitting: " + err.message;
        if (btnSubmitSolution) {
          btnSubmitSolution.innerHTML =
            '<i class="fa-solid fa-paper-plane"></i> Submit';
        }
      } finally {
        if (btnSubmitSolution) btnSubmitSolution.disabled = false;
      }
    });
  }

  function resetChallengeCode() {
    if (!activeQuestion || !monacoInstance) return;
    const lang = langSelect ? langSelect.value : "python";
    if (confirm("Reset challenge code to default starter code?")) {
      const defaultCode = T.getQuestionStarterCode
        ? T.getQuestionStarterCode(activeQuestion, lang)
        : "";
      monacoInstance.setValue(defaultCode);
      saveChallengeCode(activeQuestion.id, lang, defaultCode);
    }
  }

  function handleQuestionPublished(q, isInitial) {
    if (!q) return;
    activeQuestion = q;
    activeTestcaseIndex = 0;
    activeResultCaseIndex = 0;
    lastChallengeResults = [];

    if (tabBtnChallenge) tabBtnChallenge.style.display = "inline-flex";
    if (editorModeToggle) editorModeToggle.style.display = "inline-flex";

    renderChallengeSpecs();
    renderDrawerTestcases();

    if (!isInitial) {
      switchLeftPane("challenge");
      setChallengeMode("challenge");
    } else {
      if (q.submitted_code || q.has_submitted) {
        if (btnSubmitSolution) {
          btnSubmitSolution.innerHTML = q.submitted_passed
            ? '<i class="fa-solid fa-check"></i> Solved'
            : '<i class="fa-solid fa-paper-plane"></i> Submitted';
        }
      }
    }
  }

  function handleQuestionWithdrawn(qId) {
    if (activeQuestion && (!qId || activeQuestion.id === qId)) {
      activeQuestion = null;
      if (tabBtnChallenge) tabBtnChallenge.style.display = "none";
      if (editorModeToggle) editorModeToggle.style.display = "none";
      switchLeftPane("stream");
      setChallengeMode("scratchpad");
    }
  }

  if (tabBtnStream) {
    tabBtnStream.addEventListener("click", () => switchLeftPane("stream"));
  }
  if (tabBtnChallenge) {
    tabBtnChallenge.addEventListener("click", () =>
      switchLeftPane("challenge"),
    );
  }
  if (btnTogglePip) {
    btnTogglePip.addEventListener("click", togglePip);
  }
  if (btnCloseFloatingPip) {
    btnCloseFloatingPip.addEventListener("click", (e) => {
      e.stopPropagation();
      toggleFloatingPip();
    });
  }
  if (floatingPipContainer) {
    floatingPipContainer.addEventListener("dblclick", () => {
      toggleFloatingPip();
      switchLeftPane("stream");
    });
  }

  if (btnModeScratchpad) {
    btnModeScratchpad.addEventListener("click", () =>
      setChallengeMode("scratchpad"),
    );
  }
  if (btnModeChallenge) {
    btnModeChallenge.addEventListener("click", () =>
      setChallengeMode("challenge"),
    );
  }
  if (btnSubmitSolution) {
    btnSubmitSolution.addEventListener("click", submitChallengeSolution);
  }
  if (btnResetCode) {
    btnResetCode.addEventListener("click", resetChallengeCode);
  }

  window.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && (e.key === "c" || e.key === "C")) {
      const isMonaco = monacoInstance && monacoInstance.hasTextFocus();
      const hasMonacoSel = isMonaco && !monacoInstance.getSelection().isEmpty();
      const winSel = window.getSelection();
      const hasWinSel = winSel && winSel.toString().length > 0;

      if (hasMonacoSel || hasWinSel) {
        return;
      }

      if (isExecuting) {
        e.preventDefault();
        stopExecution("interrupted");
        return;
      }

      const activeEl = document.activeElement;
      if (
        activeEl === consoleOutput ||
        (consoleOutput && consoleOutput.contains(activeEl))
      ) {
        e.preventDefault();
        appendTerminalCancelPrompt();
        return;
      }
    }

    if ((e.ctrlKey || e.metaKey) && (e.key === "l" || e.key === "L")) {
      e.preventDefault();
      clearTerminal();
      return;
    }

    if (e.key === "Escape" && isExecuting) {
      e.preventDefault();
      stopExecution("interrupted");
      return;
    }

    if (
      (e.ctrlKey || e.metaKey) &&
      e.key === "Enter" &&
      (!monacoInstance || !monacoInstance.hasTextFocus())
    ) {
      e.preventDefault();
      if (runBtn && !runBtn.disabled) {
        runBtn.click();
      }
      return;
    }

    if (e.altKey && (e.key === "q" || e.key === "Q")) {
      e.preventDefault();
      if (!activeQuestion) return;
      const isChallengeActive =
        challengeSpecsContainer &&
        challengeSpecsContainer.style.display !== "none";
      switchLeftPane(isChallengeActive ? "stream" : "challenge");
    }
    if (e.altKey && (e.key === "p" || e.key === "P")) {
      e.preventDefault();
      togglePip();
    }
  });

  window.onLiveQuestionPublished = (q) => handleQuestionPublished(q, false);
  window.onLiveQuestionWithdrawn = (qId) => handleQuestionWithdrawn(qId);

  let isFetchingActiveQuestion = false;
  window.onClassStatusUpdate = async function (status) {
    if (!status) return;
    const activeQId = status.active_question_id;

    if (activeQId) {
      if (
        (!activeQuestion || activeQuestion.id !== activeQId) &&
        !isFetchingActiveQuestion
      ) {
        isFetchingActiveQuestion = true;
        try {
          const roomId = getRoomId();
          const url =
            typeof ACTIVE_QUESTION_API_URL !== "undefined" &&
            ACTIVE_QUESTION_API_URL
              ? ACTIVE_QUESTION_API_URL
              : window.ACTIVE_QUESTION_API_URL ||
                `/classes/${encodeURIComponent(roomId)}/questions/active/`;
          const resp = await fetch(url);
          const data = await resp.json();
          if (data.active && data.question) {
            handleQuestionPublished(data.question, false);
          }
        } catch (_) {
        } finally {
          isFetchingActiveQuestion = false;
        }
      }
    } else {
      if (activeQuestion) {
        handleQuestionWithdrawn(activeQuestion.id);
      }
    }
  };

  if (clearConsoleBtn && consoleOutput) {
    clearConsoleBtn.addEventListener("click", () => {
      clearTerminal();
    });
  }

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

  const savedSplit = parseFloat(
    localStorage.getItem("labcast_editor_split") || "0.5",
  );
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
    gutter.addEventListener(
      "touchstart",
      (e) => {
        if (collapsedPane) {
          restorePanes();
          e.preventDefault();
          return;
        }
        if (e.touches.length === 1) startColDrag(e.touches[0]);
      },
      { passive: false },
    );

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

  window.addEventListener(
    "touchmove",
    (e) => {
      if (isDraggingCol && e.touches.length === 1) {
        const rect = workspace.getBoundingClientRect();
        const offset = e.touches[0].clientX - rect.left;
        const ratio = offset / rect.width;
        setSplitRatio(ratio);
      }
    },
    { passive: false },
  );

  function endColDrag() {
    if (isDraggingCol) {
      isDraggingCol = false;
      document.body.classList.remove("is-resizing", "is-resizing-col");
      if (monacoInstance) monacoInstance.layout();
    }
  }

  window.addEventListener("mouseup", endColDrag);
  window.addEventListener("touchend", endColDrag);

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
    const paneHeight =
      editorPane.clientHeight || editorPane.getBoundingClientRect().height;
    const minHeight = 32;
    const maxHeight = Math.max(minHeight + 60, paneHeight - 100);
    const clamped = Math.max(
      minHeight,
      Math.min(maxHeight, Math.round(height)),
    );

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

  const savedConsoleHeight = parseFloat(
    localStorage.getItem("labcast_console_height") ||
      String(DEFAULT_CONSOLE_HEIGHT),
  );
  if (!isNaN(savedConsoleHeight)) {
    setConsoleHeight(savedConsoleHeight);
  }

  function startRowDrag(clientY, target) {
    if (target && target.closest("button")) return;
    isDraggingRow = true;
    startRowY = clientY;
    startConsoleHeight = consoleDrawer.getBoundingClientRect().height;
    startEditorPaneHeight =
      editorPane.clientHeight || editorPane.getBoundingClientRect().height;
    document.body.classList.add("is-resizing", "is-resizing-row");
  }

  if (consoleGutter) {
    consoleGutter.addEventListener("mousedown", (e) => {
      startRowDrag(e.clientY, e.target);
      e.preventDefault();
    });
    consoleGutter.addEventListener(
      "touchstart",
      (e) => {
        if (e.touches.length === 1) {
          startRowDrag(e.touches[0].clientY, e.target);
        }
      },
      { passive: false },
    );
    consoleGutter.addEventListener("dblclick", () => {
      setConsoleHeight(DEFAULT_CONSOLE_HEIGHT);
    });
  }

  document.querySelectorAll(".console-header").forEach((header) => {
    header.addEventListener("mousedown", (e) => {
      if (e.target.closest("button")) return;
      startRowDrag(e.clientY, e.target);
      e.preventDefault();
    });
    header.addEventListener(
      "touchstart",
      (e) => {
        if (e.target.closest("button")) return;
        if (e.touches.length === 1) {
          startRowDrag(e.touches[0].clientY, e.target);
        }
      },
      { passive: false },
    );
    header.addEventListener("dblclick", (e) => {
      if (e.target.closest("button")) return;
      const curHeight = consoleDrawer.getBoundingClientRect().height;
      if (curHeight <= 40) {
        const saved = parseFloat(
          localStorage.getItem("labcast_console_height") ||
            String(DEFAULT_CONSOLE_HEIGHT),
        );
        setConsoleHeight(saved > 40 ? saved : DEFAULT_CONSOLE_HEIGHT);
      } else {
        setConsoleHeight(32);
      }
    });
  });

  if (toggleConsoleBtn) {
    toggleConsoleBtn.addEventListener("click", () => {
      const curHeight = consoleDrawer.getBoundingClientRect().height;
      if (curHeight <= 40) {
        const saved = parseFloat(
          localStorage.getItem("labcast_console_height") ||
            String(DEFAULT_CONSOLE_HEIGHT),
        );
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
      const clamped = Math.max(
        minHeight,
        Math.min(maxHeight, Math.round(startConsoleHeight + deltaY)),
      );
      consoleDrawer.style.flex = `0 0 ${clamped}px`;
      consoleDrawer.style.height = `${clamped}px`;
      consoleDrawer.style.maxHeight = `${clamped}px`;
      updateMonacoLayout();
    }
  });

  window.addEventListener(
    "touchmove",
    (e) => {
      if (isDraggingRow && e.touches.length === 1) {
        const deltaY = startRowY - e.touches[0].clientY;
        const minHeight = 32;
        const maxHeight = Math.max(minHeight + 60, startEditorPaneHeight - 100);
        const clamped = Math.max(
          minHeight,
          Math.min(maxHeight, Math.round(startConsoleHeight + deltaY)),
        );
        consoleDrawer.style.flex = `0 0 ${clamped}px`;
        consoleDrawer.style.height = `${clamped}px`;
        consoleDrawer.style.maxHeight = `${clamped}px`;
        updateMonacoLayout();
      }
    },
    { passive: false },
  );

  function endRowDrag() {
    if (isDraggingRow) {
      isDraggingRow = false;
      document.body.classList.remove("is-resizing", "is-resizing-row");
      const finalHeight = consoleDrawer.getBoundingClientRect().height;
      if (finalHeight > 40) {
        try {
          localStorage.setItem(
            "labcast_console_height",
            Math.round(finalHeight).toString(),
          );
        } catch (_) {}
      }
      updateMonacoLayout();
    }
  }

  window.addEventListener("mouseup", endRowDrag);
  window.addEventListener("touchend", endRowDrag);

  let collapsedPane = null;

  const CHEVRON_RIGHT_SVG =
    '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="M9 18l6-6-6-6"/></svg>';
  const CHEVRON_LEFT_SVG =
    '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="M15 18l-6-6 6-6"/></svg>';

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
        collapseEditorBtn.title =
          "Cannot collapse editor while video is collapsed";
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
        collapseVideoBtn.title =
          "Cannot collapse video while editor is collapsed";
      }
    } else {
      videoPane.classList.remove("pane-collapsed", "pane-full");
      editorPane.classList.remove("pane-collapsed", "pane-full");

      gutter.classList.remove(
        "gutter-collapsed-left",
        "gutter-collapsed-right",
      );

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
        const curSplit = parseFloat(
          localStorage.getItem("labcast_editor_split") || "0.5",
        );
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

  window.addEventListener("resize", () => {
    if (window.innerWidth < 900) {
      videoPane.style.flex = "";
      videoPane.style.maxWidth = "";
      editorPane.style.flex = "";
      editorPane.style.maxWidth = "";
    } else {
      const curSplit = parseFloat(
        localStorage.getItem("labcast_editor_split") || "0.5",
      );
      setSplitRatio(curSplit);
    }
    if (monacoInstance) monacoInstance.layout();
  });

  setupMonaco();
  initWorker();
  if (activeQuestion) {
    handleQuestionPublished(activeQuestion, true);
  }
})();
