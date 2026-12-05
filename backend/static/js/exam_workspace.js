// SPDX-License-Identifier: MIT
// SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
// Own exam navigation, editor drafts, local execution, and session controls.

/* global require, monaco, marked, STUDENT_EXAM_DATA */

(function initStudentWorkspace() {
  const data = window.STUDENT_EXAM_DATA;
  if (!data) return;

  const questions = Array.isArray(data.questions) ? data.questions : [];
  const evaluator = window.TestEvaluator;
  let savingAnswer = false;
  for (const q of questions) {
    if (q.browser_check && q.browser_check !== "unchecked") {
      evaluator.rememberCheck(q, q.submitted_code, q.submitted_language, [], q.browser_check);
    }
  }
  let activeQIndex = 0;
  let activeTestcaseIndex = 0;
  let activeResultCaseIndex = 0;
  let lastTestResults = [];
  const versionedResults = new Map();
  const standardInput = new Map();
  const languageDrafts = new Map();
  let versionedRun;

  function markers(notes = []) {
    window.ExamResults.markers(monacoInstance?.getModel(), notes);
  }

  function versionedLabel() {
    const question = questions[activeQIndex];
    const consoleMode = question?.definition && !window.ExamResults.tested(question);
    runBtn.textContent = !question?.definition ? "Run Sample" : consoleMode ? "Run" : "Run tests";
    document.getElementById("console-drawer").classList.toggle(
      "exam-typed-drawer", Boolean(question?.definition && !consoleMode),
    );
    tabTestcaseBtn.lastChild.textContent = consoleMode ? " Input" : " Testcase";
    tabResultsBtn.lastChild.textContent = consoleMode ? " Console" : " Test Result";
    tabResultsBtn.setAttribute("aria-controls", consoleMode ? terminalDrawer.id : drawerResults.id);
    window.switchDrawerTab(tabResultsBtn.classList.contains("active") ? "results" : "testcase");
  }

  async function runVersioned(question, language, source) {
    const config = window.ExamResults.contract(question, language);
    const key = ++activeExecutionId;
    isExecuting = true;
    markers();
    window.switchDrawerTab("results");
    clearResultsDrawer();
    resultStatusBanner.textContent = "";
    runStatus.textContent = "";
    window.ExamResults.showProgress("starting");
    runBtn.textContent = "Stop";
    submitBtn.disabled = true;
    if (!config) {
      terminal.begin(() => stopExecution("interrupted"));
      terminal.focus();
    }
    versionedRun = window.ExamRunner.run(window.RUNTIME_ASSETS_URL, {
      language, source, config, stdin: standardInput.get(question.id) || "",
    }, (phase, transfer) => {
      if (key === activeExecutionId) window.ExamResults.showProgress(phase, transfer);
    });
    const result = await versionedRun.promise;
    if (key !== activeExecutionId) return;
    versionedRun = null;
    isExecuting = false;
    window.ExamResults.hideProgress();
    versionedLabel();
    submitBtn.disabled = isSessionLocked;
    runStatus.textContent = window.ExamResults.summary(result, config);
    resultStatusBanner.textContent = runStatus.textContent;
    if (config) window.ExamResults.show(resultCaseTabsContainer, resultCaseDetail, result, config);
    else terminal.result(result);
    markers(result.diagnostics);
    if (!config || result.status === "cancelled" || !source.trim()) return;
    const browserCheck = window.ExamResults.browserCheck(result);
    versionedResults.set(question.id, {source, language, status: browserCheck});
    const saved = dirty.get(question.id) || {code: question.submitted_code, language: question.submitted_language};
    if (saved.code === source && saved.language === language) {
      flushDrafts().then(() => sendSource({
        action: "check", question_id: question.id, code: source, language, browser_check: browserCheck,
      })).then(() => {
        if (question.submitted_code === source && question.submitted_language === language) {
          question.browser_check = browserCheck;
        }
      }).catch(() => {});
    }
  }

  const pillsContainer = document.getElementById("question-pills-container");
  const progressTextEl = document.getElementById("exam-progress-text");
  const paneTitleEl = document.getElementById("pane-question-title");
  const paneStatusEl = document.getElementById("pane-question-status");
  const markdownViewEl = document.getElementById("question-markdown-view");
  const sampleCasesEl = document.getElementById("sample-cases-container");
  const langSelect = document.getElementById("code-language");
  const resetCodeBtn = document.getElementById("btn-reset-code");
  const runBtn = document.getElementById("btn-run-code");
  const submitBtn = document.getElementById("btn-submit-code");
  const runStatus = document.getElementById("run-status");

  const tabTestcaseBtn = document.getElementById("tab-btn-testcase");
  const tabResultsBtn = document.getElementById("tab-btn-test-results");
  const drawerTestcase = document.getElementById("drawer-tab-testcase");
  const drawerResults = document.getElementById("drawer-tab-results");
  const terminalDrawer = document.querySelector("[data-terminal-drawer]");
  const terminal = window.BrowserTerminal.create(
    document.getElementById("browser-terminal"), window.RUNTIME_ASSETS_URL,
  );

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

  const collapseVideoBtn = document.getElementById("btn-collapse-video");
  const collapseEditorBtn = document.getElementById("btn-collapse-editor");
  const gutterRestoreBtn = document.getElementById("gutter-restore-btn");
  const gutterRestoreIcon = document.getElementById("gutter-restore-icon");
  const toggleConsoleBtn = document.getElementById("btn-toggle-drawer-console");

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

  window.switchDrawerTab = (tab) => {
    const results = tab === "results";
    const question = questions[activeQIndex];
    const showTerminal = results && question?.definition && !window.ExamResults.tested(question);
    drawerTestcase.style.display = results ? "none" : "block";
    drawerResults.style.display = results && !showTerminal ? "block" : "none";
    terminalDrawer.hidden = !showTerminal;
    tabTestcaseBtn.classList.toggle("active", !results);
    tabResultsBtn.classList.toggle("active", results);
    [tabTestcaseBtn, tabResultsBtn].forEach((button, index) => {
      const selected = results === Boolean(index);
      button.setAttribute("aria-selected", String(selected));
      button.tabIndex = selected ? 0 : -1;
    });
  };

  tabTestcaseBtn.parentElement.setAttribute("role", "tablist");
  tabTestcaseBtn.parentElement.setAttribute("aria-label", "Test panel");
  terminalDrawer.setAttribute("role", "tabpanel");
  terminalDrawer.setAttribute("aria-labelledby", tabResultsBtn.id);
  [tabTestcaseBtn, tabResultsBtn].forEach((button, index) => {
    const panel = index === 0 ? drawerTestcase : drawerResults;
    button.setAttribute("role", "tab");
    button.setAttribute("aria-controls", panel.id);
    panel.setAttribute("role", "tabpanel");
    panel.setAttribute("aria-labelledby", button.id);
    button.addEventListener("keydown", (event) => {
      const next = {ArrowLeft: 1 - index, ArrowRight: 1 - index, Home: 0, End: 1}[event.key];
      if (next === undefined) return;
      event.preventDefault();
      window.switchDrawerTab(next === 0 ? "testcase" : "results");
      [tabTestcaseBtn, tabResultsBtn][next].focus();
    });
  });
  window.switchDrawerTab("testcase");

  let monacoInstance = null;
  let loadingQuestion = false;
  let isExecuting = false;
  let activeExecutionId = 0;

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
        "Compiling & Testing",
        getLangDisplayName(lang),
        "Initializing compiler environment…",
        20,
        getLangBadge(lang),
      );
      return true;
    } catch (err) {
      hideExecutionProgress();
      if (runStatus) {
        runStatus.textContent = `Download note: ${err.message || String(err)}`;
      }
      return false;
    }
  }

  function stopExecution(reason) {
    if (!isExecuting) return;
    if (versionedRun) {
      versionedRun.cancel();
      if (reason === "user-click" || reason === "interrupted") return;
      versionedRun = null;
      window.ExamResults.hideProgress();
      terminal.end();
    }
    activeExecutionId++;
    isExecuting = false;
    hideExecutionProgress();
    if (window.TestEvaluator) {
      window.TestEvaluator.stopAllTests();
    }
    if (runBtn) {
      runBtn.disabled = false;
      runBtn.classList.remove("btn-danger");
      runBtn.classList.add("btn-primary");
      runBtn.innerHTML =
        '<i class="fa-solid fa-play"></i> Run Sample <kbd>Ctrl+Enter</kbd>';
    }
    if (submitBtn) submitBtn.disabled = false;
    if (runStatus) {
      runStatus.textContent = reason === "interrupted" ? "Stopped" : "";
    }
    if (resultStatusBanner) {
      resultStatusBanner.innerHTML =
        '<div class="text-xs text-muted">Evaluation stopped.</div>';
    }
  }

  async function runSampleTests() {
    if (savingAnswer) return;
    if (isExecuting) {
      stopExecution("user-click");
      return;
    }
    if (!monacoInstance || !questions[activeQIndex] || isSessionLocked) return;

    const q = questions[activeQIndex];
    const lang = langSelect ? langSelect.value : "python";
    const code = monacoInstance.getValue();
    if (q.definition) return runVersioned(q, lang, code);
    const spec = COMPILER_SPECS[lang];

    activeExecutionId++;
    const currentId = activeExecutionId;
    isExecuting = true;

    window.switchDrawerTab("results");
    if (resultStatusBanner) {
      resultStatusBanner.innerHTML =
        '<div class="results-loading-state"><i class="fa-solid fa-rotate-right fa-spin"></i><span>Running test cases...</span></div>';
    }
    if (runStatus) runStatus.textContent = "Testing…";
    if (runBtn) {
      runBtn.disabled = false;
      runBtn.classList.remove("btn-primary");
      runBtn.classList.add("btn-danger");
      runBtn.innerHTML =
        '<i class="fa-solid fa-stop"></i> Stop <kbd>Ctrl+C</kbd>';
    }
    if (submitBtn) submitBtn.disabled = true;

    const cached = await isCompilerCached(spec);
    if (!cached && spec) {
      if (runStatus) runStatus.textContent = "Downloading compiler…";
      const downloaded = await downloadCompilerWithProgress(spec, currentId);
      if (activeExecutionId !== currentId || !downloaded) {
        if (isExecuting && activeExecutionId === currentId) {
          stopExecution("download-error");
        }
        return;
      }
    } else {
      showExecutionProgress(
        "Compiling & Testing",
        getLangDisplayName(lang),
        "Preparing test cases…",
        15,
        getLangBadge(lang),
      );
    }

    if (activeExecutionId !== currentId) return;

    if (!window.TestEvaluator) {
      isExecuting = false;
      hideExecutionProgress();
      if (runBtn) {
        runBtn.disabled = false;
        runBtn.classList.remove("btn-danger");
        runBtn.classList.add("btn-primary");
        runBtn.innerHTML =
          '<i class="fa-solid fa-play"></i> Run Sample <kbd>Ctrl+Enter</kbd>';
      }
      if (submitBtn) submitBtn.disabled = false;
      if (runStatus) runStatus.textContent = "Runner unavailable";
      return;
    }

    window.TestEvaluator.runAllTests({
      question: q,
      code: code,
      language: lang,
      onAllDone: (results, allPassed, durationMs) => {
        if (activeExecutionId !== currentId) return;
        isExecuting = false;
        hideExecutionProgress();
        const check = evaluator.rememberCheck(q, code, lang, results);
        const saved = dirty.get(q.id) || { code: q.submitted_code, language: q.submitted_language };
        if (saved.code === code && saved.language === lang && code.trim()) {
          flushDrafts().then(() => sendSource({
            action: "check", question_id: q.id, code, language: lang, browser_check: check.status,
          })).catch(() => {});
        }
        lastTestResults = results;
        activeResultCaseIndex = 0;

        if (runBtn) {
          runBtn.disabled = false;
          runBtn.classList.remove("btn-danger");
          runBtn.classList.add("btn-primary");
          runBtn.innerHTML =
            '<i class="fa-solid fa-play"></i> Run Sample <kbd>Ctrl+Enter</kbd>';
        }
        if (submitBtn) submitBtn.disabled = false;

        if (runStatus) {
          const passedCount = results.filter((r) => r.passed).length;
          runStatus.textContent = `${passedCount}/${results.length} passed (${durationMs}ms)`;
        }

        if (window.LeetCodeDrawer && window.LeetCodeDrawer.renderResults) {
          window.LeetCodeDrawer.renderResults(
            resultStatusBanner,
            resultCaseTabsContainer,
            resultCaseDetail,
            q,
            results,
            activeResultCaseIndex,
            (newIdx) => {
              activeResultCaseIndex = newIdx;
              window.LeetCodeDrawer.renderResults(
                resultStatusBanner,
                resultCaseTabsContainer,
                resultCaseDetail,
                q,
                lastTestResults,
                activeResultCaseIndex,
              );
            },
          );
        }
      },
    });
  }

  function mapCppType(pyType) {
    const t = (pyType || "").trim();
    if (t === "int") return "int";
    if (t === "str") return "string";
    if (t === "bool") return "bool";
    if (t === "float") return "double";
    if (t === "list[int]") return "vector<int>";
    if (t === "list[str]") return "vector<string>";
    if (t === "list[list[int]]") return "vector<vector<int>>";
    if (t === "void" || !t) return "void";
    return t;
  }

  function mapJavaType(pyType) {
    const t = (pyType || "").trim();
    if (t === "int") return "int";
    if (t === "str") return "String";
    if (t === "bool") return "boolean";
    if (t === "float") return "double";
    if (t === "list[int]") return "int[]";
    if (t === "list[str]") return "String[]";
    if (t === "list[list[int]]") return "int[][]";
    if (t === "void" || !t) return "void";
    return t;
  }

  function mapCType(pyType) {
    const t = (pyType || "").trim();
    if (t === "int") return "int";
    if (t === "str") return "char*";
    if (t === "bool") return "bool";
    if (t === "float") return "double";
    if (t === "list[int]") return "int*";
    if (t === "list[str]") return "char**";
    if (t === "void" || !t) return "void";
    return t;
  }

  function getGeneratedBoilerplate(q, lang) {
    const fn = q.function_name || "solve";
    if (fn === "main") return "";
    const ret = q.return_type || "void";
    const takesInput = q.takes_input !== false;
    const safeParams =
      takesInput && Array.isArray(q.parameters) ? q.parameters : [];

    if (lang === "python") {
      const paramStr =
        safeParams.length > 0
          ? safeParams.map((p) => `${p.name}: ${p.type || "any"}`).join(", ")
          : "";
      const retStr = ret === "void" ? "None" : ret;
      const args = paramStr ? `self, ${paramStr}` : "self";
      return `class Solution:\n    def ${fn}(${args}) -> ${retStr}:\n        pass\n`;
    }

    if (lang === "cpp") {
      const cppRet = mapCppType(ret);
      const paramStr =
        safeParams.length > 0
          ? safeParams
              .map((p) => {
                const cppT = mapCppType(p.type);
                const ref =
                  cppT.includes("vector") || cppT === "string" ? "&" : "";
                return `${cppT}${ref} ${p.name}`;
              })
              .join(", ")
          : "";
      return `class Solution {\npublic:\n    ${cppRet} ${fn}(${paramStr}) {\n        \n    }\n};\n`;
    }

    if (lang === "java") {
      const javaRet = mapJavaType(ret);
      const paramStr =
        safeParams.length > 0
          ? safeParams.map((p) => `${mapJavaType(p.type)} ${p.name}`).join(", ")
          : "";
      return `class Solution {\n    public ${javaRet} ${fn}(${paramStr}) {\n        \n    }\n}\n`;
    }

    if (lang === "c") {
      const cRet = mapCType(ret);
      const paramStr =
        safeParams.length > 0
          ? safeParams.map((p) => `${mapCType(p.type)} ${p.name}`).join(", ")
          : "void";
      return `${cRet} ${fn}(${paramStr}) {\n    \n}\n`;
    }

    return `// Write your ${lang} solution here\n`;
  }

  function getQuestionStarterCode(q, lang) {
    if (q.definition) {
      return window.ExamResults.starter(q, lang);
    }
    if (q.starter_code && q.starter_code[lang]) {
      return q.starter_code[lang];
    }
    return getGeneratedBoilerplate(q, lang);
  }

  const draftTimers = new Map();
  const dirty = new Map();
  let writes = Promise.resolve();

  function getSavedCode(q, lang) {
    if (q.definition && languageDrafts.get(q.id)?.has(lang)) return languageDrafts.get(q.id).get(lang);
    const saved = dirty.get(q.id) || { language: q.submitted_language, code: q.submitted_code };
    return saved.language === lang ? saved.code : getQuestionStarterCode(q, lang);
  }

  async function sendSource(source) {
    const response = await fetch(data.submitApiUrl, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRFToken": data.csrfToken },
      body: JSON.stringify(source),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "Could not save your work.");
    return result;
  }

  function saveCode(question_id, language, code) {
    const previous = dirty.get(question_id);
    if (previous?.language === language && previous.code === code) return;
    const question = questions.find((item) => item.id === question_id);
    if (question.definition) {
      if (!languageDrafts.has(question_id)) languageDrafts.set(question_id, new Map());
      languageDrafts.get(question_id).set(language, code);
    }
    if (!previous && question.submitted_language === language && question.submitted_code === code) return;
    dirty.set(question_id, { question_id, language, code });
    clearTimeout(draftTimers.get(question_id));
    draftTimers.set(question_id, setTimeout(() => {
      flushDrafts().catch((error) => { runStatus.textContent = error.message; });
    }, 1500 + Math.random() * 700));
  }

  function flushDrafts() {
    writes = writes.catch(() => {}).then(async () => {
      for (const [id, draft] of dirty) {
        clearTimeout(draftTimers.get(id));
        const question = questions.find((q) => q.id === id);
        if (question.submitted_language !== draft.language || question.submitted_code !== draft.code) {
          await sendSource({ ...draft, action: "draft" });
          question.browser_check = "unchecked";
        }
        question.submitted_code = draft.code;
        question.submitted_language = draft.language;
        if (dirty.get(id) === draft) dirty.delete(id);
      }
    });
    return writes;
  }

  function getMonacoTheme() {
    const theme =
      document.documentElement.getAttribute("data-theme") || "light";
    return theme === "dark" ? "vs-dark" : "vs";
  }

  function getMonacoLang(lang) {
    if (lang === "c" || lang === "cpp") return "cpp";
    return lang;
  }

  function updateMonacoLayout() {
    const monacoHost = document.getElementById("monaco-host");
    if (!monacoInstance || !monacoHost) return;
    const w = monacoHost.clientWidth;
    const h = monacoHost.clientHeight;
    if (w > 0 && h > 0) {
      monacoInstance.layout({ width: w, height: h });
    } else {
      monacoInstance.layout();
    }
  }

  function setupMonaco() {
    require.config({ paths: { vs: `${window.RUNTIME_ASSETS_URL}vendor/monaco/vs` } });

    require(["vs/editor/editor.main"], function () {
      const container = document.getElementById("monaco-host");
      if (!container) return;

      const activeQ = questions[activeQIndex] || {};
      const initialLang =
        activeQ.submitted_language || langSelect.value || "python";
      langSelect.value = initialLang;
      const initialCode = getSavedCode(
        activeQ,
        initialLang,
        activeQ.submitted_code,
      );

      monacoInstance = monaco.editor.create(container, {
        value: initialCode,
        language: getMonacoLang(initialLang),
        theme: getMonacoTheme(),
        automaticLayout: true,
        minimap: { enabled: false },
        fontSize: 14,
        fontFamily: "'JetBrains Mono', monospace",
        tabSize: 4,
        insertSpaces: true,
        lineNumbers: "on",
        scrollBeyondLastLine: false,
        roundedSelection: true,
        contextmenu: false,
      });

      window.monacoInstance = monacoInstance;
      container.addEventListener("contextmenu", (e) => e.preventDefault());

      monacoInstance.updateOptions({ readOnly: isSessionLocked });

      updateMonacoLayout();

      function updateMonacoTheme() {
        if (monacoInstance) {
          monaco.editor.setTheme(getMonacoTheme());
        }
      }
      const observer = new MutationObserver(updateMonacoTheme);
      observer.observe(document.documentElement, {
        attributes: true,
        attributeFilter: ["data-theme"],
      });

      monacoInstance.onDidChangeModelContent(() => {
        if (!loadingQuestion && questions[activeQIndex]?.definition) {
          if (isExecuting) stopExecution("source-change");
          markers();
          clearResultsDrawer();
          versionedLabel();
        }
        if (loadingQuestion || !monacoInstance || !questions[activeQIndex]) return;
        const currentLang = langSelect.value;
        const currentCode = monacoInstance.getValue();
        saveCode(questions[activeQIndex].id, currentLang, currentCode);
      });

      monacoInstance.addCommand(
        monaco.KeyMod.CtrlCmd | monaco.KeyCode.Enter,
        function () {
          runSampleTests();
        },
      );

      monacoInstance.addCommand(
        monaco.KeyMod.CtrlCmd | monaco.KeyMod.Shift | monaco.KeyCode.Enter,
        function () {
          submitActiveCode();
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
    });
  }

  langSelect.addEventListener("change", function () {
    if (!monacoInstance || !questions[activeQIndex]) return;
    const newLang = langSelect.value;
    if (isExecuting) stopExecution("language-change");
    markers();
    const model = monacoInstance.getModel();
    if (model) {
      monaco.editor.setModelLanguage(model, getMonacoLang(newLang));
      const code = getSavedCode(questions[activeQIndex], newLang);
      loadingQuestion = true;
      monacoInstance.setValue(code);
      loadingQuestion = false;
    }
    renderTestcaseDrawer();
    clearResultsDrawer();
    versionedLabel();
  });

  const resetModal = document.getElementById("reset-code-modal");
  const confirmResetBtn = document.getElementById("btn-confirm-reset-code");
  const cancelResetBtn = document.getElementById("btn-cancel-reset");
  const closeResetBtn = document.getElementById("btn-close-reset-modal");

  function openResetModal() {
    if (resetModal) resetModal.style.display = "flex";
  }
  function closeResetModal() {
    if (resetModal) resetModal.style.display = "none";
  }

  if (resetCodeBtn) {
    resetCodeBtn.addEventListener("click", function () {
      if (!monacoInstance || !questions[activeQIndex]) return;
      openResetModal();
    });
  }
  if (confirmResetBtn) {
    confirmResetBtn.addEventListener("click", function () {
      if (monacoInstance && questions[activeQIndex]) {
        const currentLang = langSelect.value;
        const defaultCode = getQuestionStarterCode(
          questions[activeQIndex],
          currentLang,
        );
        monacoInstance.setValue(defaultCode);
      }
      closeResetModal();
    });
  }
  if (cancelResetBtn) cancelResetBtn.addEventListener("click", closeResetModal);
  if (closeResetBtn) closeResetBtn.addEventListener("click", closeResetModal);
  if (resetModal) {
    resetModal.addEventListener("click", function (e) {
      if (e.target === resetModal) closeResetModal();
    });
  }

  function renderTestcaseDrawer() {
    testcaseTabsContainer.innerHTML = "";
    testcaseParamsDisplay.innerHTML = "";

    const q = questions[activeQIndex];
    if (!q) return;
    if (q.definition) {
      const input = window.ExamResults.showCases(testcaseTabsContainer, testcaseParamsDisplay, q, langSelect.value,
        standardInput.get(q.id) || "");
      if (input) input.addEventListener("input", () => standardInput.set(q.id, input.value));
      return;
    }

    if (window.LeetCodeDrawer && window.LeetCodeDrawer.renderTestcaseDrawer) {
      window.LeetCodeDrawer.renderTestcaseDrawer(
        testcaseTabsContainer,
        testcaseParamsDisplay,
        q,
        activeTestcaseIndex,
        (idx) => {
          activeTestcaseIndex = idx;
          renderTestcaseDrawer();
        },
      );
      return;
    }

    const testCases = (q.test_cases || []).filter((tc) => !tc.is_hidden);
    if (testCases.length === 0) {
      testcaseTabsContainer.innerHTML =
        "<span class='text-xs text-muted'>No public test cases.</span>";
      return;
    }

    if (activeTestcaseIndex >= testCases.length) {
      activeTestcaseIndex = 0;
    }

    testcaseTabsContainer.className = "leetcode-case-row";
    testCases.forEach((tc, idx) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className =
        "leetcode-case-btn" + (idx === activeTestcaseIndex ? " active" : "");
      btn.textContent = `Case ${idx + 1}`;
      btn.addEventListener("click", () => {
        activeTestcaseIndex = idx;
        renderTestcaseDrawer();
      });
      testcaseTabsContainer.appendChild(btn);
    });

    const activeCase = testCases[activeTestcaseIndex];
    if (!activeCase) return;

    let contentHtml = "";
    if (q.takes_input !== false) {
      const params = q.parameters || [];
      if (params.length === 0) {
        contentHtml += `
          <div class="leetcode-label">input =</div>
          <div class="leetcode-box">${escapeHtml(activeCase.input_data || "(none)")}</div>
        `;
      } else {
        params.forEach((p) => {
          const val =
            activeCase.input_params &&
            activeCase.input_params[p.name] !== undefined
              ? activeCase.input_params[p.name]
              : "";
          contentHtml += `
            <div class="leetcode-label">${escapeHtml(p.name)} =</div>
            <div class="leetcode-box">${escapeHtml(val || "(none)")}</div>
          `;
        });
      }
    } else {
      contentHtml += `
        <div class="p-2 text-xs text-muted" style="background: var(--surface-container); border-radius: var(--shape-sm);">
          <i class="fa-solid fa-info-circle"></i> This question takes no input parameters.
        </div>
      `;
    }

    contentHtml += `
      <div class="leetcode-label">expected =</div>
      <div class="leetcode-box">${escapeHtml(activeCase.expected_output || "")}</div>
    `;

    testcaseParamsDisplay.innerHTML = contentHtml;
  }

  function renderNavigationPills() {
    pillsContainer.innerHTML = "";
    let answeredCount = 0;

    questions.forEach((q, idx) => {
      const isAnswered = Boolean(q.submitted || (q.submitted_code && q.submitted_code.trim()));
      if (isAnswered) answeredCount++;
      const pill = document.createElement("button");
      pill.type = "button";
      pill.className =
        "q-pill" +
        (idx === activeQIndex ? " active" : "") +
        (isAnswered ? " passed" : "");
      pill.innerHTML = `<span>Q${idx + 1}</span>${isAnswered ? '<i class="fa-solid fa-check"></i>' : ""}`;
      pill.title = q.title || `Question ${idx + 1}`;
      pill.addEventListener("click", () => {
        selectQuestion(idx);
      });
      pillsContainer.appendChild(pill);
    });

    progressTextEl.textContent = `${answeredCount} / ${questions.length} Answered`;
  }

  function selectQuestion(idx) {
    if (idx === activeQIndex && monacoInstance) return;

    if (isExecuting) {
      stopExecution("question-change");
    }

    if (monacoInstance && questions[activeQIndex]) {
      const prevLang = langSelect.value;
      saveCode(questions[activeQIndex].id, prevLang, monacoInstance.getValue());
    }

    activeQIndex = idx;
    activeTestcaseIndex = 0;
    activeResultCaseIndex = 0;
    lastTestResults = [];

    renderNavigationPills();
    loadActiveQuestionDetails();
    versionedLabel();
    renderTestcaseDrawer();
    clearResultsDrawer();
  }

  function clearResultsDrawer() {
    if (questions[activeQIndex]?.definition) {
      resultStatusBanner.textContent = "";
      resultCaseTabsContainer.style.display = "none";
      resultCaseTabsContainer.replaceChildren();
      resultCaseTabsContainer.removeAttribute("role");
      resultCaseDetail.replaceChildren();
      resultCaseDetail.removeAttribute("role");
      resultCaseDetail.removeAttribute("aria-labelledby");
      return;
    }
    if (window.LeetCodeDrawer && window.LeetCodeDrawer.clearResults) {
      window.LeetCodeDrawer.clearResults(
        resultStatusBanner,
        resultCaseTabsContainer,
        resultCaseDetail,
      );
      if (resultStatusBanner) {
        resultStatusBanner.innerHTML =
          "<div class='text-xs text-muted'>Click <strong>Run Sample</strong> to evaluate against test cases.</div>";
      }
      return;
    }
    resultStatusBanner.innerHTML =
      "<div class='text-xs text-muted'>Click <strong>Run Sample</strong> to evaluate against test cases.</div>";
    resultCaseTabsContainer.style.display = "none";
    resultCaseTabsContainer.innerHTML = "";
    resultCaseDetail.innerHTML = "";
  }

  function renderMarkdown(rawText) {
    return window.labcastMarkdown(rawText || "");
  }

  function loadActiveQuestionDetails() {
    const q = questions[activeQIndex];
    if (!q) return;

    paneTitleEl.innerHTML = `<i class="fa-solid fa-file-lines"></i> Q${activeQIndex + 1}: ${escapeHtml(q.title)}`;
    paneStatusEl.textContent = q.submitted ? "Answer submitted" : "Draft";

    const rawMarkdown = q.description_markdown || "";
    markdownViewEl.innerHTML = renderMarkdown(rawMarkdown);

    sampleCasesEl.innerHTML = "";
    const visibleCases = (q.test_cases || []).filter((tc) => !tc.is_hidden);
    if (q.definition) {
      versionedLabel();
      markers();
    } else if (visibleCases.length === 0) {
      sampleCasesEl.innerHTML =
        "<p class='text-xs text-muted'>No public sample cases.</p>";
    } else {
      visibleCases.forEach((tc, cIdx) => {
        const item = document.createElement("div");
        item.className = "testcase-result-card mb-1";

        let sampleInputHtml = "";
        if (q.takes_input !== false) {
          const params = q.parameters || [];
          if (params.length > 0) {
            const lines = params
              .map((p) => {
                const val =
                  tc.input_params && tc.input_params[p.name] !== undefined
                    ? tc.input_params[p.name]
                    : "";
                return `${p.name} = ${val}`;
              })
              .join(", ");
            sampleInputHtml = `<div class="text-xs text-muted">Input:</div><pre style="margin: 0.25rem 0; padding: 0.4rem; background: var(--surface-dim); border-radius: var(--radius-sm); font-size: 0.8rem;">${escapeHtml(lines)}</pre>`;
          } else if (tc.input_data) {
            sampleInputHtml = `<div class="text-xs text-muted">Input:</div><pre style="margin: 0.25rem 0; padding: 0.4rem; background: var(--surface-dim); border-radius: var(--radius-sm); font-size: 0.8rem;">${escapeHtml(tc.input_data)}</pre>`;
          }
        }

        item.innerHTML = `
          <div class="flex items-center justify-between mb-1">
            <strong>Example ${cIdx + 1}</strong>
          </div>
          ${sampleInputHtml}
          <div class="text-xs text-muted">Output:</div>
          <pre style="margin: 0.25rem 0; padding: 0.4rem; background: var(--surface-dim); border-radius: var(--radius-sm); font-size: 0.8rem;">${escapeHtml(tc.expected_output)}</pre>
        `;
        sampleCasesEl.appendChild(item);
      });
    }

    if (monacoInstance) {
      const preferredLang = q.submitted_language || langSelect.value;
      langSelect.value = preferredLang;
      const code = getSavedCode(q, preferredLang, q.submitted_code);
      loadingQuestion = true;
      monacoInstance.setValue(code);
      loadingQuestion = false;
      const model = monacoInstance.getModel();
      if (model)
        monaco.editor.setModelLanguage(model, getMonacoLang(preferredLang));
    }
  }

  async function submitActiveCode() {
    if (isExecuting || savingAnswer || !monacoInstance || isSessionLocked) return;
    const q = questions[activeQIndex];
    if (!q) return;
    const source = {
      action: "submit",
      question_id: q.id,
      language: langSelect.value,
      code: monacoInstance.getValue(),
    };
    if (!source.code.trim()) {
      runStatus.textContent = "Enter your code before submitting.";
      return;
    }
    savingAnswer = true;
    submitBtn.disabled = true;
    runStatus.textContent = "Checking visible tests…";
    try {
      const check = q.definition ? {status: window.ExamResults.currentCheck(
        q, source.code, source.language, versionedResults.get(q.id),
      )}
        : await evaluator.checkSource(q, source.code, source.language);
      if (evaluator.needsConfirmation(check) && !await evaluator.confirmSubmission(
        "Your current answer has no passing check. Submit anyway?",
      )) {
        runStatus.textContent = "Keep editing your answer.";
        return;
      }
      if (q !== questions[activeQIndex] || source.language !== langSelect.value
          || source.code !== monacoInstance.getValue()) {
        runStatus.textContent = "Your answer changed. Check and submit it again.";
        return;
      }
      await flushDrafts();
      await sendSource({ ...source, browser_check: check.status });
      q.submitted = true;
      q.browser_check = check.status;
      q.submitted_code = source.code;
      q.submitted_language = source.language;
      paneStatusEl.textContent = "Answer submitted";
      runStatus.textContent = "Submitted";
      renderNavigationPills();
    } catch (error) {
      runStatus.textContent = error.message;
    } finally {
      savingAnswer = false;
      submitBtn.disabled = isSessionLocked;
    }
  }

  if (submitBtn) {
    submitBtn.addEventListener("click", submitActiveCode);
  }

  if (runBtn) {
    runBtn.addEventListener("click", runSampleTests);
  }

  window.openFinishExamModal = function () {
    const modal = document.getElementById("finish-exam-modal");
    const msgEl = document.getElementById("finish-exam-modal-msg");
    const confirmBtn = document.getElementById("btn-confirm-finish");

    const answeredCount = questions.filter(
      (q) => (dirty.get(q.id)?.code ?? q.submitted_code)?.trim(),
    ).length;
    const totalCount = questions.length;

    msgEl.textContent = `${answeredCount} of ${totalCount} questions have saved work. Turn in the latest answers?`;
    confirmBtn.disabled = false;

    if (modal) modal.style.display = "flex";
  };

  window.closeFinishExamModal = function () {
    const modal = document.getElementById("finish-exam-modal");
    if (modal) modal.style.display = "none";
  };

  const finishModalEl = document.getElementById("finish-exam-modal");
  if (finishModalEl) {
    finishModalEl.addEventListener("click", function (e) {
      if (e.target === this) closeFinishExamModal();
    });
  }

  const leftPane = document.getElementById("workspace-video-pane");
  const rightPane = document.getElementById("workspace-editor-pane");
  const gutter = document.getElementById("workspace-gutter");
  const workspace = document.getElementById("student-workspace");

  let isDraggingCol = false;

  function setSplitRatio(ratio) {
    if (!leftPane || !rightPane) return;
    const clamped = Math.max(0.2, Math.min(0.8, ratio));
    const percentLeft = (clamped * 100).toFixed(2);
    const percentRight = (100 - clamped * 100).toFixed(2);

    leftPane.style.flex = `0 0 calc(${percentLeft}% - 6px)`;
    leftPane.style.maxWidth = `calc(${percentLeft}% - 6px)`;
    rightPane.style.flex = `0 0 calc(${percentRight}% - 6px)`;
    rightPane.style.maxWidth = `calc(${percentRight}% - 6px)`;

    try {
      localStorage.setItem("labcast_exam_split", clamped.toString());
    } catch (_) {}

    updateMonacoLayout();
  }

  const savedSplit = parseFloat(
    localStorage.getItem("labcast_exam_split") || "0.45",
  );
  if (!isNaN(savedSplit) && window.innerWidth >= 900) {
    setSplitRatio(savedSplit);
  }

  function startColDrag(e) {
    if (window.innerWidth < 900) return;
    isDraggingCol = true;
    document.body.classList.add("is-resizing", "is-resizing-col");
    if (e.preventDefault) e.preventDefault();
  }

  if (gutter) {
    gutter.addEventListener("mousedown", (e) => {
      startColDrag(e);
    });
    gutter.addEventListener(
      "touchstart",
      (e) => {
        if (e.touches.length === 1) startColDrag(e.touches[0]);
      },
      { passive: false },
    );

    gutter.addEventListener("dblclick", () => {
      setSplitRatio(0.45);
    });
  }

  window.addEventListener("mousemove", (e) => {
    if (isDraggingCol && workspace) {
      const rect = workspace.getBoundingClientRect();
      const offset = e.clientX - rect.left;
      const ratio = offset / rect.width;
      setSplitRatio(ratio);
    }
  });

  window.addEventListener(
    "touchmove",
    (e) => {
      if (isDraggingCol && workspace && e.touches.length === 1) {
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
      updateMonacoLayout();
    }
  }

  window.addEventListener("mouseup", endColDrag);
  window.addEventListener("touchend", endColDrag);

  const consoleGutter = document.getElementById("console-gutter");
  const consoleDrawer = document.getElementById("console-drawer");
  const consoleHeader = consoleDrawer.querySelector(".console-header");
  let isDraggingRow = false;
  let startRowY = 0;
  let startConsoleHeight = 0;
  let startRightPaneHeight = 0;
  const DEFAULT_CONSOLE_HEIGHT = 300;

  function setConsoleHeight(height) {
    if (!consoleDrawer || !rightPane) return;
    const paneHeight =
      rightPane.clientHeight || rightPane.getBoundingClientRect().height;
    const minHeight = consoleHeader.offsetHeight;
    const maxHeight = Math.max(minHeight + 60, paneHeight - 100);
    const clamped = Math.max(
      minHeight,
      Math.min(maxHeight, Math.round(height)),
    );

    consoleDrawer.style.flex = `0 0 ${clamped}px`;
    consoleDrawer.style.height = `${clamped}px`;
    consoleDrawer.style.maxHeight = `${clamped}px`;

    try {
      if (clamped > minHeight) {
        localStorage.setItem("labcast_exam_console_height", clamped.toString());
      }
    } catch (_) {}

    updateMonacoLayout();
  }

  const savedConsoleHeight = parseFloat(
    localStorage.getItem("labcast_exam_console_height") ||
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
    startRightPaneHeight =
      rightPane.clientHeight || rightPane.getBoundingClientRect().height;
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
      if (curHeight <= consoleHeader.offsetHeight + 1) {
        setConsoleHeight(DEFAULT_CONSOLE_HEIGHT);
      } else {
        setConsoleHeight(consoleHeader.offsetHeight);
      }
    });
  });

  window.addEventListener("mousemove", (e) => {
    if (isDraggingRow) {
      const deltaY = startRowY - e.clientY;
      const minHeight = consoleHeader.offsetHeight;
      const maxHeight = Math.max(minHeight + 60, startRightPaneHeight - 100);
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
        const minHeight = consoleHeader.offsetHeight;
        const maxHeight = Math.max(minHeight + 60, startRightPaneHeight - 100);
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
    if (collapsedPane === "left") {
      leftPane.classList.add("pane-collapsed");
      leftPane.classList.remove("pane-full");
      rightPane.classList.add("pane-full");
      rightPane.classList.remove("pane-collapsed");

      gutter.classList.add("gutter-collapsed-left");
      gutter.classList.remove("gutter-collapsed-right");
      gutter.removeAttribute("title");

      if (gutterRestoreBtn && gutterRestoreIcon) {
        gutterRestoreIcon.innerHTML = RESTORE_ARROW_RIGHT;
        gutterRestoreBtn.title = "Restore Question";
        gutterRestoreBtn.setAttribute("aria-label", "Restore Question");
        gutterRestoreBtn.hidden = false;
      }

      if (collapseVideoBtn) {
        collapseVideoBtn.disabled = true;
      }
      if (collapseEditorBtn) {
        collapseEditorBtn.disabled = true;
        collapseEditorBtn.title =
          "Cannot collapse editor while question is collapsed";
      }
    } else if (collapsedPane === "editor") {
      rightPane.classList.add("pane-collapsed");
      rightPane.classList.remove("pane-full");
      leftPane.classList.add("pane-full");
      leftPane.classList.remove("pane-collapsed");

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
          "Cannot collapse question while editor is collapsed";
      }
    } else {
      leftPane.classList.remove("pane-collapsed", "pane-full");
      rightPane.classList.remove("pane-collapsed", "pane-full");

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
        collapseVideoBtn.title = "Collapse question pane to code full screen";
      }
      if (collapseEditorBtn) {
        collapseEditorBtn.disabled = false;
        collapseEditorBtn.title = "Collapse editor for full screen question";
      }

      if (window.innerWidth >= 900) {
        const curSplit = parseFloat(
          localStorage.getItem("labcast_exam_split") || "0.45",
        );
        setSplitRatio(curSplit);
      }
    }

    updateMonacoLayout();
  }

  function collapseLeftPane() {
    if (collapsedPane === "editor") return;
    collapsedPane = "left";
    updateCollapseState();
  }

  function collapseEditor() {
    if (collapsedPane === "left") return;
    collapsedPane = "editor";
    updateCollapseState();
  }

  function restorePanes() {
    collapsedPane = null;
    updateCollapseState();
  }

  if (collapseVideoBtn) {
    collapseVideoBtn.addEventListener("click", collapseLeftPane);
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
  if (toggleConsoleBtn) {
    toggleConsoleBtn.addEventListener("click", () => {
      const curHeight = consoleDrawer.getBoundingClientRect().height;
      if (curHeight <= consoleHeader.offsetHeight + 1) {
        const saved = parseFloat(
          localStorage.getItem("labcast_exam_console_height") ||
            String(DEFAULT_CONSOLE_HEIGHT),
        );
        setConsoleHeight(saved > consoleHeader.offsetHeight ? saved : DEFAULT_CONSOLE_HEIGHT);
      } else {
        setConsoleHeight(consoleHeader.offsetHeight);
      }
    });
  }

  window.addEventListener("resize", () => {
    if (window.innerWidth >= 900) {
      if (collapsedPane) {
        updateCollapseState();
      } else {
        const currentSplit = parseFloat(
          localStorage.getItem("labcast_exam_split") || "0.45",
        );
        setSplitRatio(currentSplit);
      }
    } else {
      if (leftPane) {
        leftPane.style.flex = "";
        leftPane.style.maxWidth = "";
      }
      if (rightPane) {
        rightPane.style.flex = "";
        rightPane.style.maxWidth = "";
      }
    }
    updateMonacoLayout();
  });

  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#039;");
  }

  const fsModal = document.getElementById("fullscreen-barrier-modal");
  const fsBtn = document.getElementById("btn-enter-fullscreen");
  const fsWarning = document.getElementById("fs-barrier-warning");
  const resumeLockedBtn = document.getElementById("btn-resume-locked-exam");
  const warningToast = document.getElementById("exam-warning-toast");
  const warningTitleEl = document.getElementById("exam-warning-title");
  const warningTextEl = document.getElementById("exam-warning-text");
  const integrityEvents = new Map();
  let isSessionLocked = false;
  let hasEnteredFullscreen = false;

  function isFullscreen() {
    return Boolean(
      document.fullscreenElement ||
      document.webkitFullscreenElement ||
      document.mozFullScreenElement ||
      document.msFullscreenElement,
    );
  }

  function enterFullscreen() {
    const el = document.documentElement;
    const rfs =
      el.requestFullscreen ||
      el.webkitRequestFullscreen ||
      el.mozRequestFullScreen ||
      el.msRequestFullscreen;
    if (rfs) {
      return rfs.call(el);
    }
    return Promise.reject(new Error("Fullscreen API not supported"));
  }

  function ensureFullscreen() {
    if (isFullscreen()) {
      hasEnteredFullscreen = true;
      if (fsModal) fsModal.style.display = "none";
      if (fsWarning) fsWarning.style.display = "none";
      if (navigator.keyboard?.lock) {
        navigator.keyboard.lock(["Escape"]).catch(() => {});
      }
      return Promise.resolve();
    }
    return enterFullscreen()
      .then(() => {
        hasEnteredFullscreen = true;
        if (fsModal) fsModal.style.display = "none";
        if (fsWarning) fsWarning.style.display = "none";
        if (navigator.keyboard?.lock) {
          navigator.keyboard.lock(["Escape"]).catch(() => {});
        }
      })
      .catch(() => {
        if (!isFullscreen() && fsModal && !isSessionLocked) {
          fsModal.style.display = "flex";
        }
      });
  }

  if (fsBtn) {
    fsBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      ensureFullscreen();
    });
  }

  if (fsModal) {
    fsModal.addEventListener("click", () => {
      ensureFullscreen();
    });
  }

  if (resumeLockedBtn) {
    resumeLockedBtn.addEventListener("click", () => {
      ensureFullscreen();
    });
  }

  window.addEventListener("click", () => {
    if (!isFullscreen() && !isSessionLocked) {
      ensureFullscreen();
    }
  });

  window.addEventListener("keydown", (e) => {
    if (e.defaultPrevented || (terminalDrawer.contains(e.target) && e.key !== "Enter")) return;
    if (
      (e.ctrlKey || e.metaKey) &&
      e.shiftKey &&
      e.key === "Enter" &&
      (!monacoInstance || !monacoInstance.hasTextFocus())
    ) {
      e.preventDefault();
      submitActiveCode();
      return;
    }

    if (
      (e.ctrlKey || e.metaKey) &&
      !e.shiftKey &&
      e.key === "Enter" &&
      (!monacoInstance || !monacoInstance.hasTextFocus())
    ) {
      e.preventDefault();
      runSampleTests();
      return;
    }

    if (
      (e.ctrlKey || e.metaKey) &&
      (e.key === "c" || e.key === "C") &&
      isExecuting &&
      (!monacoInstance || monacoInstance.getSelection().isEmpty())
    ) {
      stopExecution("interrupted");
      return;
    }

    if (!isFullscreen() && !isSessionLocked) {
      ensureFullscreen();
    }
  });

  let lockCountdownTimer = null;
  let lockExpiryCheckTimer = null;
  let lockDeadlineMs = null;

  function formatLockTimer(seconds) {
    const clamped = Math.max(0, Math.ceil(seconds));
    const mins = String(Math.floor(clamped / 60)).padStart(2, "0");
    const secs = String(clamped % 60).padStart(2, "0");
    return `${mins}:${secs}`;
  }

  function clearLockTimers() {
    if (lockCountdownTimer) {
      clearInterval(lockCountdownTimer);
      lockCountdownTimer = null;
    }
    if (lockExpiryCheckTimer) {
      clearTimeout(lockExpiryCheckTimer);
      lockExpiryCheckTimer = null;
    }
    lockDeadlineMs = null;
  }

  async function reportEvent(event_type, detail) {
    if (isSessionLocked) return;
    const now = Date.now();
    if (now - (integrityEvents.get(event_type) || 0) < 5000) return;
    integrityEvents.set(event_type, now);
    if (event_type !== "RIGHT_CLICK_ATTEMPT" && dirty.size > 0) {
      await flushDrafts().catch(() => {});
    }
    try {
      const response = await fetch(data.infractionApiUrl, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRFToken": data.csrfToken },
        body: JSON.stringify({ event_type, detail }),
      });
      if (!response.ok) return;
      const result = await response.json();
      if (result.infraction_count > 0) {
        document.body.classList.add("exam-infraction-active");
      }
      if (result.is_locked) {
        showLock(true, result.lock_reason, result.lock_remaining_seconds);
      }
    } catch (_) {}
  }

  function showLock(locked, reason, remainingSeconds) {
    const wasLocked = isSessionLocked;
    isSessionLocked = locked;
    terminalDrawer.inert = locked;
    const modal = document.getElementById("exam-locked-modal");
    const countdownWrap = document.getElementById("locked-countdown-wrap");
    const countdownTimer = document.getElementById("locked-countdown-timer");
    document.getElementById("locked-modal-reason").textContent = reason || "";
    modal.style.display = locked ? "flex" : "none";
    if (locked && fsModal) fsModal.style.display = "none";
    if (!locked && !isFullscreen() && fsModal) fsModal.style.display = "flex";
    monacoInstance?.updateOptions({ readOnly: locked });

    if (!locked) {
      clearLockTimers();
      if (countdownWrap) countdownWrap.style.display = "none";
      return;
    }

    if (typeof remainingSeconds === "number" && Number.isFinite(remainingSeconds)) {
      const nextDeadlineMs = Date.now() + Math.max(0, remainingSeconds) * 1000;
      if (!wasLocked || lockDeadlineMs === null || Math.abs(nextDeadlineMs - lockDeadlineMs) > 2000) {
        clearLockTimers();
        lockDeadlineMs = nextDeadlineMs;
        const updateClock = () => {
          const secsLeft = Math.max(0, Math.ceil((lockDeadlineMs - Date.now()) / 1000));
          if (countdownTimer) countdownTimer.textContent = formatLockTimer(secsLeft);
          if (secsLeft <= 0 && !lockExpiryCheckTimer) {
            clearInterval(lockCountdownTimer);
            lockCountdownTimer = null;
            lockExpiryCheckTimer = setTimeout(() => {
              refreshSession().catch(() => {});
            }, 800);
          }
        };
        if (countdownWrap) countdownWrap.style.display = "block";
        updateClock();
        if (lockDeadlineMs > Date.now()) {
          lockCountdownTimer = setInterval(updateClock, 250);
        }
      }
    } else {
      clearLockTimers();
      if (countdownWrap) countdownWrap.style.display = "none";
    }
  }

  async function refreshSession() {
    const response = await fetch(data.sessionStatusUrl, { cache: "no-store" });
    const result = response.ok ? await response.json() : null;
    if ([401, 403, 404].includes(response.status) || result?.status === "SUBMITTED"
        || result?.exam_status === "ENDED") {
      clearLockTimers();
      terminal.dispose();
      stopSessionEvents();
      location.reload();
      return;
    }
    if (result) showLock(result.is_locked, result.lock_reason, result.lock_remaining_seconds);
  }

  document.addEventListener("visibilitychange", () => {
    if (document.hidden) reportEvent("TAB_SWITCH", "Exam tab hidden");
  });

  function handleFullscreenChange() {
    if (isFullscreen()) {
      hasEnteredFullscreen = true;
      if (fsModal) fsModal.style.display = "none";
      if (fsWarning) fsWarning.style.display = "none";
      if (navigator.keyboard?.lock) {
        navigator.keyboard.lock(["Escape"]).catch(() => {});
      }
    } else {
      if (hasEnteredFullscreen) {
        reportEvent("FULLSCREEN_EXIT", "Exited fullscreen");
        if (fsWarning) fsWarning.style.display = "block";
      }
      if (fsModal && !isSessionLocked) {
        fsModal.style.display = "flex";
      }
    }
  }

  ["fullscreenchange", "webkitfullscreenchange", "mozfullscreenchange", "MSFullscreenChange"].forEach((evt) => {
    document.addEventListener(evt, handleFullscreenChange);
  });

  window.addEventListener("blur", () => reportEvent("FOCUS_LOST", "Exam window lost focus"));

  const finishForm = document.getElementById("finish-exam-form");
  finishForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (savingAnswer || isSessionLocked) return;
    if (isExecuting) stopExecution("turn-in");
    savingAnswer = true;
    const button = document.getElementById("btn-confirm-finish");
    const message = document.getElementById("finish-exam-modal-msg");
    button.disabled = true;
    if (monacoInstance) monacoInstance.updateOptions({ readOnly: true });
    try {
      await flushDrafts();
      const failed = [];
      for (const [index, question] of questions.entries()) {
        const code = question.submitted_code;
        const language = question.submitted_language;
        if (!code?.trim()) continue;
        if (question.definition) {
          if (!window.ExamResults.tested(question)) continue;
          const stored = versionedResults.get(question.id);
          if (stored?.source !== code || stored.language !== language || stored.status !== "passed") {
            if (question.browser_check !== "passed") failed.push(`Q${index + 1}. ${question.title}`);
          }
          continue;
        }
        message.textContent = `Checking answer ${index + 1} of ${questions.length}…`;
        const check = await evaluator.checkSource(question, code, language);
        await sendSource({
          action: "check", question_id: question.id, code, language, browser_check: check.status,
        });
        if (evaluator.needsConfirmation(check)) failed.push(`Q${index + 1}. ${question.title}`);
      }
      if (failed.length && !await evaluator.confirmSubmission(
        "These answers didn’t pass all test cases: " + failed.join("; ") + ". Turn in anyway?",
        "Turn in anyway",
      )) {
        window.closeFinishExamModal();
        return;
      }
      HTMLFormElement.prototype.submit.call(finishForm);
    } catch (error) {
      message.textContent = error.message;
    } finally {
      savingAnswer = false;
      button.disabled = isSessionLocked;
      if (monacoInstance) monacoInstance.updateOptions({ readOnly: isSessionLocked });
    }
  });

  window.addEventListener("pagehide", () => {
    const payload = new FormData();
    payload.set("join_token", data.joinToken);
    payload.set("csrfmiddlewaretoken", data.csrfToken);
    navigator.sendBeacon(`/exam/${data.examCode}/beacon/leave/`, payload);
  });

  renderNavigationPills();
  loadActiveQuestionDetails();
  renderTestcaseDrawer();
  showLock(Boolean(data.isLocked), data.lockReason, data.lockRemainingSeconds);
  if (!isSessionLocked) ensureFullscreen();
  if (typeof require === "function") {
    setupMonaco();
  } else {
    const loader = document.createElement("script");
    loader.src = data.monacoLoader || `${window.RUNTIME_ASSETS_URL}vendor/monaco/vs/loader.js`;
    loader.onload = () => setupMonaco();
    loader.onerror = () => {
      runStatus.textContent = "Editor failed to load. Reload to retry.";
    };
    document.head.append(loader);
  }
  const stopSessionEvents = window.watchRoom(data.roomEventsUrl, refreshSession);
})();
