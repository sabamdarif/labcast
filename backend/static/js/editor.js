// SPDX-License-Identifier: MIT
// SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
// Student editor, challenge tests, and browser execution with Python terminal input.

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

  const COMPILER_SPECS = {
    python: {
      name: "Pyodide Python 3 runtime",
      file: "pyodide.asm.wasm",
      url: `${window.RUNTIME_ASSETS_URL}vendor/compilers/pyodide/pyodide.asm.wasm`,
      estimatedBytes: 10170000,
    },
    c: {
      name: "Clang C compiler",
      file: "clang",
      url: `${window.RUNTIME_ASSETS_URL}vendor/compilers/clang/clang`,
      estimatedBytes: 35750000,
    },
    cpp: {
      name: "Clang C++ compiler",
      file: "clang",
      url: `${window.RUNTIME_ASSETS_URL}vendor/compilers/clang/clang`,
      estimatedBytes: 35750000,
    },
    java: {
      name: "Java runtime",
      file: "java.min.js",
      url: `${window.RUNTIME_ASSETS_URL}vendor/compilers/java.min.js`,
      estimatedBytes: 3100,
    },
  };

  let monacoInstance = null;
  let codeWorker = null;
  let activeExecutionId = 0;
  let executionTimeoutTimer = null;
  let executionTimeRemaining = 25000;
  let executionTimerStarted = 0;
  let terminalInputBuffer = null;
  let terminalInputForm = null;

  const T = window.LabCastTypes || {};
  const LD = window.LeetCodeDrawer || {};
  const TE = window.TestEvaluator || {};
  const results = window.ExamResults;

  let activeQuestion = window.INITIAL_ACTIVE_QUESTION || null;
  let currentMode = "scratchpad";
  let activeTestcaseIndex = 0;
  let activeResultCaseIndex = 0;
  let lastChallengeResults = [];
  const challengeDrafts = new Map();
  const standardInput = new Map();
  const versionedChecks = new Map();
  let versionedRun;
  let scratchpadLanguage = langSelect.value;
  let submittingChallenge = false;
  let pendingAttempt = null;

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
    return localStorage.getItem(`labcast_code_${lang}`) || "";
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
    const key = `${q.id}:${lang}`;
    if (challengeDrafts.has(key)) return challengeDrafts.get(key);
    if (q.submitted_code && q.submitted_language === lang)
      return q.submitted_code;
    return challengeStarter(q, lang);
  }

  function challengeStarter(question, language) {
    return question.definition ? results.starter(question, language)
      : T.getQuestionStarterCode(question, language);
  }

  function saveChallengeCode(qId, lang, code) {
    if (qId) challengeDrafts.set(`${qId}:${lang}`, code);
  }

  function getMonacoTheme() {
    const theme =
      document.documentElement.getAttribute("data-theme") || "light";
    return theme === "dark" ? "vs-dark" : "vs";
  }

  function setupMonaco() {
    require.config({ paths: { vs: `${window.RUNTIME_ASSETS_URL}vendor/monaco/vs` } });

    require(["vs/editor/editor.main"], function () {
      const container = document.getElementById("monaco-host");
      if (!container) return;

      const initialLang = langSelect.value;
      const initialCode =
        currentMode === "challenge" && activeQuestion
          ? getChallengeCode(activeQuestion, initialLang)
          : getSavedCode(initialLang);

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
        contextmenu: false,
      });
      window.monacoInstance = monacoInstance;
      container.addEventListener("contextmenu", (e) => e.preventDefault());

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
          runBtn.click();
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

    });
  }

  if (langSelect) {
    langSelect.addEventListener("change", () => {
      if (currentMode === "challenge") {
        if (isExecuting) stopExecution("language-change");
        clearChallengeResults();
        renderDrawerTestcases();
      }
      loadEditorCode();
    });
  }

  function loadEditorCode() {
    if (!monacoInstance) return;
    const language = langSelect.value;
    const model = monacoInstance.getModel();
    results.markers(model);
    monaco.editor.setModelLanguage(model, language === "c" || language === "cpp" ? "cpp" : language);
    monacoInstance.setValue(currentMode === "challenge" && activeQuestion
      ? getChallengeCode(activeQuestion, language) : getSavedCode(language));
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
      if (localStorage.getItem("labcast_cached_" + spec.url) === "true") {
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
        localStorage.setItem("labcast_cached_" + spec.url, "true");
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
    if (terminalInputForm) {
      consoleOutput.appendChild(terminalInputForm);
      terminalInputForm.querySelector("input").focus();
      return;
    }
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
    results.hideProgress();
    if (versionedRun) {
      versionedRun.cancel();
      versionedRun = null;
      setChallengeRunButton();
      btnSubmitSolution.disabled = submittingChallenge;
      resultStatusBanner.textContent = runStatus.textContent = "Run stopped.";
      return;
    }
    activeExecutionId++;
    removeTerminalInput();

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

  function removeTerminalInput() {
    terminalInputForm?.remove();
    terminalInputForm = null;
    terminalInputBuffer = null;
  }

  function startExecutionTimeout() {
    clearTimeout(executionTimeoutTimer);
    executionTimerStarted = performance.now();
    const currentId = activeExecutionId;
    executionTimeoutTimer = setTimeout(() => {
      if (activeExecutionId !== currentId || !isExecuting) return;
      hideExecutionProgress();
      isExecuting = false;
      removeTerminalInput();
      appendOutput("\n[Execution timed out: 25 second limit exceeded.]\n", true);
      initWorker();
      if (runBtn) {
        runBtn.classList.remove("btn-danger");
        runBtn.classList.add("btn-primary");
        runBtn.innerHTML = '<i class="fa-solid fa-play"></i> Run <kbd>Ctrl+Enter</kbd>';
      }
      if (btnStopExecution) btnStopExecution.style.display = "none";
      if (runStatus) runStatus.textContent = "Timed out";
      appendTerminalDone(25000, 1);
    }, executionTimeRemaining);
  }

  function requestTerminalInput() {
    if (!terminalInputBuffer || !isExecuting || terminalInputForm) return;
    clearTimeout(executionTimeoutTimer);
    executionTimeRemaining -= performance.now() - executionTimerStarted;
    hideExecutionProgress();
    removeTerminalCursor();
    if (runStatus) runStatus.textContent = "Waiting for input…";

    const currentId = activeExecutionId;
    const form = document.createElement("form");
    form.className = "term-input-form";
    const input = document.createElement("input");
    input.className = "term-input";
    input.setAttribute("aria-label", "Program input");
    input.autocomplete = "off";
    input.spellcheck = false;
    input.placeholder = "Type input, then press Enter";
    form.appendChild(input);
    terminalInputForm = form;
    consoleOutput.appendChild(form);
    input.focus();
    consoleOutput.scrollTop = consoleOutput.scrollHeight;

    function submitInput(eof = false) {
      if (!isExecuting || activeExecutionId !== currentId || terminalInputForm !== form) return;
      const bytes = new TextEncoder().encode(input.value + "\n");
      const data = new Uint8Array(terminalInputBuffer, 8);
      if (!eof && bytes.length > data.length) {
        input.setCustomValidity(`Input must fit in ${data.length - 1} UTF-8 bytes.`);
        input.reportValidity();
        return;
      }
      const control = new Int32Array(terminalInputBuffer, 0, 2);
      if (!eof) data.set(bytes);
      Atomics.store(control, 1, eof ? 0 : bytes.length);
      form.remove();
      terminalInputForm = null;
      appendOutput(eof ? "^D\n" : input.value + "\n", false);
      if (runStatus) runStatus.textContent = "Running…";
      startExecutionTimeout();
      Atomics.store(control, 0, eof ? -1 : 1);
      Atomics.notify(control, 0);
    }

    form.addEventListener("submit", (event) => {
      event.preventDefault();
      submitInput();
    });
    input.addEventListener("input", () => input.setCustomValidity(""));
    input.addEventListener("keydown", (event) => {
      if (event.ctrlKey && event.key.toLowerCase() === "d" && !input.value) {
        event.preventDefault();
        submitInput(true);
      }
    });
  }

  function initWorker() {
    if (codeWorker) {
      codeWorker.terminate();
    }
    codeWorker = new Worker(`${window.RUNTIME_ASSETS_URL}js/workers/code_runner.js`);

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
      } else if (msg.type === "stdin") {
        requestTerminalInput();
      } else if (msg.type === "done") {
        hideExecutionProgress();
        clearTimeout(executionTimeoutTimer);
        isExecuting = false;
        removeTerminalInput();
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
      removeTerminalInput();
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

    if (activeExecutionId !== currentId || !isExecuting) return;
    terminalInputBuffer = lang === "python" && window.crossOriginIsolated
      && typeof SharedArrayBuffer !== "undefined" ? new SharedArrayBuffer(8 + 8192) : null;
    executionTimeRemaining = 25000;
    startExecutionTimeout();

    codeWorker.postMessage({
      id: currentId,
      language: lang,
      code: code,
      runtimeUrl: spec ? spec.url : null,
      interactive: lang === "python",
      inputBuffer: terminalInputBuffer,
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
      setChallengeMode("challenge");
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
      challengeMarkdownView.innerHTML = window.labcastMarkdown(
        activeQuestion.description_markdown || "",
      );
    }
    challengeSampleCasesContainer.parentElement.hidden = Boolean(activeQuestion.definition);
    if (!activeQuestion.definition && challengeSampleCasesContainer) {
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
    const question = activeQuestion;
    if (question?.definition) {
      const input = results.showCases(testcaseTabsContainer, testcaseParamsDisplay,
        question, langSelect.value, standardInput.get(question.id) || "");
      if (input) input.addEventListener("input", () => standardInput.set(question.id, input.value));
      return;
    }
    testcaseTabsContainer.style.display = "";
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

  function clearChallengeResults() {
    LD.clearResults(resultStatusBanner, resultCaseTabsContainer, resultCaseDetail);
    if (activeQuestion?.definition) {
      const tested = results.tested(activeQuestion);
      resultStatusBanner.textContent = tested ? "Run tests to see results." : "Run code to see output.";
    }
    runStatus.textContent = "";
  }

  function setChallengeRunButton() {
    const tested = !activeQuestion?.definition || results.tested(activeQuestion);
    runBtn.classList.remove("btn-danger");
    runBtn.classList.add("btn-primary");
    runBtn.innerHTML = tested
      ? '<i class="fa-solid fa-flask"></i> Run tests <kbd>Ctrl+Enter</kbd>'
      : '<i class="fa-solid fa-play"></i> Run <kbd>Ctrl+Enter</kbd>';
  }

  function setChallengeMode(mode) {
    const switchingMode = mode !== currentMode;
    if (switchingMode && isExecuting) stopExecution("mode-change");
    if (switchingMode && mode === "challenge") scratchpadLanguage = langSelect.value;
    currentMode = mode;
    const definition = mode === "challenge" && activeQuestion?.definition;
    const allowed = definition ? activeQuestion.allowed_languages : null;
    for (const option of langSelect.options) {
      option.disabled = option.hidden = Boolean(allowed && !allowed.includes(option.value));
    }
    if (switchingMode && mode === "scratchpad") langSelect.value = scratchpadLanguage;
    else if (allowed && !allowed.includes(langSelect.value)) langSelect.value = allowed[0];

    if (mode === "challenge") {
      if (btnModeChallenge) btnModeChallenge.classList.add("active");
      if (btnModeScratchpad) btnModeScratchpad.classList.remove("active");
      if (btnSubmitSolution) btnSubmitSolution.style.display = "";
      if (btnResetCode) btnResetCode.style.display = "";
      if (!isExecuting) setChallengeRunButton();
      if (scratchpadConsoleView) scratchpadConsoleView.style.display = "none";
      const tested = definition && results.tested(activeQuestion);
      leetcodeDrawerHost.classList.toggle("exam-typed-drawer", Boolean(tested));
      leetcodeDrawerHost.style.display = tested ? "flex" : "block";
      leetcodeDrawerHost.style.flexDirection = tested ? "column" : "";
      tabTestcaseBtn.lastChild.textContent = !definition || tested ? " Testcase" : " Input";
      tabResultsBtn.lastChild.textContent = !definition || tested ? " Test Result" : " Console";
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

    }
    loadEditorCode();
    updateMonacoLayout();
  }

  async function runVersioned(question, language, source) {
    const config = results.contract(question, language);
    results.markers(monacoInstance.getModel());
    window.switchDrawerTab("results");
    clearChallengeResults();
    resultStatusBanner.textContent = "";
    results.showProgress("starting");
    runBtn.classList.replace("btn-primary", "btn-danger");
    runBtn.innerHTML = '<i class="fa-solid fa-stop"></i> Stop <kbd>Ctrl+C</kbd>';
    btnSubmitSolution.disabled = true;
    isExecuting = true;
    const job = window.ExamRunner.run(window.RUNTIME_ASSETS_URL, {
      language, source, config, stdin: standardInput.get(question.id) || "",
    }, (phase, transfer) => {
      if (versionedRun === job) results.showProgress(phase, transfer);
    });
    versionedRun = job;
    const result = await job.promise;
    if (versionedRun !== job) return;
    versionedRun = null;
    isExecuting = false;
    results.hideProgress();
    setChallengeRunButton();
    btnSubmitSolution.disabled = false;
    resultStatusBanner.textContent = runStatus.textContent = results.summary(result, config);
    results.show(resultCaseTabsContainer, resultCaseDetail, result, config);
    if (monacoInstance.getValue() === source) {
      results.markers(monacoInstance.getModel(), result.diagnostics);
    }
    if (config && source.trim()) {
      versionedChecks.set(question.id, {
        source, language, status: results.browserCheck(result),
        results: result.cases.map((item) => ({passed: item.status === "passed"})),
      });
    }
  }

  function runChallengeTests() {
    if (!activeQuestion || !monacoInstance || submittingChallenge) return;
    if (activeQuestion.definition) {
      return runVersioned(activeQuestion, langSelect.value, monacoInstance.getValue());
    }

    isExecuting = true;
    window.switchDrawerTab("results");
    clearChallengeResults();
    resultStatusBanner.textContent = "";
    results.showProgress("starting");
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
    const question = activeQuestion;

    TE.runAllTests({
      question,
      code: code,
      language: lang,
      onRuntimeProgress: results.showProgress,
      onAllDone: (testResults, _allPassed, durationMs) => {
        TE.rememberCheck(question, code, lang, testResults);
        isExecuting = false;
        results.hideProgress();
        lastChallengeResults = testResults;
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
          const passedCount = testResults.filter((r) => r.passed).length;
          runStatus.textContent = `${passedCount}/${testResults.length} passed (${durationMs}ms)`;
        }
        if (LD && LD.renderResults) {
          LD.renderResults(
            resultStatusBanner,
            resultCaseTabsContainer,
            resultCaseDetail,
            activeQuestion,
            testResults,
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
    if (!activeQuestion || !monacoInstance || isExecuting || submittingChallenge) return;
    const question = activeQuestion;
    const code = monacoInstance.getValue();
    const language = langSelect.value;
    if (!code.trim()) {
      runStatus.textContent = "Enter your code before submitting.";
      return;
    }

    submittingChallenge = true;
    btnSubmitSolution.disabled = true;
    if (!question.definition) runStatus.textContent = "Checking visible tests…";
    try {
      const stored = versionedChecks.get(question.id);
      const check = question.definition ? {
        status: results.currentCheck(question, code, language, stored),
        results: stored?.source === code && stored.language === language ? stored.results : [],
      } : await TE.checkSource(question, code, language);
      if (TE.needsConfirmation(check) && !await TE.confirmSubmission(
        "Your current answer has no passing check. Submit anyway?",
      )) {
        runStatus.textContent = "Keep editing your answer.";
        return;
      }
      if (activeQuestion?.id !== question.id
          || langSelect.value !== language || monacoInstance.getValue() !== code) {
        runStatus.textContent = "Your answer changed. Check and submit it again.";
        return;
      }

      if (pendingAttempt?.id !== question.id || pendingAttempt.code !== code
          || pendingAttempt.language !== language) {
        pendingAttempt = { id: question.id, code, language, requestId: crypto.randomUUID() };
      }
      const submitUrl = question.submit_url ||
        `/classes/${encodeURIComponent(getRoomId())}/questions/${question.id}/submit/`;
      const response = await fetch(submitUrl, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": getCsrfToken(),
        },
        body: JSON.stringify({
          code, language, request_id: pendingAttempt.requestId,
          browser_check: check.status,
          test_results: check.results.map(({ passed }) => ({ passed })),
        }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "Submission failed.");
      pendingAttempt = null;
      question.submitted_code = code;
      question.submitted_language = language;
      question.browser_check = check.status;
      runStatus.textContent = "Submitted · Pending review";
    } catch (error) {
      runStatus.textContent = error.message;
    } finally {
      btnSubmitSolution.disabled = false;
      submittingChallenge = false;
    }
  }

  function resetChallengeCode() {
    if (!activeQuestion || !monacoInstance) return;
    const lang = langSelect ? langSelect.value : "python";
    if (confirm("Reset challenge code to default starter code?")) {
      const defaultCode = challengeStarter(activeQuestion, lang);
      monacoInstance.setValue(defaultCode);
      saveChallengeCode(activeQuestion.id, lang, defaultCode);
    }
  }

  function handleQuestionPublished(q, isInitial) {
    if (!q) return;
    if (currentMode === "challenge" && isExecuting) stopExecution("question-change");
    activeQuestion = q;
    activeTestcaseIndex = 0;
    activeResultCaseIndex = 0;
    lastChallengeResults = [];

    if (tabBtnStream && !window.AFTER_CLASS_PRACTICE) tabBtnStream.style.display = "inline-flex";
    if (tabBtnChallenge) tabBtnChallenge.style.display = "inline-flex";
    if (editorModeToggle && !window.AFTER_CLASS_PRACTICE) editorModeToggle.style.display = "inline-flex";

    renderChallengeSpecs();
    clearChallengeResults();
    window.switchDrawerTab("testcase");

    if (!isInitial || window.AFTER_CLASS_PRACTICE) {
      if (window.AFTER_CLASS_PRACTICE && q.submitted_language) langSelect.value = q.submitted_language;
      switchLeftPane("challenge");
      setChallengeMode("challenge");
    } else {
      if (q.submitted_code || q.has_submitted) {
        if (btnSubmitSolution) {
          runStatus.textContent = "Answer submitted";

        }
      }
    }
  }

  function handleQuestionWithdrawn(qId) {
    if (activeQuestion && (!qId || activeQuestion.id === qId)) {
      activeQuestion = null;
      if (tabBtnStream) tabBtnStream.style.display = "none";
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
      const input = document.activeElement;
      const hasInputSel = input instanceof HTMLInputElement
        && input.selectionStart !== input.selectionEnd;

      if (hasMonacoSel || hasWinSel || hasInputSel) {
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

    if (!window.AFTER_CLASS_PRACTICE && e.altKey && (e.key === "q" || e.key === "Q")) {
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

  window.onLiveQuestionPublished = (question) => {
    if (activeQuestion?.id !== question.id) handleQuestionPublished(question, false);
  };
  window.onLiveQuestionWithdrawn = (qId) => handleQuestionWithdrawn(qId);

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

  const RESTORE_ARROW_RIGHT =
    '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12h14M12 5l7 7-7 7"/></svg>';
  const RESTORE_ARROW_LEFT =
    '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M19 12H5M12 19l-7-7 7-7"/></svg>';

  function updateCollapseState() {
    if (collapsedPane === "video") {
      videoPane.classList.add("pane-collapsed");
      videoPane.classList.remove("pane-full");
      editorPane.classList.add("pane-full");
      editorPane.classList.remove("pane-collapsed");

      gutter.classList.add("gutter-collapsed-left");
      gutter.classList.remove("gutter-collapsed-right");
      gutter.removeAttribute("title");

      if (gutterRestoreBtn && gutterRestoreIcon) {
        gutterRestoreIcon.innerHTML = RESTORE_ARROW_RIGHT;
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
      gutter.removeAttribute("title");

      if (gutterRestoreBtn && gutterRestoreIcon) {
        gutterRestoreIcon.innerHTML = RESTORE_ARROW_LEFT;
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
      gutter.setAttribute("title", "Drag to resize, double-click to reset");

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
  if (activeQuestion) {
    handleQuestionPublished(activeQuestion, true);
  }
})();
