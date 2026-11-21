// SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
// In-class live question authoring, LiveKit DataChannel broadcasting, and live submission monitoring.
// Initialized on teacher class detail page when class is ACTIVE.

/* global marked, LabCastTypes, CODE, ROOM_ID, CSRF */

(function initTeacherQuestions() {
  let classCode =
    typeof CODE !== "undefined" && CODE
      ? CODE
      : typeof ROOM_ID !== "undefined" && ROOM_ID
        ? ROOM_ID
        : window.CODE || window.ROOM_ID || "";
  if (!classCode) {
    const match = window.location.pathname.match(/\/classes\/(\d+)/);
    if (match) classCode = match[1];
  }
  if (!classCode || !document.getElementById("live-question-section")) return;

  function getCsrfToken() {
    if (typeof CSRF !== "undefined" && CSRF) return CSRF;
    const match = document.cookie.match(/(^|;)\s*csrftoken\s*=\s*([^;]+)/);
    return match ? decodeURIComponent(match[2]) : "";
  }

  const initialQuestions = window.CLASS_QUESTIONS || [];
  let questions = Array.isArray(initialQuestions) ? [...initialQuestions] : [];
  let activeIndex = questions.length > 0 ? 0 : -1;
  const allowedLanguages = ["python", "c", "cpp", "java"];
  let activeStarterLang = "python";
  let autoSaveTimer = null;
  let resultsPollTimer = null;
  const latestSubmissionsMap = new Map();
  let resultsQuestionId = null;

  const T = window.LabCastTypes || {};

  const sectionEl = document.getElementById("live-question-section");
  const toggleBtn = document.getElementById("btn-toggle-challenge-workbench");
  const workbenchCard = document.getElementById("question-workbench-card");
  const qPillsContainer = document.getElementById("challenge-pills-row");
  const addQPillBtn = document.getElementById("btn-add-challenge-q");
  const activeBanner = document.getElementById("active-challenge-banner");
  const activeTitleEl = document.getElementById("active-challenge-title");
  const activeStatsEl = document.getElementById("active-challenge-stats");
  const withdrawActiveBtn = document.getElementById("btn-withdraw-active");
  const publishActiveBtn = document.getElementById("btn-publish-active");
  const withdrawToolbarBtn = document.getElementById("btn-withdraw-toolbar");

  const editorHeadingEl = document.getElementById("editor-heading");
  const titleInput = document.getElementById("question-title-input");
  const modeRadioConsole = document.getElementById("mode-radio-console");
  const modeRadioFunction = document.getElementById("mode-radio-function");
  const modeOptConsole = document.getElementById("mode-opt-console");
  const modeOptFunction = document.getElementById("mode-opt-function");
  const consoleModeNotice = document.getElementById("console-mode-notice");
  const functionSignatureSection = document.getElementById(
    "function-signature-section",
  );
  const fnNameInput = document.getElementById("fn-name-input");
  const fnRetTypeSelect = document.getElementById("fn-ret-type-select");
  const paramsContainer = document.getElementById("parameters-container");
  const addParamBtn = document.getElementById("btn-add-param");
  const signaturePreviewBox = document.getElementById("signature-preview-box");
  const starterLangTabs = document.getElementById("starter-lang-tabs");
  const starterCodeInput = document.getElementById("starter-code-input");
  const markdownContainer = document.getElementById("markdown-container");
  const markdownInput = document.getElementById("question-markdown-input");
  const previewPane = document.getElementById("markdown-preview-pane");
  const tabBtnWrite = document.getElementById("tab-btn-write");
  const tabBtnPreview = document.getElementById("tab-btn-preview");
  const testcasesContainer = document.getElementById("testcases-container");
  const addTestcaseBtn = document.getElementById("btn-add-testcase");
  const deleteQuestionBtn = document.getElementById("btn-delete-question");
  const saveStatusEl = document.getElementById("save-status");
  const presetChips = document.querySelectorAll(".preset-chip");

  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#039;");
  }

  function getActiveQuestion() {
    return questions.find((q) => q.is_published) || null;
  }

  function openWorkbench() {
    if (!workbenchCard) return;
    workbenchCard.style.display = "block";
    updateToolbarButtons();
  }

  function closeWorkbench() {
    if (!workbenchCard) return;
    workbenchCard.style.display = "none";
    updateToolbarButtons();
  }

  function toggleWorkbench() {
    if (!workbenchCard || questions.length === 0) return;
    if (workbenchCard.style.display === "none") {
      openWorkbench();
    } else {
      closeWorkbench();
    }
  }

  function clearEditorForm() {
    if (editorHeadingEl) editorHeadingEl.textContent = "Question Editor";
    if (titleInput) titleInput.value = "";
    if (markdownInput) markdownInput.value = "";
    if (previewPane)
      previewPane.innerHTML =
        "<p class='text-muted'>Live Markdown preview will appear here.</p>";
    if (fnNameInput) fnNameInput.value = "solve";
    if (fnRetTypeSelect) fnRetTypeSelect.value = "int";
    if (paramsContainer) paramsContainer.innerHTML = "";
    if (signaturePreviewBox) signaturePreviewBox.textContent = "";
    if (starterCodeInput) starterCodeInput.value = "";
    if (testcasesContainer) testcasesContainer.innerHTML = "";
    if (saveStatusEl) saveStatusEl.textContent = "";
  }

  if (toggleBtn) {
    toggleBtn.addEventListener("click", toggleWorkbench);
  }

  if (presetChips) {
    presetChips.forEach((chip) => {
      chip.addEventListener("click", () => {
        const key = chip.dataset.preset;
        const preset = T.STARTER_PRESETS && T.STARTER_PRESETS[key];
        if (!preset || activeIndex < 0) return;

        const q = questions[activeIndex];
        q.title = preset.title;
        q.function_name = preset.fnName;
        q.return_type = preset.retType;
        q.parameters = JSON.parse(JSON.stringify(preset.params));
        q.description_markdown = preset.description;
        q.test_cases = JSON.parse(JSON.stringify(preset.testCases));
        q.question_mode = "function";

        loadQuestionIntoEditor(q);
        renderQuestionPills();
        scheduleAutoSave();
      });
    });
  }

  function switchMode(mode) {
    if (activeIndex < 0 || !questions[activeIndex]) return;
    const q = questions[activeIndex];
    q.question_mode = mode;

    if (mode === "console") {
      q.function_name = "main";
      q.return_type = "void";
      q.takes_input = true;
      q.parameters = [];
      if (modeRadioConsole) modeRadioConsole.checked = true;
      if (modeOptConsole) modeOptConsole.classList.add("active");
      if (modeOptFunction) modeOptFunction.classList.remove("active");
      if (consoleModeNotice) consoleModeNotice.style.display = "flex";
      if (functionSignatureSection)
        functionSignatureSection.style.display = "none";
    } else {
      q.function_name = "solve";
      q.return_type = "int";
      q.takes_input = true;
      if (!Array.isArray(q.parameters) || q.parameters.length === 0) {
        q.parameters = [{ name: "nums", type: "list[int]" }];
      }
      if (modeRadioFunction) modeRadioFunction.checked = true;
      if (modeOptFunction) modeOptFunction.classList.add("active");
      if (modeOptConsole) modeOptConsole.classList.remove("active");
      if (consoleModeNotice) consoleModeNotice.style.display = "none";
      if (functionSignatureSection)
        functionSignatureSection.style.display = "block";
    }

    fnNameInput.value = q.function_name;
    if (fnRetTypeSelect) fnRetTypeSelect.value = q.return_type;
    renderParameters(q.parameters);
    updateSignaturePreview();
    loadStarterCodeForLang(activeStarterLang, true);
    renderTestCases(q.test_cases || []);
    scheduleAutoSave();
  }

  if (modeRadioConsole) {
    modeRadioConsole.addEventListener("change", () => switchMode("console"));
  }
  if (modeRadioFunction) {
    modeRadioFunction.addEventListener("change", () => switchMode("function"));
  }

  function renderParameters(params) {
    if (!paramsContainer) return;
    paramsContainer.innerHTML = "";
    if (!Array.isArray(params) || params.length === 0) {
      paramsContainer.innerHTML =
        '<p class="text-xs text-muted mb-1">No parameters (function takes no arguments).</p>';
      return;
    }

    params.forEach((p, idx) => {
      const row = document.createElement("div");
      row.className = "param-table-row";
      row.innerHTML = `
        <div>
          <input type="text" class="form-input font-mono text-sm param-name-input" data-index="${idx}" placeholder="e.g. nums" value="${escapeHtml(p.name || "")}">
        </div>
        <div>
          <select class="form-select font-mono text-sm param-type-select" data-index="${idx}">
            ${(T.FRIENDLY_TYPES || [])
              .map(
                (ft) => `
              <option value="${ft.value}" ${T.toCanonicalType(p.type) === ft.value ? "selected" : ""}>${ft.label}</option>
            `,
              )
              .join("")}
          </select>
        </div>
        <div>
          <button type="button" class="btn btn-xs btn-outline btn-outline-danger btn-del-param" data-index="${idx}" title="Remove parameter">
            <i class="fa-solid fa-trash"></i>
          </button>
        </div>
      `;
      paramsContainer.appendChild(row);
    });

    paramsContainer.querySelectorAll(".param-name-input").forEach((input) => {
      input.addEventListener("input", (e) => {
        const i = parseInt(e.target.dataset.index, 10);
        if (questions[activeIndex] && questions[activeIndex].parameters[i]) {
          questions[activeIndex].parameters[i].name = e.target.value.trim();
          updateSignaturePreview();
          scheduleAutoSave();
        }
      });
    });

    paramsContainer.querySelectorAll(".param-type-select").forEach((select) => {
      select.addEventListener("change", (e) => {
        const i = parseInt(e.target.dataset.index, 10);
        if (questions[activeIndex] && questions[activeIndex].parameters[i]) {
          questions[activeIndex].parameters[i].type = e.target.value;
          updateSignaturePreview();
          scheduleAutoSave();
        }
      });
    });

    paramsContainer.querySelectorAll(".btn-del-param").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        const i = parseInt(e.currentTarget.dataset.index, 10);
        if (questions[activeIndex] && questions[activeIndex].parameters) {
          questions[activeIndex].parameters.splice(i, 1);
          renderParameters(questions[activeIndex].parameters);
          updateSignaturePreview();
          scheduleAutoSave();
        }
      });
    });
  }

  if (addParamBtn) {
    addParamBtn.addEventListener("click", () => {
      if (activeIndex < 0) return;
      const q = questions[activeIndex];
      if (!Array.isArray(q.parameters)) q.parameters = [];
      const newIdx = q.parameters.length + 1;
      q.parameters.push({ name: `arg${newIdx}`, type: "int" });
      renderParameters(q.parameters);
      updateSignaturePreview();
      scheduleAutoSave();
    });
  }

  if (fnNameInput) {
    fnNameInput.addEventListener("input", () => {
      if (activeIndex < 0) return;
      questions[activeIndex].function_name =
        fnNameInput.value.trim() || "solve";
      updateSignaturePreview();
      scheduleAutoSave();
    });
  }

  if (fnRetTypeSelect) {
    fnRetTypeSelect.addEventListener("change", () => {
      if (activeIndex < 0) return;
      questions[activeIndex].return_type = fnRetTypeSelect.value;
      updateSignaturePreview();
      scheduleAutoSave();
    });
  }

  function updateSignaturePreview() {
    if (!signaturePreviewBox || activeIndex < 0 || !questions[activeIndex])
      return;
    const q = questions[activeIndex];
    const isConsole = T.isQuestionInConsoleMode
      ? T.isQuestionInConsoleMode(q)
      : false;
    if (isConsole) {
      signaturePreviewBox.textContent =
        "// Standard Console Program (stdin -> stdout)";
      return;
    }

    const fn = (fnNameInput.value || "").trim() || "solve";
    const canonRet = T.toCanonicalType
      ? T.toCanonicalType(q.return_type)
      : q.return_type;
    const lang = activeStarterLang || "python";
    const params = Array.isArray(q.parameters) ? q.parameters : [];

    let sigText = "";
    if (lang === "c") {
      const ret = T.fromCanonicalType
        ? T.fromCanonicalType(canonRet, "c")
        : canonRet;
      const paramParts = [];
      params.forEach((p, i) => {
        const pName = (p.name || "").trim() || `arg${i + 1}`;
        const cType = T.fromCanonicalType
          ? T.fromCanonicalType(p.type, "c")
          : p.type;
        const isArr =
          (p.type || "").includes("list") ||
          (p.type || "").includes("*") ||
          (p.type || "").includes("[]");
        if (isArr) {
          paramParts.push(`const ${cType} ${pName}`);
          paramParts.push(`int ${pName}_len`);
        } else {
          paramParts.push(`${cType} ${pName}`);
        }
      });
      sigText = `${ret} ${fn}(${paramParts.length > 0 ? paramParts.join(", ") : "void"})`;
    } else if (lang === "cpp") {
      const ret = T.fromCanonicalType
        ? T.fromCanonicalType(canonRet, "cpp")
        : canonRet;
      const paramParts = params.map((p, i) => {
        const cppT = T.fromCanonicalType
          ? T.fromCanonicalType(p.type, "cpp")
          : p.type;
        const isComplex = cppT.includes("vector") || cppT === "string";
        const pName = (p.name || "").trim() || `arg${i + 1}`;
        return isComplex ? `const ${cppT}& ${pName}` : `${cppT} ${pName}`;
      });
      sigText = `${ret} ${fn}(${paramParts.join(", ")})`;
    } else if (lang === "java") {
      const ret = T.fromCanonicalType
        ? T.fromCanonicalType(canonRet, "java")
        : canonRet;
      const paramParts = params.map((p, i) => {
        const javaT = T.fromCanonicalType
          ? T.fromCanonicalType(p.type, "java")
          : p.type;
        const pName = (p.name || "").trim() || `arg${i + 1}`;
        return `${javaT} ${pName}`;
      });
      sigText = `public ${ret} ${fn}(${paramParts.join(", ")})`;
    } else {
      const ret =
        canonRet === "void"
          ? "None"
          : T.fromCanonicalType
            ? T.fromCanonicalType(canonRet, "python")
            : canonRet;
      const paramParts = params.map((p, i) => {
        const pyT = T.fromCanonicalType
          ? T.fromCanonicalType(p.type, "python")
          : p.type;
        const pName = (p.name || "").trim() || `arg${i + 1}`;
        return `${pName}: ${pyT}`;
      });
      sigText = `def ${fn}(self${paramParts.length > 0 ? ", " + paramParts.join(", ") : ""}) -> ${ret}`;
    }

    signaturePreviewBox.textContent = sigText;
  }

  function renderStarterLangTabs() {
    if (!starterLangTabs) return;
    starterLangTabs.innerHTML = "";
    allowedLanguages.forEach((lang) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className =
        "lang-tab" + (lang === activeStarterLang ? " active" : "");
      btn.textContent = lang.toUpperCase();
      btn.addEventListener("click", () => {
        activeStarterLang = lang;
        renderStarterLangTabs();
        loadStarterCodeForLang(lang);
      });
      starterLangTabs.appendChild(btn);
    });
  }

  function loadStarterCodeForLang(lang, forceRegenerate) {
    if (activeIndex < 0 || !questions[activeIndex] || !starterCodeInput) return;
    const q = questions[activeIndex];
    if (!q.starter_code) q.starter_code = {};

    if (!forceRegenerate && q.starter_code[lang]) {
      starterCodeInput.value = q.starter_code[lang];
      return;
    }

    const isConsole = T.isQuestionInConsoleMode
      ? T.isQuestionInConsoleMode(q)
      : false;
    const generated = T.generateBoilerplate
      ? T.generateBoilerplate(
          lang,
          q.function_name,
          q.return_type,
          q.parameters,
          isConsole,
        )
      : "";
    starterCodeInput.value = generated;
    q.starter_code[lang] = generated;
  }

  if (starterCodeInput) {
    starterCodeInput.addEventListener("input", () => {
      if (activeIndex < 0 || !questions[activeIndex]) return;
      if (!questions[activeIndex].starter_code)
        questions[activeIndex].starter_code = {};
      questions[activeIndex].starter_code[activeStarterLang] =
        starterCodeInput.value;
      scheduleAutoSave();
    });
  }

  function updateMarkdownPreview() {
    if (!markdownInput || !previewPane) return;
    const raw = (markdownInput.value || "").trim();
    if (!raw) {
      previewPane.innerHTML =
        "<p class='text-muted'>Live Markdown preview will appear here.</p>";
      return;
    }
    previewPane.innerHTML = window.labcastMarkdown(raw);
  }

  if (tabBtnWrite && tabBtnPreview && markdownContainer) {
    tabBtnWrite.addEventListener("click", () => {
      tabBtnWrite.classList.add("active");
      tabBtnPreview.classList.remove("active");
      markdownContainer.classList.remove("mode-preview");
      markdownContainer.classList.add("mode-write");
    });
    tabBtnPreview.addEventListener("click", () => {
      tabBtnPreview.classList.add("active");
      tabBtnWrite.classList.remove("active");
      markdownContainer.classList.remove("mode-write");
      markdownContainer.classList.add("mode-preview");
      updateMarkdownPreview();
    });
  }

  if (markdownInput) {
    markdownInput.addEventListener("input", () => {
      updateMarkdownPreview();
      scheduleAutoSave();
    });
  }

  function renderTestCases(testCases) {
    if (!testcasesContainer) return;
    testcasesContainer.innerHTML = "";
    const currentQ = activeIndex >= 0 ? questions[activeIndex] : null;
    const isConsole = T.isQuestionInConsoleMode
      ? T.isQuestionInConsoleMode(currentQ)
      : false;
    const params =
      currentQ && Array.isArray(currentQ.parameters) ? currentQ.parameters : [];

    if (!testCases || testCases.length === 0) {
      testcasesContainer.innerHTML = `
        <div class="testcase-card empty-state" style="padding: 1.5rem; text-align: center;">
          <p class="text-sm text-muted mb-1">No test cases configured yet.</p>
          <button type="button" class="btn btn-xs btn-outline" id="btn-add-first-tc">
            <i class="fa-solid fa-plus"></i> Add test case
          </button>
        </div>
      `;
      const firstBtn = document.getElementById("btn-add-first-tc");
      if (firstBtn) firstBtn.addEventListener("click", addTestCase);
      return;
    }

    testCases.forEach((tc, idx) => {
      const card = document.createElement("div");
      card.className = "testcase-card";
      card.dataset.index = idx;

      let inputFieldsHtml = "";
      if (isConsole || params.length === 0) {
        inputFieldsHtml = `
          <div class="form-group mb-2">
            <label class="form-label text-xs font-mono font-semibold">Standard Input (stdin)</label>
            <textarea class="form-textarea font-mono tc-input" rows="2" placeholder="Input passed to stdin...">${escapeHtml(tc.input_data || "")}</textarea>
          </div>
        `;
      } else {
        inputFieldsHtml = `<div class="mb-2"><label class="form-label text-xs font-semibold mb-1">Function Arguments:</label>`;
        params.forEach((p) => {
          const pName = (p.name || "").trim();
          const val =
            tc.input_params && tc.input_params[pName] !== undefined
              ? tc.input_params[pName]
              : "";
          inputFieldsHtml += `
            <div class="tc-param-grid mb-1">
              <span class="badge font-mono text-xs">${escapeHtml(pName)} =</span>
              <input type="text" class="form-input font-mono text-sm tc-param-val" data-param="${escapeHtml(pName)}" value="${escapeHtml(val)}">
            </div>
          `;
        });
        inputFieldsHtml += `</div>`;
      }

      card.innerHTML = `
        <div class="flex items-center justify-between mb-2">
          <strong>Case #${idx + 1}</strong>
          <button type="button" class="btn btn-xs btn-outline btn-outline-danger btn-del-case" data-index="${idx}" title="Remove test case">
            <i class="fa-solid fa-trash"></i>
          </button>
        </div>
        ${inputFieldsHtml}
        <div class="form-group mb-2">
          <label class="form-label text-xs font-mono font-semibold">Expected Output / Return Value <span class="text-danger">*</span></label>
          <textarea class="form-textarea font-mono tc-output" rows="2" placeholder="e.g. [0, 1] or 15 or true">${escapeHtml(tc.expected_output || "")}</textarea>
        </div>
        <label class="checkbox-label text-xs">
          <input type="checkbox" class="tc-hidden form-checkbox" ${tc.is_hidden ? "checked" : ""}>
          <span>Hidden test case (evaluate only on final submission)</span>
        </label>
      `;
      testcasesContainer.appendChild(card);
    });

    testcasesContainer.querySelectorAll(".btn-del-case").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        const caseIdx = parseInt(e.currentTarget.dataset.index, 10);
        removeTestCase(caseIdx);
      });
    });

    testcasesContainer.querySelectorAll(".tc-param-val").forEach((el) => {
      el.addEventListener("input", scheduleAutoSave);
    });
    testcasesContainer.querySelectorAll(".tc-output").forEach((el) => {
      el.addEventListener("input", scheduleAutoSave);
    });
    testcasesContainer.querySelectorAll(".tc-input").forEach((el) => {
      el.addEventListener("input", scheduleAutoSave);
    });
    testcasesContainer.querySelectorAll(".tc-hidden").forEach((el) => {
      el.addEventListener("change", scheduleAutoSave);
    });
  }

  function addTestCase() {
    if (activeIndex < 0) return;
    if (!questions[activeIndex].test_cases)
      questions[activeIndex].test_cases = [];
    syncTestCasesFromDOM();
    questions[activeIndex].test_cases.push({
      input_params: {},
      input_data: "",
      expected_output: "",
      is_hidden: false,
    });
    renderTestCases(questions[activeIndex].test_cases);
    scheduleAutoSave();
  }

  function removeTestCase(idx) {
    if (activeIndex < 0) return;
    syncTestCasesFromDOM();
    questions[activeIndex].test_cases.splice(idx, 1);
    renderTestCases(questions[activeIndex].test_cases);
    scheduleAutoSave();
  }

  function syncTestCasesFromDOM() {
    if (activeIndex < 0 || !questions[activeIndex] || !testcasesContainer)
      return;
    const cards = testcasesContainer.querySelectorAll(".testcase-card");
    const updated = [];
    cards.forEach((card) => {
      const inputEl = card.querySelector(".tc-input");
      const outputEl = card.querySelector(".tc-output");
      const hiddenEl = card.querySelector(".tc-hidden");
      const paramEls = card.querySelectorAll(".tc-param-val");

      const inputParams = {};
      paramEls.forEach((pEl) => {
        const paramName = pEl.dataset.param;
        if (paramName) inputParams[paramName] = pEl.value;
      });

      if (outputEl) {
        updated.push({
          input_params: inputParams,
          input_data: inputEl ? inputEl.value : "",
          expected_output: outputEl.value,
          is_hidden: hiddenEl ? hiddenEl.checked : false,
        });
      }
    });
    questions[activeIndex].test_cases = updated;
  }

  if (addTestcaseBtn) addTestcaseBtn.addEventListener("click", addTestCase);

  function loadQuestionIntoEditor(q) {
    if (!q) return;
    editorHeadingEl.textContent = `Question ${activeIndex + 1}`;
    titleInput.value = q.title || "";
    markdownInput.value = q.description_markdown || "";
    updateMarkdownPreview();

    const isConsole = T.isQuestionInConsoleMode
      ? T.isQuestionInConsoleMode(q)
      : false;
    q.question_mode = isConsole ? "console" : "function";

    if (modeRadioConsole) modeRadioConsole.checked = isConsole;
    if (modeRadioFunction) modeRadioFunction.checked = !isConsole;
    if (modeOptConsole) modeOptConsole.classList.toggle("active", isConsole);
    if (modeOptFunction) modeOptFunction.classList.toggle("active", !isConsole);
    if (consoleModeNotice)
      consoleModeNotice.style.display = isConsole ? "flex" : "none";
    if (functionSignatureSection)
      functionSignatureSection.style.display = isConsole ? "none" : "block";

    fnNameInput.value = q.function_name || (isConsole ? "main" : "solve");
    if (fnRetTypeSelect) {
      fnRetTypeSelect.value = T.toCanonicalType
        ? T.toCanonicalType(q.return_type || "int")
        : q.return_type;
    }

    renderParameters(q.parameters || []);
    updateSignaturePreview();
    renderStarterLangTabs();
    loadStarterCodeForLang(activeStarterLang);
    renderTestCases(q.test_cases || []);
    if (workbenchCard) {
      for (const input of workbenchCard.querySelectorAll("input, select, textarea, button")) {
        if (input.id === "tab-btn-preview" || input.id === "tab-btn-write") continue;
        input.disabled = Boolean(q.published_at);
      }
    }
    if (saveStatusEl) saveStatusEl.textContent = q.published_at ? "Published · Read only" : "";

    updateToolbarButtons();
  }

  function updateToolbarButtons() {
    if (questions.length === 0 || activeIndex < 0 || !questions[activeIndex]) {
      if (toggleBtn) toggleBtn.style.display = "none";
      if (publishActiveBtn) publishActiveBtn.style.display = "none";
      if (withdrawToolbarBtn) withdrawToolbarBtn.style.display = "none";
      return;
    }

    if (toggleBtn) {
      toggleBtn.style.display = "inline-flex";
      const isClosed = !workbenchCard || workbenchCard.style.display === "none";
      toggleBtn.innerHTML = isClosed
        ? '<i class="fa-solid fa-pen-to-square"></i> Open Question Editor'
        : '<i class="fa-solid fa-chevron-up"></i> Hide Question Editor';
    }

    const q = questions[activeIndex];
    if (q.is_published) {
      if (publishActiveBtn) publishActiveBtn.style.display = "none";
      if (withdrawToolbarBtn) withdrawToolbarBtn.style.display = "inline-flex";
    } else {
      if (publishActiveBtn) publishActiveBtn.style.display = "inline-flex";
      if (withdrawToolbarBtn) withdrawToolbarBtn.style.display = "none";
    }
  }

  function renderQuestionPills() {
    if (!qPillsContainer) return;
    qPillsContainer.innerHTML = "";
    questions.forEach((q, idx) => {
      const pill = document.createElement("button");
      pill.type = "button";
      pill.className = "q-pill" + (idx === activeIndex ? " active" : "");
      let icon = "";
      if (q.is_published) {
        icon =
          '<span class="badge badge-success" style="font-size:0.65rem; padding: 0.15rem 0.35rem; margin-left: 0.25rem;">Live</span>';
      }
      pill.innerHTML = `<span>Q${idx + 1}</span> ${icon}`;
      pill.title = q.title || `Question ${idx + 1}`;
      pill.addEventListener("click", () => {
        selectQuestion(idx, true);
      });
      qPillsContainer.appendChild(pill);
    });
  }

  function selectQuestion(idx, shouldOpenWorkbench = false) {
    if (idx < 0 || idx >= questions.length) return;
    if (idx === activeIndex && questions[activeIndex]) {
      if (shouldOpenWorkbench) openWorkbench();
      return;
    }
    if (activeIndex >= 0 && questions[activeIndex]) {
      syncCurrentQuestionFromDOM();
    }
    activeIndex = idx;
    renderQuestionPills();
    loadQuestionIntoEditor(questions[activeIndex]);
    updateToolbarButtons();
    if (shouldOpenWorkbench) openWorkbench();
  }

  function syncCurrentQuestionFromDOM() {
    if (activeIndex < 0 || !questions[activeIndex]) return;
    const q = questions[activeIndex];
    q.title = (titleInput.value || "").trim() || "Untitled Question";
    q.description_markdown = markdownInput.value || "";
    q.function_name = (fnNameInput.value || "").trim() || "solve";
    if (fnRetTypeSelect) q.return_type = fnRetTypeSelect.value;
    syncTestCasesFromDOM();
  }

  if (addQPillBtn) {
    addQPillBtn.addEventListener("click", () => {
      if (activeIndex >= 0 && questions[activeIndex]) {
        syncCurrentQuestionFromDOM();
      }
      const newIdx = questions.length + 1;
      const newQ = {
        id: null,
        title: `Question ${newIdx}`,
        description_markdown: "",
        function_name: "solve",
        return_type: "int",
        takes_input: true,
        parameters: [{ name: "nums", type: "list[int]" }],
        starter_code: {},
        test_cases: [
          {
            input_params: {},
            input_data: "",
            expected_output: "",
            is_hidden: false,
          },
        ],
        is_published: false,
        question_mode: "function",
      };
      questions.push(newQ);
      activeIndex = questions.length - 1;
      renderQuestionPills();
      loadQuestionIntoEditor(questions[activeIndex]);
      openWorkbench();
      updateToolbarButtons();
      if (titleInput) {
        titleInput.focus();
        titleInput.select();
      }
      scheduleAutoSave();
    });
  }

  if (deleteQuestionBtn) {
    deleteQuestionBtn.addEventListener("click", () => {
      if (activeIndex < 0 || !questions[activeIndex]) return;
      const q = questions[activeIndex];
      if (!confirm(`Delete "${q.title || "this question"}"?`)) return;

      function onDeleted() {
        questions.splice(activeIndex, 1);
        if (questions.length === 0) {
          activeIndex = -1;
          closeWorkbench();
          renderQuestionPills();
          updateToolbarButtons();
          checkActiveQuestionBanner();
          clearEditorForm();
          return;
        }
        activeIndex = Math.max(0, Math.min(activeIndex, questions.length - 1));
        renderQuestionPills();
        loadQuestionIntoEditor(questions[activeIndex]);
        updateToolbarButtons();
        checkActiveQuestionBanner();
      }

      if (!q.id) {
        onDeleted();
        return;
      }

      fetch(`/classes/${classCode}/questions/`, {
        method: "DELETE",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": getCsrfToken(),
        },
        body: JSON.stringify({ id: q.id }),
      })
        .then((r) => r.json())
        .then((res) => {
          if (res.status === "ok") {
            onDeleted();
          } else {
            alert(res.error || "Failed to delete question.");
          }
        })
        .catch((err) => alert("Network error: " + err));
    });
  }

  function scheduleAutoSave() {
    if (questions[activeIndex]?.published_at) return;
    if (saveStatusEl) {
      saveStatusEl.innerHTML =
        '<i class="fa-solid fa-pen text-muted"></i> Typing...';
    }
    clearTimeout(autoSaveTimer);
    autoSaveTimer = setTimeout(saveActiveQuestion, 1500);
  }

  async function saveActiveQuestion() {
    if (activeIndex < 0 || !questions[activeIndex]) return false;
    const q = questions[activeIndex];
    if (q.published_at) return true;
    syncCurrentQuestionFromDOM();

    if (saveStatusEl) {
      saveStatusEl.innerHTML =
        '<i class="fa-solid fa-spinner fa-spin"></i> Saving...';
    }

    try {
      const resp = await fetch(`/classes/${classCode}/questions/`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": getCsrfToken(),
        },
        body: JSON.stringify(q),
      });
      const data = await resp.json();
      if (data.status === "ok" && data.question) {
        q.id = data.question.id;
        q.test_cases = data.question.test_cases;
        if (saveStatusEl) {
          saveStatusEl.innerHTML =
            '<i class="fa-solid fa-circle-check text-success"></i> Saved';
          setTimeout(() => {
            if (saveStatusEl) saveStatusEl.textContent = "";
          }, 3000);
        }
        renderQuestionPills();
        return true;
      }
      throw new Error(data.error || "Save failed");
    } catch (error) {
      if (saveStatusEl) {
        saveStatusEl.textContent = error.message;
      }
      return false;
    }
  }

  if (titleInput) {
    titleInput.addEventListener("input", scheduleAutoSave);
  }

  if (publishActiveBtn) {
    publishActiveBtn.addEventListener("click", async () => {
      if (activeIndex < 0 || !questions[activeIndex]) return;
      const q = questions[activeIndex];

      if (!q.test_cases || q.test_cases.length === 0) {
        openWorkbench();
        alert("Please add at least one test case before publishing.");
        return;
      }
      const hasEmptyOutput = q.test_cases.some(
        (tc) => !(tc.expected_output || "").trim(),
      );
      if (hasEmptyOutput) {
        openWorkbench();
        alert("Please fill expected outputs for all test cases.");
        return;
      }

      if (!await saveActiveQuestion() || !q.id) {
        alert("Failed to save question before publishing. Try again.");
        return;
      }

      const confirmed = confirm(
        `Publish "${q.title}" to all students now? It will appear immediately on their screens.`,
      );
      if (!confirmed) return;

      try {
        const resp = await fetch(
          `/classes/${classCode}/questions/${q.id}/publish/`,
          {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              "X-CSRFToken": getCsrfToken(),
            },
          },
        );
        const resData = await resp.json();
        if (resData.status === "ok" && resData.question) {
          questions.forEach((item) => {
            item.is_published = item.id === q.id;
          });
          q.is_published = true;
          q.published_at = resData.question.published_at;
          if (q === questions[activeIndex]) loadQuestionIntoEditor(q);
          renderQuestionPills();
          updateToolbarButtons();
          checkActiveQuestionBanner();

          if (typeof window.broadcastLiveKitData === "function") {
            window.broadcastLiveKitData({
              type: "QUESTION_PUBLISHED",
              question: resData.question,
            });
          }
        } else {
          alert(resData.error || "Could not publish this question.");
        }
      } catch (err) {
        alert("Error publishing question: " + err);
      }
    });
  }

  async function withdrawQuestion(q) {
    if (!q || !q.id || !q.is_published) return;

    const confirmed = confirm(`Withdraw "${q.title}" from student screens?`);
    if (!confirmed) return;

    try {
      const resp = await fetch(
        `/classes/${classCode}/questions/${q.id}/withdraw/`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": getCsrfToken(),
          },
        },
      );
      const resData = await resp.json();
      if (resData.status === "ok") {
        q.is_published = false;
        renderQuestionPills();
        updateToolbarButtons();
        checkActiveQuestionBanner();

        if (typeof window.broadcastLiveKitData === "function") {
          window.broadcastLiveKitData({
            type: "QUESTION_WITHDRAWN",
            question_id: q.id,
          });
        }
      }
    } catch (err) {
      alert("Error withdrawing question: " + err);
    }
  }

  if (withdrawActiveBtn) {
    withdrawActiveBtn.addEventListener("click", () => {
      const activeQ = getActiveQuestion();
      if (activeQ) withdrawQuestion(activeQ);
    });
  }

  if (withdrawToolbarBtn) {
    withdrawToolbarBtn.addEventListener("click", () => {
      if (
        activeIndex >= 0 &&
        questions[activeIndex] &&
        questions[activeIndex].is_published
      ) {
        withdrawQuestion(questions[activeIndex]);
      }
    });
  }

  let resultsPollCount = 0;
  let lastSubmissionCount = -1;
  let pollingResults = false;

  function scheduleNextResultsPoll(qId) {
    if (resultsPollTimer) clearTimeout(resultsPollTimer);
    const activeQ = getActiveQuestion();
    if (!activeQ || activeQ.id !== qId) {
      resultsPollTimer = null;
      return;
    }

    let delay;
    if (document.hidden) {
      delay = 20000;
    } else if (resultsPollCount < 4) {
      delay = 3500;
    } else {
      delay = 5500 * (0.8 + Math.random() * 0.4);
    }

    resultsPollTimer = setTimeout(() => {
      pollResults(qId);
    }, delay);
  }

  function checkActiveQuestionBanner() {
    const activeQ = getActiveQuestion();
    if (!activeBanner) return;

    if (resultsQuestionId !== (activeQ?.id ?? null)) {
      resultsQuestionId = activeQ?.id ?? null;
      latestSubmissionsMap.clear();
      lastSubmissionCount = -1;
      updateRosterChallengeBadges();
    }

    if (!activeQ) {
      activeBanner.style.display = "none";
      if (resultsPollTimer) clearTimeout(resultsPollTimer);
      resultsPollTimer = null;
      return;
    }

    activeBanner.style.display = "block";
    if (activeTitleEl) activeTitleEl.textContent = activeQ.title;

    resultsPollCount = 0;
    pollResults(activeQ.id);
  }

  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) {
      const activeQ = getActiveQuestion();
      if (activeQ) {
        pollResults(activeQ.id);
      }
    }
  });

  async function pollResults(qId) {
    if (!qId || pollingResults) return;
    pollingResults = true;
    clearTimeout(resultsPollTimer);
    try {
      const resp = await fetch(
        `/classes/${classCode}/questions/${qId}/results/?summary=1`,
      );
      const data = await resp.json();
      if (getActiveQuestion()?.id === qId && data.status === "ok" && activeStatsEl) {
        activeStatsEl.innerHTML = `
          <strong>${data.submitted_count}</strong> / ${data.total_joined} Submitted
          &middot; <span class="text-success"><strong>${data.correct_count}</strong> Marked correct</span>
        `;

        if (data.submitted_count !== lastSubmissionCount) {
          lastSubmissionCount = data.submitted_count;
          resultsPollCount = 0;
        } else {
          resultsPollCount++;
        }

        if (Array.isArray(data.submissions)) {
          latestSubmissionsMap.clear();
          data.submissions.forEach((submission) => {
            latestSubmissionsMap.set(submission.roll_number, submission);
          });
        }
        updateRosterChallengeBadges();
      }
    } catch (_) {
      resultsPollCount++;
    } finally {
      pollingResults = false;
      scheduleNextResultsPoll(getActiveQuestion()?.id);
    }
  }

  window.getStudentChallengeStatusHtml = function (roll) {
    const activeQ = getActiveQuestion();
    if (!activeQ) {
      return '<span class="text-muted text-xs">-</span>';
    }
    const sub = latestSubmissionsMap.get(roll);
    if (!sub) {
      return '<span class="badge badge-pending text-xs">Working</span>';
    }
    const statusBadge = `<span class="badge badge-outline text-xs">${escapeHtml(sub.verdict_label)}</span>`;

    const viewBtn = `<button type="button" class="btn btn-xs btn-outline btn-view-code" data-action="viewStudentCode" data-arg0="${escapeHtml(roll)}" style="margin-left: 0.4rem;" title="View student submitted code">
      <i class="fa-solid fa-code"></i> View Code
    </button>`;

    return `<div class="flex items-center">${statusBadge} ${viewBtn}</div>`;
  };

  function updateRosterChallengeBadges() {
    const rows = document.querySelectorAll("#roster-body tr");
    rows.forEach((row) => {
      const rollCell = row.querySelector("td.mono");
      if (!rollCell) return;
      const roll = row.dataset.roll || rollCell.textContent.trim();
      let statusCell = row.querySelector(".challenge-status-cell");
      if (!statusCell) {
        statusCell = document.createElement("td");
        statusCell.className = "challenge-status-cell";
        row.insertBefore(statusCell, row.lastElementChild);
      }

      const newHtml = window.getStudentChallengeStatusHtml(roll);
      if (statusCell.innerHTML !== newHtml) {
        statusCell.innerHTML = newHtml;
      }
    });
  }

  function renderStudentCodeModal(sub) {
    const modal = document.getElementById("student-code-modal");
    if (!modal) return;

    const titleEl = document.getElementById("modal-student-title");
    const subTitleEl = document.getElementById("modal-student-subtitle");
    const langBadgeEl = document.getElementById("modal-code-lang");
    const codeContentEl = document.getElementById("modal-code-content");
    const testResultsContainer = document.getElementById(
      "modal-test-results-container",
    );

    if (titleEl)
      titleEl.textContent = `${sub.name || "Student"} (${sub.roll_number})`;
    if (subTitleEl) {
      subTitleEl.textContent = `Submitted at ${sub.submitted_at || ""} · Student browser tests: ${sub.browser_check}`;
    }
    if (langBadgeEl)
      langBadgeEl.textContent = (sub.language || "code").toUpperCase();
    if (codeContentEl) codeContentEl.textContent = sub.code || "(no code)";

    if (testResultsContainer) {
      testResultsContainer.innerHTML = "";
      const results = Array.isArray(sub.test_results) ? sub.test_results : [];
      if (results.length === 0) {
        testResultsContainer.innerHTML =
          '<span class="text-xs text-muted">No test results metadata available.</span>';
      } else {
        results.forEach((r, idx) => {
          const div = document.createElement("div");
          div.className =
            "testcase-result-card " + (r.passed ? "passed" : "failed");
          div.style.marginBottom = "0.4rem";
          div.style.padding = "0.5rem 0.75rem";
          div.innerHTML = `
            <div class="flex items-center justify-between">
              <span class="font-semibold text-xs">Test Case #${idx + 1}</span>
              <span class="badge ${r.passed ? "badge-success" : "badge-danger"} text-xs">${r.passed ? "Passed" : "Failed"}</span>
            </div>
            ${r.durationMs ? `<span class="text-xs text-muted">${Number(r.durationMs)}ms</span>` : ""}
          `;
          testResultsContainer.appendChild(div);
        });
      }
    }

    const controls = document.getElementById("modal-attempt-review");
    const verdict = document.createElement("strong");
    verdict.textContent = sub.verdict_label;
    controls.replaceChildren(verdict);
    for (const value of ["correct", "incorrect"]) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "btn btn-sm btn-outline";
      button.textContent = value === "correct" ? "Correct" : "Incorrect";
      button.addEventListener("click", async () => {
        for (const control of controls.querySelectorAll("button")) control.disabled = true;
        try {
          const response = await fetch(sub.review_url, {
            method: "POST",
            headers: { "X-CSRFToken": getCsrfToken(), Accept: "application/json" },
            body: new URLSearchParams({ verdict: value }),
          });
          if (!response.ok) throw new Error("Review could not be saved.");
          const result = await response.json();
          verdict.textContent = result.verdict_label;
          pollResults(getActiveQuestion()?.id);
        } catch (error) {
          verdict.textContent = error.message;
        } finally {
          for (const control of controls.querySelectorAll("button")) control.disabled = false;
        }
      });
      controls.append(button);
    }
    const history = document.getElementById("modal-attempt-history");
    history.replaceChildren();
    for (const attempt of (sub.history || []).slice(1)) {
      const link = document.createElement("a");
      link.href = attempt.review_url;
      link.textContent = `Earlier attempt · ${attempt.submitted_at}`;
      const line = document.createElement("div");
      line.append(link);
      history.append(line);
    }

    modal.style.display = "flex";
  }

  window.viewStudentCode = async function (roll) {
    const sub = latestSubmissionsMap.get(roll);
    if (!sub) {
      alert("No submission found for " + roll);
      return;
    }
    const activeQ = getActiveQuestion();
    if (!activeQ) return;

    try {
      const resp = await fetch(
        `/classes/${classCode}/questions/${activeQ.id}/results/?roll=${encodeURIComponent(roll)}`,
      );
      const detail = await resp.json();
      if (detail.status === "ok") {
        renderStudentCodeModal(detail);
      } else {
        alert(detail.message || "Failed to load code.");
      }
    } catch (err) {
      alert("Failed to load code: " + err);
    }
  };

  window.closeStudentCodeModal = function () {
    const modal = document.getElementById("student-code-modal");
    if (modal) modal.style.display = "none";
  };

  window.copyModalCode = function () {
    const codeEl = document.getElementById("modal-code-content");
    if (!codeEl) return;
    const btn = document.getElementById("btn-copy-modal-code");
    navigator.clipboard
      .writeText(codeEl.textContent)
      .then(() => {
        if (btn) {
          btn.innerHTML = '<i class="fa-solid fa-check"></i> Copied!';
          setTimeout(() => {
            btn.innerHTML = '<i class="fa-solid fa-copy"></i> Copy Code';
          }, 2000);
        }
      })
      .catch(() => {});
  };

  const studentCodeModal = document.getElementById("student-code-modal");
  if (studentCodeModal) {
    studentCodeModal.addEventListener("click", (e) => {
      if (e.target === studentCodeModal) {
        window.closeStudentCodeModal();
      }
    });
  }
  window.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      window.closeStudentCodeModal();
    }
  });

  if (questions.length === 0) {
    activeIndex = -1;
    renderQuestionPills();
    updateToolbarButtons();
    closeWorkbench();
    checkActiveQuestionBanner();
  } else {
    const pubIndex = questions.findIndex((q) => q.is_published);
    activeIndex = pubIndex >= 0 ? pubIndex : 0;
    renderQuestionPills();
    loadQuestionIntoEditor(questions[activeIndex]);
    updateToolbarButtons();
    closeWorkbench();
    checkActiveQuestionBanner();
  }
})();
