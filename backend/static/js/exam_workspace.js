// SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
// Student exam workspace: question navigation, monaco editor, LeetCode-style test runner.

/* global require, monaco, marked, STUDENT_EXAM_DATA */

(function initStudentWorkspace() {
  const data = window.STUDENT_EXAM_DATA;
  if (!data) return;

  const questions = Array.isArray(data.questions) ? data.questions : [];
  let activeQIndex = 0;
  let activeTestcaseIndex = 0;
  let activeResultCaseIndex = 0;
  let lastTestResults = [];

  const pillsContainer = document.getElementById("question-pills-container");
  const progressTextEl = document.getElementById("exam-progress-text");
  const paneTitleEl = document.getElementById("pane-question-title");
  const paneStatusEl = document.getElementById("pane-question-status");
  const markdownViewEl = document.getElementById("question-markdown-view");
  const sampleCasesEl = document.getElementById("sample-cases-container");
  const langSelect = document.getElementById("code-language");
  const runBtn = document.getElementById("btn-run");
  const resetCodeBtn = document.getElementById("btn-reset-code");
  const runStatus = document.getElementById("run-status");

  // Drawer tabs
  const tabTestcaseBtn = document.getElementById("tab-btn-testcase");
  const tabResultsBtn = document.getElementById("tab-btn-test-results");
  const drawerTestcase = document.getElementById("drawer-tab-testcase");
  const drawerResults = document.getElementById("drawer-tab-results");

  // Testcase tab elements
  const testcaseTabsContainer = document.getElementById(
    "testcase-tabs-container",
  );
  const testcaseParamsDisplay = document.getElementById(
    "testcase-params-display",
  );

  // Result tab elements
  const resultStatusBanner = document.getElementById("result-status-banner");
  const resultCaseTabsContainer = document.getElementById(
    "result-case-tabs-container",
  );
  const resultCaseDetail = document.getElementById("result-case-detail");

  let monacoInstance = null;
  let codeWorker = null;
  let activeExecutionId = 0;

  // ---------------------------------------------------------------------------
  // LeetCode Boilerplate Generators
  // ---------------------------------------------------------------------------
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
    if (q.starter_code && q.starter_code[lang]) {
      return q.starter_code[lang];
    }
    return getGeneratedBoilerplate(q, lang);
  }

  // ---------------------------------------------------------------------------
  // Local storage helpers
  // ---------------------------------------------------------------------------
  function getStorageKey(qId, lang) {
    return `exam_${data.examCode}_q${qId}_${lang}`;
  }

  function getSavedCode(q, lang, fallbackSubmitted) {
    if (fallbackSubmitted) return fallbackSubmitted;
    return (
      localStorage.getItem(getStorageKey(q.id, lang)) ||
      getQuestionStarterCode(q, lang)
    );
  }

  function saveCode(qId, lang, code) {
    try {
      localStorage.setItem(getStorageKey(qId, lang), code);
    } catch (_) {}
  }

  // ---------------------------------------------------------------------------
  // Monaco Initialization
  // ---------------------------------------------------------------------------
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
    require.config({ paths: { vs: "/static/vendor/monaco/vs" } });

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
        fontSize: 13,
        fontFamily: "'JetBrains Mono', 'Fira Code', monospace",
        tabSize: 4,
        insertSpaces: true,
        lineNumbers: "on",
        scrollBeyondLastLine: false,
        contextmenu: false,
      });

      container.addEventListener("contextmenu", handleContextMenu, true);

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
        if (!monacoInstance || !questions[activeQIndex]) return;
        const currentLang = langSelect.value;
        const currentCode = monacoInstance.getValue();
        saveCode(questions[activeQIndex].id, currentLang, currentCode);
      });

      // Ctrl+Enter or Cmd+Enter to run test cases
      monacoInstance.addCommand(
        monaco.KeyMod.CtrlCmd | monaco.KeyCode.Enter,
        function () {
          if (runBtn) runBtn.click();
        },
      );
    });
  }

  langSelect.addEventListener("change", function () {
    if (!monacoInstance || !questions[activeQIndex]) return;
    const newLang = langSelect.value;
    const model = monacoInstance.getModel();
    if (model) {
      monaco.editor.setModelLanguage(model, getMonacoLang(newLang));
      const code = getSavedCode(questions[activeQIndex], newLang);
      monacoInstance.setValue(code);
    }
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

  // ---------------------------------------------------------------------------
  // Worker runner lifecycle
  // ---------------------------------------------------------------------------
  function getCodeWorker() {
    if (!codeWorker) {
      codeWorker = new Worker("/static/js/workers/code_runner.js");
    }
    return codeWorker;
  }

  function executeCodeOnce(
    language,
    code,
    stdinText,
    harnessMeta,
    onStdout,
    onStderr,
    onDone,
  ) {
    const worker = getCodeWorker();
    const id = ++activeExecutionId;

    function handleMessage(e) {
      if (e.data.id !== id) return;
      if (e.data.type === "stdout") onStdout(e.data.text);
      if (e.data.type === "stderr") onStderr(e.data.text);
      if (e.data.type === "done") {
        worker.removeEventListener("message", handleMessage);
        onDone(e.data);
      }
    }

    worker.addEventListener("message", handleMessage);
    worker.postMessage({
      id,
      language,
      code,
      stdin: stdinText || "",
      harnessMeta: harnessMeta || null,
    });
  }

  // ---------------------------------------------------------------------------
  // Drawer Tab Switching
  // ---------------------------------------------------------------------------
  window.switchDrawerTab = function (tab) {
    if (tab === "testcase") {
      tabTestcaseBtn.classList.add("active");
      tabResultsBtn.classList.remove("active");
      drawerTestcase.style.display = "block";
      drawerResults.style.display = "none";
    } else {
      tabResultsBtn.classList.add("active");
      tabTestcaseBtn.classList.remove("active");
      drawerResults.style.display = "block";
      drawerTestcase.style.display = "none";
    }
  };

  // ---------------------------------------------------------------------------
  // Testcase Tab UI Rendering
  // ---------------------------------------------------------------------------
  function renderTestcaseDrawer() {
    testcaseTabsContainer.innerHTML = "";
    testcaseParamsDisplay.innerHTML = "";

    const q = questions[activeQIndex];
    if (!q) return;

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
        <div class="p-2 text-xs text-muted" style="background: rgba(255, 255, 255, 0.05); border-radius: 8px;">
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

  // ---------------------------------------------------------------------------
  // Navigation & Question State
  // ---------------------------------------------------------------------------
  function renderNavigationPills() {
    pillsContainer.innerHTML = "";
    let solvedCount = 0;

    questions.forEach((q, idx) => {
      if (q.passed) solvedCount++;
      const pill = document.createElement("button");
      pill.type = "button";
      pill.className =
        "q-pill" +
        (idx === activeQIndex ? " active" : "") +
        (q.passed ? " passed" : "");
      pill.innerHTML = `<span>Q${idx + 1}</span>${q.passed ? '<i class="fa-solid fa-check"></i>' : ""}`;
      pill.title = q.title || `Question ${idx + 1}`;
      pill.addEventListener("click", () => {
        selectQuestion(idx);
      });
      pillsContainer.appendChild(pill);
    });

    progressTextEl.textContent = `${solvedCount} / ${questions.length} Solved`;
  }

  function selectQuestion(idx) {
    if (idx === activeQIndex && monacoInstance) return;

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
    renderTestcaseDrawer();
    clearResultsDrawer();
  }

  function clearResultsDrawer() {
    resultStatusBanner.innerHTML =
      "<div class='text-xs text-muted'>Click <strong>Run</strong> to evaluate against test cases.</div>";
    resultCaseTabsContainer.style.display = "none";
    resultCaseTabsContainer.innerHTML = "";
    resultCaseDetail.innerHTML = "";
  }

  // ---------------------------------------------------------------------------
  // Markdown Rendering (marked.js)
  // ---------------------------------------------------------------------------
  function renderMarkdown(rawText) {
    const raw = (rawText || "").trim();
    if (!raw) {
      return "<p class='text-muted'>No problem statement provided.</p>";
    }
    if (typeof window.marked !== "undefined") {
      const parseFn =
        typeof window.marked.parse === "function"
          ? window.marked.parse
          : typeof window.marked === "function"
            ? window.marked
            : null;
      if (parseFn) {
        try {
          if (typeof window.marked.setOptions === "function") {
            window.marked.setOptions({ gfm: true, breaks: true });
          }
          return parseFn(raw);
        } catch (err) {
          console.error("marked parsing error:", err);
        }
      }
    }
    return escapeHtml(raw);
  }

  function loadActiveQuestionDetails() {
    const q = questions[activeQIndex];
    if (!q) return;

    paneTitleEl.innerHTML = `<i class="fa-solid fa-file-lines"></i> Q${activeQIndex + 1}: ${escapeHtml(q.title)}`;
    if (q.passed) {
      paneStatusEl.innerHTML =
        '<span class="badge badge-success"><i class="fa-solid fa-check"></i> Solved</span>';
    } else {
      paneStatusEl.innerHTML =
        '<span class="badge badge-pending">Not solved</span>';
    }

    // Markdown problem statement
    const rawMarkdown = q.description_markdown || "";
    markdownViewEl.innerHTML = renderMarkdown(rawMarkdown);

    // Sample test cases on left pane
    sampleCasesEl.innerHTML = "";
    const visibleCases = (q.test_cases || []).filter((tc) => !tc.is_hidden);
    if (visibleCases.length === 0) {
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

    // Load code into Monaco
    if (monacoInstance) {
      const preferredLang = q.submitted_language || langSelect.value;
      langSelect.value = preferredLang;
      const code = getSavedCode(q, preferredLang, q.submitted_code);
      monacoInstance.setValue(code);
      const model = monacoInstance.getModel();
      if (model)
        monaco.editor.setModelLanguage(model, getMonacoLang(preferredLang));
    }
  }

  // ---------------------------------------------------------------------------
  // Run Button & Test Evaluation (LeetCode Style)
  // ---------------------------------------------------------------------------
  if (runBtn) {
    runBtn.addEventListener("click", function () {
      if (!monacoInstance || !questions[activeQIndex]) return;

      const q = questions[activeQIndex];
      const testCases = q.test_cases || [];
      if (testCases.length === 0) {
        alert("This question has no test cases configured.");
        return;
      }

      const code = monacoInstance.getValue();
      const lang = langSelect.value;

      window.switchDrawerTab("results");
      runStatus.textContent = "Running...";
      resultStatusBanner.innerHTML = `
        <div class="flex items-center gap-1 text-sm">
          <i class="fa-solid fa-spinner fa-spin text-primary"></i>
          <span>Evaluating test cases...</span>
        </div>
      `;
      resultCaseTabsContainer.style.display = "none";
      resultCaseDetail.innerHTML = "";

      let passedCount = 0;
      let totalDuration = 0;
      const testResults = [];
      let currentIdx = 0;

      function runNextTestCase() {
        if (currentIdx >= testCases.length) {
          // All test cases finished
          renderFinalTestResults(
            q,
            testResults,
            passedCount,
            totalDuration,
            code,
            lang,
          );
          return;
        }

        const tc = testCases[currentIdx];
        let stdoutBuffer = "";
        let stderrBuffer = "";

        // Build args list for LeetCode harness
        const isConsoleMode =
          (q.takes_input === false &&
            (!q.parameters || q.parameters.length === 0)) ||
          q.function_name === "main";
        const argsList = [];
        if (!isConsoleMode && Array.isArray(q.parameters)) {
          q.parameters.forEach((p) => {
            const rawVal =
              tc.input_params && tc.input_params[p.name] !== undefined
                ? tc.input_params[p.name]
                : "";
            let parsed = rawVal;
            try {
              parsed = JSON.parse(rawVal);
            } catch (_) {}
            argsList.push(parsed);
            if (lang === "c") {
              const isArr =
                (p.type || "").includes("list") ||
                (p.type || "").includes("*") ||
                (p.type || "").includes("[]");
              if (isArr) {
                argsList.push(Array.isArray(parsed) ? parsed.length : 0);
              }
            }
          });
        }

        const harnessMeta = isConsoleMode
          ? null
          : {
              functionName: q.function_name || "solve",
              returnType: q.return_type || "void",
              takesInput: q.takes_input !== false,
              parameters: q.parameters || [],
              argsList: argsList,
            };

        const caseStart = Date.now();
        executeCodeOnce(
          lang,
          code,
          tc.input_data || "",
          harnessMeta,
          function (out) {
            stdoutBuffer += out;
          },
          function (err) {
            stderrBuffer += err;
          },
          function (done) {
            const caseDuration = Date.now() - caseStart;
            totalDuration += caseDuration;

            // Check if returned value was emitted via __LABCAST_RETURN__:
            let actualValue = "";
            let cleanedStdout = "";
            const lines = stdoutBuffer.split("\n");
            const cleanLines = [];

            for (const line of lines) {
              if (line.startsWith("__LABCAST_RETURN__:")) {
                actualValue = line
                  .substring("__LABCAST_RETURN__:".length)
                  .trim();
              } else {
                cleanLines.push(line);
              }
            }
            cleanedStdout = cleanLines.join("\n").trim();

            if (!actualValue) {
              actualValue = cleanedStdout;
            }

            // Normalization comparison (JSON or string)
            const expectedClean = (tc.expected_output || "")
              .replace(/\r\n/g, "\n")
              .trim();
            const actualClean = actualValue.replace(/\r\n/g, "\n").trim();

            let isMatch = actualClean === expectedClean;
            if (!isMatch) {
              try {
                const jActual = JSON.parse(actualClean);
                const jExpected = JSON.parse(expectedClean);
                isMatch = JSON.stringify(jActual) === JSON.stringify(jExpected);
              } catch (_) {}
            }

            if (isMatch) passedCount++;

            testResults.push({
              order: tc.order || currentIdx + 1,
              is_hidden: tc.is_hidden,
              passed: isMatch,
              actual_output: actualClean,
              expected_output: expectedClean,
              input_params: tc.input_params || {},
              input_data: tc.input_data || "",
              stdout: cleanedStdout,
              error: stderrBuffer,
              durationMs: caseDuration,
            });

            currentIdx++;
            runNextTestCase();
          },
        );
      }

      runNextTestCase();
    });
  }

  function renderFinalTestResults(
    q,
    testResults,
    passedCount,
    totalDuration,
    code,
    lang,
  ) {
    lastTestResults = testResults;
    const allPassed = passedCount === testResults.length;
    runStatus.textContent = allPassed ? "Accepted" : "Wrong Answer";

    // Overall banner
    if (allPassed) {
      resultStatusBanner.innerHTML = `
        <div class="leetcode-status-line">
          <span class="text-success" style="color: var(--success);"><i class="fa-solid fa-check"></i><span>Accepted</span></span>
          <span class="text-xs text-muted" style="font-weight: 400;">Runtime: ${totalDuration} ms</span>
        </div>
      `;
      q.passed = true;
      q.submitted_code = code;
      q.submitted_language = lang;
      renderNavigationPills();
      paneStatusEl.innerHTML =
        '<span class="badge badge-success"><i class="fa-solid fa-check"></i> Solved</span>';
    } else {
      const anyError = testResults.some((r) => r.error);
      const titleText = anyError ? "Runtime Error" : "Wrong Answer";
      resultStatusBanner.innerHTML = `
        <div class="leetcode-status-line">
          <span class="text-danger" style="color: var(--destructive);"><i class="fa-solid fa-times"></i><span>${titleText}</span></span>
          <span class="text-xs text-muted" style="font-weight: 400;">Runtime: ${totalDuration} ms &middot; ${passedCount}/${testResults.length} passed</span>
        </div>
      `;
    }

    // Render case selector tabs
    resultCaseTabsContainer.className = "leetcode-case-row";
    resultCaseTabsContainer.style.display = "flex";
    resultCaseTabsContainer.innerHTML = "";

    testResults.forEach((r, idx) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className =
        "leetcode-case-btn" + (idx === activeResultCaseIndex ? " active" : "");
      const icon = r.passed
        ? '<i class="fa-solid fa-check text-success" style="color: var(--success); margin-left: 0.25rem;"></i>'
        : '<i class="fa-solid fa-times text-danger" style="color: var(--destructive); margin-left: 0.25rem;"></i>';
      btn.innerHTML = `Case ${idx + 1} ${icon}`;
      btn.addEventListener("click", () => {
        activeResultCaseIndex = idx;
        renderActiveResultCaseDetail(q);
        renderResultTabsSelection();
      });
      resultCaseTabsContainer.appendChild(btn);
    });

    renderActiveResultCaseDetail(q);

    // Save to backend
    fetch(data.submitApiUrl, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-CSRFToken": data.csrfToken,
      },
      body: JSON.stringify({
        question_id: q.id,
        language: lang,
        code: code,
        passed: allPassed,
        test_results: testResults,
      }),
    })
      .then((res) => res.json())
      .then((resData) => {
        if (resData.all_passed) {
          progressTextEl.textContent = `${questions.length} / ${questions.length} Solved`;
        }
      })
      .catch((_) => {});
  }

  function renderResultTabsSelection() {
    const btns = resultCaseTabsContainer.querySelectorAll("button");
    btns.forEach((btn, idx) => {
      btn.className =
        "leetcode-case-btn" + (idx === activeResultCaseIndex ? " active" : "");
    });
  }

  function renderActiveResultCaseDetail(q) {
    if (!lastTestResults || !lastTestResults[activeResultCaseIndex]) return;
    const r = lastTestResults[activeResultCaseIndex];

    let inputHtml = "";
    if (q.takes_input !== false) {
      const params = q.parameters || [];
      if (params.length > 0) {
        params.forEach((p) => {
          const val =
            r.input_params && r.input_params[p.name] !== undefined
              ? r.input_params[p.name]
              : "";
          inputHtml += `
            <div class="leetcode-label">${escapeHtml(p.name)} =</div>
            <div class="leetcode-box">${escapeHtml(val || "(none)")}</div>
          `;
        });
      } else {
        inputHtml = `
          <div class="leetcode-label">input =</div>
          <div class="leetcode-box">${escapeHtml(r.input_data || "(none)")}</div>
        `;
      }
    } else {
      inputHtml = `
        <div class="leetcode-label">input =</div>
        <div class="leetcode-box">(No input required)</div>
      `;
    }

    const outputColor = r.passed ? "var(--success)" : "var(--destructive)";
    resultCaseDetail.innerHTML = `
      ${inputHtml}
      <div class="leetcode-label">output =</div>
      <div class="leetcode-box" style="color: ${outputColor}; font-weight: 600;">${escapeHtml(r.actual_output || "(No output)")}</div>
      <div class="leetcode-label">expected =</div>
      <div class="leetcode-box">${escapeHtml(r.expected_output || "")}</div>
      ${r.stdout ? `<div class="leetcode-label">stdout =</div><div class="leetcode-box">${escapeHtml(r.stdout)}</div>` : ""}
      ${r.error ? `<div class="leetcode-label" style="color: var(--destructive);">error =</div><div class="leetcode-box" style="color: var(--destructive);">${escapeHtml(r.error)}</div>` : ""}
    `;
  }

  // ---------------------------------------------------------------------------
  // Finish & Submit Exam Modal
  // ---------------------------------------------------------------------------
  window.openFinishExamModal = function () {
    const modal = document.getElementById("finish-exam-modal");
    const msgEl = document.getElementById("finish-exam-modal-msg");
    const confirmBtn = document.getElementById("btn-confirm-finish");

    const solvedCount = questions.filter((q) => q.passed).length;
    const totalCount = questions.length;

    if (solvedCount < totalCount) {
      msgEl.innerHTML = `
        <div class="card p-2 mb-2" style="background: var(--surface-container-high); border-left: 4px solid var(--destructive);">
          <strong class="text-danger"><i class="fa-solid fa-triangle-exclamation"></i> Cannot submit yet</strong>
          <p class="text-sm text-muted mt-1 mb-0">
            You have only passed <strong>${solvedCount}</strong> of <strong>${totalCount}</strong> questions.
            All questions must pass before you can submit this exam.
          </p>
        </div>
      `;
      confirmBtn.disabled = true;
      confirmBtn.style.opacity = "0.5";
    } else {
      msgEl.innerHTML = `
        <p>All <strong>${totalCount}</strong> questions passed! Are you ready to submit your exam?</p>
        <p class="text-xs text-muted">Once submitted, your solutions are finalized and you cannot make further edits.</p>
      `;
      confirmBtn.disabled = false;
      confirmBtn.style.opacity = "1";
    }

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

  // ---------------------------------------------------------------------------
  // Resizable Split-View (Horizontal gutter dragging)
  // ---------------------------------------------------------------------------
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

  // ---------------------------------------------------------------------------
  // Resizable Console Drawer (Vertical gutter dragging)
  // ---------------------------------------------------------------------------
  const consoleGutter = document.getElementById("console-gutter");
  const consoleDrawer = document.getElementById("console-drawer");
  const consoleHeader = document.getElementById("console-header");
  let isDraggingRow = false;
  let startRowY = 0;
  let startConsoleHeight = 0;
  let startRightPaneHeight = 0;
  const DEFAULT_CONSOLE_HEIGHT = 190;

  function setConsoleHeight(height) {
    if (!consoleDrawer || !rightPane) return;
    const paneHeight =
      rightPane.clientHeight || rightPane.getBoundingClientRect().height;
    const minHeight = 36;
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
      if (curHeight <= 45) {
        setConsoleHeight(DEFAULT_CONSOLE_HEIGHT);
      } else {
        setConsoleHeight(36);
      }
    });
  });

  window.addEventListener("mousemove", (e) => {
    if (isDraggingRow) {
      const deltaY = startRowY - e.clientY;
      const minHeight = 36;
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
        const minHeight = 36;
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

  window.addEventListener("resize", () => {
    if (window.innerWidth >= 900) {
      const currentSplit = parseFloat(
        localStorage.getItem("labcast_exam_split") || "0.45",
      );
      setSplitRatio(currentSplit);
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

  // ---------------------------------------------------------------------------
  // Exam Integrity & Anti-Cheat System
  // ---------------------------------------------------------------------------
  const fsModal = document.getElementById("fullscreen-barrier-modal");
  const fsBtn = document.getElementById("btn-enter-fullscreen");
  const fsWarning = document.getElementById("fs-barrier-warning");
  const warningToast = document.getElementById("exam-warning-toast");
  const warningTitleEl = document.getElementById("exam-warning-title");
  const warningTextEl = document.getElementById("exam-warning-text");
  const antiCheatBadge = document.getElementById("exam-anti-cheat-badge");
  let toastTimeout = null;
  const lastInfractionTimes = {};
  let examSessionStarted = false;

  function isFullscreen() {
    const doc = document;
    return !!(
      doc.fullscreenElement ||
      doc.webkitFullscreenElement ||
      doc.webkitCurrentFullScreenElement ||
      doc.mozFullScreenElement ||
      doc.msFullscreenElement ||
      doc.webkitIsFullScreen ||
      doc.mozFullScreen
    );
  }

  function activateViolationState() {
    document.body.classList.add("exam-infraction-active");
    if (antiCheatBadge) {
      antiCheatBadge.style.display = "inline-flex";
    }
  }

  function showWarningToast(title, message) {
    if (!warningToast) return;
    if (warningTitleEl) warningTitleEl.textContent = title;
    if (warningTextEl) warningTextEl.textContent = message;
    warningToast.style.display = "block";
    if (toastTimeout) clearTimeout(toastTimeout);
    toastTimeout = setTimeout(() => {
      warningToast.style.display = "none";
    }, 5000);
  }

  let lastGlobalInfractionTime = 0;
  let isSessionLocked = Boolean(data.isLocked);
  let lockPollInterval = null;

  function gatherAllDrafts() {
    const drafts = {};
    questions.forEach((q) => {
      const lang = langSelect
        ? langSelect.value
        : q.submitted_language || "python";
      let code = "";
      if (
        monacoInstance &&
        questions[activeQIndex] &&
        questions[activeQIndex].id === q.id
      ) {
        code = monacoInstance.getValue();
      } else {
        code =
          localStorage.getItem(getStorageKey(q.id, lang)) ||
          q.submitted_code ||
          "";
      }
      drafts[q.id] = {
        code: code,
        language: lang,
      };
    });
    return drafts;
  }

  function enterLockedState(reason) {
    isSessionLocked = true;
    const lockedModal = document.getElementById("exam-locked-modal");
    const reasonEl = document.getElementById("locked-modal-reason");
    const waitingState = document.getElementById("locked-waiting-state");
    const resumableState = document.getElementById("locked-resumable-state");

    if (reason && reasonEl) {
      reasonEl.textContent = reason;
    }
    if (waitingState) waitingState.style.display = "block";
    if (resumableState) resumableState.style.display = "none";
    if (lockedModal) lockedModal.style.display = "flex";

    startLockPolling();
  }

  function startLockPolling() {
    if (lockPollInterval || !data.sessionStatusUrl) return;
    lockPollInterval = setInterval(checkSessionStatus, 2500);
  }

  function checkSessionStatus() {
    if (!data.sessionStatusUrl) return;
    fetch(data.sessionStatusUrl)
      .then((res) => res.json())
      .then((resData) => {
        if (resData.status === "SUBMITTED") {
          if (lockPollInterval) {
            clearInterval(lockPollInterval);
            lockPollInterval = null;
          }
          window.location.reload();
          return;
        }

        if (!resData.is_locked && isSessionLocked) {
          const waitingState = document.getElementById("locked-waiting-state");
          const resumableState = document.getElementById(
            "locked-resumable-state",
          );
          if (waitingState) waitingState.style.display = "none";
          if (resumableState) resumableState.style.display = "block";
        }
      })
      .catch(() => {});
  }

  const resumeLockedBtn = document.getElementById("btn-resume-locked-exam");
  if (resumeLockedBtn) {
    resumeLockedBtn.addEventListener("click", () => {
      requestFullscreenMode();
      const lockedModal = document.getElementById("exam-locked-modal");
      if (lockedModal) lockedModal.style.display = "none";
      isSessionLocked = false;
      if (lockPollInterval) {
        clearInterval(lockPollInterval);
        lockPollInterval = null;
      }
    });
  }

  function reportInfraction(eventType, detail) {
    activateViolationState();

    if (
      eventType === "FULLSCREEN_EXIT" ||
      eventType === "TAB_SWITCH" ||
      eventType === "FOCUS_LOST"
    ) {
      enterLockedState(detail);
    }

    const now = Date.now();
    if (
      lastInfractionTimes[eventType] &&
      now - lastInfractionTimes[eventType] < 3000
    ) {
      return;
    }
    if (now - lastGlobalInfractionTime < 1200) {
      return;
    }
    lastInfractionTimes[eventType] = now;
    lastGlobalInfractionTime = now;

    if (!data.infractionApiUrl) return;

    fetch(data.infractionApiUrl, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-CSRFToken": data.csrfToken,
      },
      body: JSON.stringify({
        event_type: eventType,
        detail: detail,
        drafts: gatherAllDrafts(),
      }),
    })
      .then((res) => res.json())
      .then((resData) => {
        if (resData && resData.is_locked) {
          enterLockedState(resData.lock_reason || detail);
        }
      })
      .catch(() => {});
  }

  function showFullscreenBarrier(isViolation, customMsg) {
    if (!fsModal) return;
    if (fsWarning) {
      if (customMsg) {
        const textEl =
          document.getElementById("fs-barrier-warning-text") || fsWarning;
        textEl.textContent = customMsg;
        fsWarning.style.display = "block";
      } else {
        const textEl =
          document.getElementById("fs-barrier-warning-text") || fsWarning;
        textEl.textContent =
          "Rule violation detected: exiting fullscreen is logged and reported to your teacher.";
        fsWarning.style.display = isViolation ? "block" : "none";
      }
    }
    fsModal.style.display = "flex";
  }

  function hideFullscreenBarrier() {
    if (!fsModal) return;
    fsModal.style.display = "none";
  }

  function requestFullscreenMode() {
    const el = document.documentElement;
    const rfs =
      el.requestFullscreen ||
      el.webkitRequestFullscreen ||
      el.mozRequestFullScreen ||
      el.msRequestFullscreen;

    if (rfs) {
      try {
        const promise = rfs.call(el);
        if (promise && typeof promise.then === "function") {
          promise
            .then(() => {
              hideFullscreenBarrier();
              examSessionStarted = true;
              if (
                navigator.keyboard &&
                typeof navigator.keyboard.lock === "function"
              ) {
                navigator.keyboard.lock(["Escape"]).catch(() => {});
              }
            })
            .catch(() => {
              showFullscreenBarrier(
                false,
                "Fullscreen was denied or blocked by your browser. Please allow fullscreen mode to proceed.",
              );
            });
        } else {
          hideFullscreenBarrier();
          examSessionStarted = true;
          if (
            navigator.keyboard &&
            typeof navigator.keyboard.lock === "function"
          ) {
            navigator.keyboard.lock(["Escape"]).catch(() => {});
          }
        }
      } catch (_) {
        showFullscreenBarrier(
          false,
          "Fullscreen was denied or blocked by your browser. Please allow fullscreen mode to proceed.",
        );
      }
    } else {
      hideFullscreenBarrier();
      examSessionStarted = true;
    }
  }

  if (fsBtn) {
    fsBtn.addEventListener("click", requestFullscreenMode);
  }

  function handleFullscreenChange() {
    if (isFullscreen()) {
      hideFullscreenBarrier();
      examSessionStarted = true;
      if (navigator.keyboard && typeof navigator.keyboard.lock === "function") {
        navigator.keyboard.lock(["Escape"]).catch(() => {});
      }
    } else if (examSessionStarted) {
      suppressBlur(1500);
      activateViolationState();
      reportInfraction("FULLSCREEN_EXIT", "Exited full screen mode");
      enterLockedState("Exited full screen mode");
      showWarningToast(
        "Fullscreen Exited",
        "Exiting full screen mode is prohibited. Your exam session has been locked.",
      );
    }
  }

  const fsEvents = [
    "fullscreenchange",
    "webkitfullscreenchange",
    "mozfullscreenchange",
    "MSFullscreenChange",
  ];
  fsEvents.forEach((evt) => {
    document.addEventListener(evt, handleFullscreenChange);
  });

  const fsErrorEvents = [
    "fullscreenerror",
    "webkitfullscreenerror",
    "mozfullscreenerror",
    "MSFullscreenError",
  ];
  fsErrorEvents.forEach((evt) => {
    document.addEventListener(evt, () => {
      showFullscreenBarrier(
        false,
        "Fullscreen request could not be completed. Please click below to grant fullscreen permission.",
      );
    });
  });

  let blurTimeout = null;
  let blurSuppressedUntil = 0;

  function suppressBlur(durationMs) {
    blurSuppressedUntil = Math.max(
      blurSuppressedUntil,
      Date.now() + (durationMs || 1000),
    );
    if (blurTimeout) {
      clearTimeout(blurTimeout);
      blurTimeout = null;
    }
  }

  document.addEventListener("visibilitychange", () => {
    if (!examSessionStarted) return;
    const isHidden = document.visibilityState === "hidden" || document.hidden;
    if (isHidden) {
      suppressBlur(2000);
      activateViolationState();
      reportInfraction("TAB_SWITCH", "Tab switched or window minimized");
      enterLockedState("Tab switched or window minimized");
    } else {
      suppressBlur(2000);
      showWarningToast(
        "Tab Switch Detected",
        "Navigating away from the exam tab is prohibited. Incident recorded and reported to teacher.",
      );
    }
  });

  window.addEventListener("blur", () => {
    if (!examSessionStarted) return;
    if (Date.now() < blurSuppressedUntil) return;
    if (blurTimeout) clearTimeout(blurTimeout);

    blurTimeout = setTimeout(() => {
      blurTimeout = null;
      if (Date.now() < blurSuppressedUntil) return;
      const isHidden = document.visibilityState === "hidden" || document.hidden;
      if (isHidden) return;

      activateViolationState();
      const lockMsg =
        "You attempted to open another application or window, or exit full screen mode.";
      reportInfraction("FOCUS_LOST", lockMsg);
      enterLockedState(lockMsg);
      showWarningToast(
        "Window Focus Lost",
        "Switching windows or applications is prohibited. Your exam session has been locked.",
      );
    }, 600);
  });

  window.addEventListener("focus", () => {
    if (blurTimeout) {
      clearTimeout(blurTimeout);
      blurTimeout = null;
    }
  });

  window.addEventListener(
    "keydown",
    (e) => {
      const keyCode = e.keyCode || e.which || 0;
      const key = (e.key || "").toLowerCase();
      const code = (e.code || "").toLowerCase();

      const isEscape = key === "escape" || keyCode === 27;
      const isF11 = key === "f11" || keyCode === 122;
      if (isEscape || isF11) {
        e.preventDefault();
        e.stopPropagation();
      }

      const isF12 = key === "f12" || keyCode === 123;
      const isCmdOrCtrl = e.ctrlKey || e.metaKey;
      const isAltOrShift = e.shiftKey || e.altKey;
      const isDevKey =
        key === "i" ||
        key === "j" ||
        key === "c" ||
        key === "k" ||
        key === "e" ||
        key === "s" ||
        code === "keyi" ||
        code === "keyj" ||
        code === "keyc" ||
        code === "keyk" ||
        code === "keye" ||
        code === "keys" ||
        keyCode === 73 ||
        keyCode === 74 ||
        keyCode === 67 ||
        keyCode === 75 ||
        keyCode === 69 ||
        keyCode === 83;
      const isDevShortcut = isCmdOrCtrl && isAltOrShift && isDevKey;
      const isViewSource =
        isCmdOrCtrl && (key === "u" || code === "keyu" || keyCode === 85);

      if (isF12 || isDevShortcut || isViewSource) {
        e.preventDefault();
        e.stopPropagation();
        activateViolationState();
        suppressBlur(2000);

        let shortcutName = "F12";
        if (isDevShortcut) {
          const modName = e.metaKey ? "Cmd+" : "Ctrl+";
          const subMod = e.shiftKey ? "Shift+" : "Option+";
          shortcutName = modName + subMod + (e.key || "I").toUpperCase();
        } else if (isViewSource) {
          shortcutName = (e.ctrlKey ? "Ctrl+" : "Cmd+") + "U";
        }

        reportInfraction(
          "DEVTOOLS_ATTEMPT",
          "Attempted shortcut: " + shortcutName,
        );
        showWarningToast(
          "Prohibited Shortcut",
          "Developer tools and inspection shortcuts are disabled. Violation logged.",
        );
      }
    },
    true,
  );

  function handleContextMenu(e) {
    e.preventDefault();
    e.stopPropagation();
    if (!examSessionStarted) return;
    activateViolationState();
    suppressBlur(1500);
    reportInfraction(
      "RIGHT_CLICK_ATTEMPT",
      "Attempted right-click context menu",
    );
    showWarningToast(
      "Action Blocked",
      "Right-click context menu is disabled during the exam.",
    );
  }

  window.addEventListener("contextmenu", handleContextMenu, true);
  document.addEventListener("contextmenu", handleContextMenu, true);

  window.addEventListener("beforeunload", (e) => {
    if (examSessionStarted) {
      e.preventDefault();
      e.returnValue = "";
    }
  });

  function setupIntegrityMode() {
    if (data.hasInfractions) {
      activateViolationState();
    }
    if (data.isLocked) {
      enterLockedState(data.lockReason);
      return;
    }
    if (!isFullscreen()) {
      showFullscreenBarrier(false);
    } else {
      examSessionStarted = true;
      if (navigator.keyboard && typeof navigator.keyboard.lock === "function") {
        navigator.keyboard.lock(["Escape"]).catch(() => {});
      }
    }
  }

  // Initial startup
  renderNavigationPills();
  loadActiveQuestionDetails();
  renderTestcaseDrawer();
  setupMonaco();
  setupIntegrityMode();
})();
