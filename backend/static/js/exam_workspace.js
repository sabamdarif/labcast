// SPDX-License-Identifier: MIT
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

  window.switchDrawerTab = (tab) => {
    const results = tab === "results";
    drawerTestcase.style.display = results ? "none" : "block";
    drawerResults.style.display = results ? "block" : "none";
    tabTestcaseBtn.classList.toggle("active", !results);
    tabResultsBtn.classList.toggle("active", results);
  };

  let monacoInstance = null;
  let loadingQuestion = false;
  let codeWorker = null;
  let activeExecutionId = 0;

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
    if (q.starter_code && q.starter_code[lang]) {
      return q.starter_code[lang];
    }
    return getGeneratedBoilerplate(q, lang);
  }

  const draftTimers = new Map();
  const dirty = new Map();
  let writes = Promise.resolve();
  let pendingAttempt = null;

  function getSavedCode(q, lang) {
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
        await sendSource({ ...draft, action: "draft" });
        const question = questions.find((q) => q.id === id);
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
        if (loadingQuestion || !monacoInstance || !questions[activeQIndex]) return;
        const currentLang = langSelect.value;
        const currentCode = monacoInstance.getValue();
        saveCode(questions[activeQIndex].id, currentLang, currentCode);
      });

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
      loadingQuestion = true;
      monacoInstance.setValue(code);
      loadingQuestion = false;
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

  function renderMarkdown(rawText) {
    return window.labcastMarkdown(rawText || "");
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

    const rawMarkdown = q.description_markdown || "";
    markdownViewEl.innerHTML = renderMarkdown(rawMarkdown);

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

  const submitBtn = document.getElementById("btn-submit-code");

  async function run(action) {
    if (!monacoInstance || !questions[activeQIndex] || isSessionLocked) return;
    const q = questions[activeQIndex];
    const source = {
      action,
      question_id: q.id,
      language: langSelect.value,
      code: monacoInstance.getValue(),
    };
    runBtn.disabled = submitBtn.disabled = true;
    runStatus.textContent = "Sending…";
    try {
      await flushDrafts();
      const fingerprint = JSON.stringify(source);
      if (lastRequest?.fingerprint !== fingerprint) {
        lastRequest = { fingerprint, request_id: crypto.randomUUID() };
      }
      const result = await sendSource({ ...source, request_id: lastRequest.request_id });
      lastRequest = null;
      pendingAttempt = { id: result.id, question: q, action };
      runStatus.textContent = "Queued";
    } catch (error) {
      runStatus.textContent = error.message;
      runBtn.disabled = submitBtn.disabled = false;
    }
  }

  let lastRequest = null;
  runBtn.addEventListener("click", () => run("samples"));
  submitBtn.addEventListener("click", () => run("submit"));

  function renderGrade(attempt, pending) {
    const graded = attempt.status === "graded";
    runStatus.textContent = graded
      ? (attempt.passed ? "Passed" : "Some tests failed")
      : "Grader unavailable. You can retry.";
    if (pending.action === "submit" && graded) {
      pending.question.passed = attempt.passed;
      renderNavigationPills();
    }
    if (questions[activeQIndex] === pending.question) {
      tabResultsBtn.click();
      resultStatusBanner.textContent = runStatus.textContent;
      lastTestResults = (attempt.results || []).filter((test) => !test.is_hidden);
      activeResultCaseIndex = 0;
      resultCaseTabsContainer.replaceChildren();
      resultCaseTabsContainer.style.display = lastTestResults.length ? "flex" : "none";
      resultCaseDetail.textContent = "";
      lastTestResults.forEach((test, index) => {
        const button = document.createElement("button");
        button.type = "button";
        button.className = "leetcode-case-btn";
        button.textContent = `Sample ${index + 1} ${test.passed ? "passed" : "failed"}`;
        button.addEventListener("click", () => {
          activeResultCaseIndex = index;
          renderResultTabsSelection();
          renderActiveResultCaseDetail(pending.question);
        });
        resultCaseTabsContainer.append(button);
      });
      renderActiveResultCaseDetail(pending.question);
    }
    runBtn.disabled = submitBtn.disabled = false;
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

  window.openFinishExamModal = function () {
    const modal = document.getElementById("finish-exam-modal");
    const msgEl = document.getElementById("finish-exam-modal-msg");
    const confirmBtn = document.getElementById("btn-confirm-finish");

    const solvedCount = questions.filter((q) => q.passed).length;
    const totalCount = questions.length;

    msgEl.textContent = `${solvedCount} of ${totalCount} questions have passed grading. Turn in the current answers, including partial work?`;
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

  window.addEventListener("keydown", () => {
    if (!isFullscreen() && !isSessionLocked) {
      ensureFullscreen();
    }
  });

  function reportEvent(event_type, detail) {
    const now = Date.now();
    if (now - (integrityEvents.get(event_type) || 0) < 5000) return;
    integrityEvents.set(event_type, now);
    fetch(data.infractionApiUrl, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRFToken": data.csrfToken },
      body: JSON.stringify({ event_type, detail }),
    }).catch(() => {});
  }

  function showLock(locked, reason) {
    isSessionLocked = locked;
    const modal = document.getElementById("exam-locked-modal");
    document.getElementById("locked-modal-reason").textContent = reason || "";
    modal.style.display = locked ? "flex" : "none";
    if (locked && fsModal) fsModal.style.display = "none";
    if (!locked && !isFullscreen() && fsModal) fsModal.style.display = "flex";
    monacoInstance?.updateOptions({ readOnly: locked });
  }

  async function poll() {
    try {
      const url = new URL(data.sessionStatusUrl, location.href);
      if (pendingAttempt) url.searchParams.set("attempt", pendingAttempt.id);
      const response = await fetch(url, { cache: "no-store" });
      if (response.status === 401 || response.status === 403) {
        location.reload();
        return;
      }
      const result = await response.json();
      if (result.status === "SUBMITTED" || result.exam_status === "ENDED") {
        location.reload();
        return;
      }
      showLock(result.is_locked, result.lock_reason);
      const attempt = result.attempts?.[0];
      if (attempt && pendingAttempt?.id === attempt.id) {
        if (attempt.status === "graded" || attempt.status === "error") {
          renderGrade(attempt, pendingAttempt);
          pendingAttempt = null;
        } else {
          runStatus.textContent = attempt.status === "running" ? "Running tests…" : "Queued";
        }
      }
    } catch (_) {
      if (pendingAttempt) runStatus.textContent = "Waiting for connection…";
    }
    setTimeout(poll, (document.hidden ? 10000 : 3000) + Math.random() * 1200);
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
    const button = document.getElementById("btn-confirm-finish");
    button.disabled = true;
    try {
      await flushDrafts();
      HTMLFormElement.prototype.submit.call(finishForm);
    } catch (error) {
      document.getElementById("finish-exam-modal-msg").textContent = error.message;
      button.disabled = false;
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
  showLock(Boolean(data.isLocked), data.lockReason);
  ensureFullscreen();
  document.getElementById("open-exam-editor").addEventListener("click", (event) => {
    ensureFullscreen();
    const button = event.currentTarget;
    button.disabled = true;
    const loader = document.createElement("script");
    loader.src = data.monacoLoader;
    loader.onload = () => {
      button.remove();
      setupMonaco();
    };
    loader.onerror = () => {
      button.disabled = false;
      runStatus.textContent = "Editor failed to load. Try again.";
    };
    document.head.append(loader);
  });
  setTimeout(poll, 1000 + Math.random() * 1500);
})();
