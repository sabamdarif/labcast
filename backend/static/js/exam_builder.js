// SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
// Exam question authoring: LeetCode-style signature, per-language boilerplate, and test cases.

/* global marked, EXAM_DATA */

(function initExamBuilder() {
  const data = window.EXAM_DATA;
  if (!data) return;

  const allowedLanguages = Array.isArray(data.allowedLanguages) && data.allowedLanguages.length > 0
    ? data.allowedLanguages
    : ["python", "c", "cpp", "java"];

  let questions = Array.isArray(data.questions) ? [...data.questions] : [];
  let activeIndex = questions.length > 0 ? 0 : -1;
  let activeStarterLang = allowedLanguages[0] || "python";
  let autoSaveTimer = null;

  const questionsListEl = document.getElementById("questions-list");
  const questionCountEl = document.getElementById("question-count");
  const addQuestionBtn = document.getElementById("btn-add-question");

  const editorHeadingEl = document.getElementById("editor-heading");
  const titleInput = document.getElementById("question-title-input");

  // Signature and parameter elements
  const fnNameInput = document.getElementById("fn-name-input");
  const fnRetTypeInput = document.getElementById("fn-ret-type-input");
  const fnTakesInputCheckbox = document.getElementById("fn-takes-input");
  const paramsSection = document.getElementById("parameters-section");
  const paramsContainer = document.getElementById("parameters-container");
  const addParamBtn = document.getElementById("btn-add-param");
  const signaturePreviewBox = document.getElementById("signature-preview-box");

  // Starter code elements
  const starterLangTabs = document.getElementById("starter-lang-tabs");
  const starterCodeInput = document.getElementById("starter-code-input");
  const btnRegenerateTemplate = document.getElementById("btn-regenerate-template");

  // Problem description elements
  const markdownContainer = document.getElementById("markdown-container");
  const markdownInput = document.getElementById("question-markdown-input");
  const previewPane = document.getElementById("markdown-preview-pane");
  const tabBtnWrite = document.getElementById("tab-btn-write");
  const tabBtnPreview = document.getElementById("tab-btn-preview");
  const tabBtnSplit = document.getElementById("tab-btn-split");

  // Test cases elements
  const testcasesContainer = document.getElementById("testcases-container");
  const addTestcaseBtn = document.getElementById("btn-add-testcase");
  const deleteQuestionBtn = document.getElementById("btn-delete-question");
  const saveStatusEl = document.getElementById("save-status");
  const publishForm = document.getElementById("publish-exam-form");

  // ---------------------------------------------------------------------------
  // LeetCode Type & Boilerplate Generators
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

  function generateBoilerplate(lang, fnName, retType, takesInput, params) {
    const fn = fnName || "solve";
    const ret = retType || "void";
    const safeParams = takesInput && Array.isArray(params) ? params : [];

    if (lang === "python") {
      const paramStr = safeParams.length > 0
        ? safeParams.map((p) => `${p.name}: ${p.type || "any"}`).join(", ")
        : "";
      const retStr = ret === "void" ? "None" : ret;
      const args = paramStr ? `self, ${paramStr}` : "self";
      return `class Solution:\n    def ${fn}(${args}) -> ${retStr}:\n        pass\n`;
    }

    if (lang === "cpp") {
      const cppRet = mapCppType(ret);
      const paramStr = safeParams.length > 0
        ? safeParams.map((p) => {
            const cppT = mapCppType(p.type);
            const ref = cppT.includes("vector") || cppT === "string" ? "&" : "";
            return `${cppT}${ref} ${p.name}`;
          }).join(", ")
        : "";
      return `class Solution {\npublic:\n    ${cppRet} ${fn}(${paramStr}) {\n        \n    }\n};\n`;
    }

    if (lang === "java") {
      const javaRet = mapJavaType(ret);
      const paramStr = safeParams.length > 0
        ? safeParams.map((p) => `${mapJavaType(p.type)} ${p.name}`).join(", ")
        : "";
      return `class Solution {\n    public ${javaRet} ${fn}(${paramStr}) {\n        \n    }\n}\n`;
    }

    if (lang === "c") {
      const cRet = mapCType(ret);
      const paramStr = safeParams.length > 0
        ? safeParams.map((p) => `${mapCType(p.type)} ${p.name}`).join(", ")
        : "void";
      return `${cRet} ${fn}(${paramStr}) {\n    \n}\n`;
    }

    return `// Write your ${lang} solution here\n`;
  }

  function updateSignaturePreview() {
    const fnName = fnNameInput.value.trim() || "solve";
    const retType = fnRetTypeInput.value.trim() || "void";
    const takesInput = fnTakesInputCheckbox.checked;
    const currentQ = activeIndex >= 0 ? questions[activeIndex] : null;
    const params = currentQ && takesInput ? currentQ.parameters || [] : [];

    let paramText = "";
    if (takesInput && params.length > 0) {
      paramText = params.map((p) => `${p.name}: ${p.type || "any"}`).join(", ");
    }

    const pySig = `def ${fnName}(self${paramText ? ", " + paramText : ""}) -> ${retType === "void" ? "None" : retType}`;
    signaturePreviewBox.textContent = pySig;
  }

  // ---------------------------------------------------------------------------
  // Markdown Rendering (marked.js)
  // ---------------------------------------------------------------------------
  function renderMarkdown(rawText) {
    const raw = (rawText || "").trim();
    if (!raw) {
      return "<p class='text-muted'>Nothing to preview.</p>";
    }
    if (typeof window.marked !== "undefined") {
      const parseFn = typeof window.marked.parse === "function"
        ? window.marked.parse
        : (typeof window.marked === "function" ? window.marked : null);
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

  function updateMarkdownPreview() {
    if (!previewPane) return;
    previewPane.innerHTML = renderMarkdown(markdownInput ? markdownInput.value : "");
  }

  window.switchMarkdownTab = function (mode) {
    if (tabBtnWrite) tabBtnWrite.classList.toggle("active", mode === "write");
    if (tabBtnPreview) tabBtnPreview.classList.toggle("active", mode === "preview");
    if (tabBtnSplit) tabBtnSplit.classList.toggle("active", mode === "split");

    if (markdownContainer) {
      markdownContainer.classList.remove("mode-write", "mode-preview", "mode-split");
      markdownContainer.classList.add(`mode-${mode}`);
    }

    updateMarkdownPreview();

    if ((mode === "write" || mode === "split") && markdownInput) {
      markdownInput.focus();
    }
  };

  if (tabBtnWrite) tabBtnWrite.addEventListener("click", () => window.switchMarkdownTab("write"));
  if (tabBtnPreview) tabBtnPreview.addEventListener("click", () => window.switchMarkdownTab("preview"));
  if (tabBtnSplit) tabBtnSplit.addEventListener("click", () => window.switchMarkdownTab("split"));

  // ---------------------------------------------------------------------------
  // Starter Code Tabs
  // ---------------------------------------------------------------------------
  function renderStarterLangTabs() {
    starterLangTabs.innerHTML = "";
    allowedLanguages.forEach((lang) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "lang-tab-btn" + (lang === activeStarterLang ? " active" : "");
      btn.textContent = lang.toUpperCase();
      btn.addEventListener("click", () => {
        saveCurrentStarterCode();
        activeStarterLang = lang;
        renderStarterLangTabs();
        loadStarterCodeForLang(lang);
      });
      starterLangTabs.appendChild(btn);
    });
  }

  function saveCurrentStarterCode() {
    if (activeIndex < 0 || !questions[activeIndex]) return;
    const q = questions[activeIndex];
    if (!q.starter_code) q.starter_code = {};
    q.starter_code[activeStarterLang] = starterCodeInput.value;
  }

  function loadStarterCodeForLang(lang) {
    if (activeIndex < 0 || !questions[activeIndex]) return;
    const q = questions[activeIndex];
    if (!q.starter_code) q.starter_code = {};

    if (q.starter_code[lang] !== undefined) {
      starterCodeInput.value = q.starter_code[lang];
    } else {
      const gen = generateBoilerplate(
        lang,
        q.function_name,
        q.return_type,
        q.takes_input,
        q.parameters
      );
      starterCodeInput.value = gen;
      q.starter_code[lang] = gen;
    }
  }

  btnRegenerateTemplate.addEventListener("click", () => {
    if (activeIndex < 0 || !questions[activeIndex]) return;
    const q = questions[activeIndex];
    const gen = generateBoilerplate(
      activeStarterLang,
      fnNameInput.value.trim(),
      fnRetTypeInput.value.trim(),
      fnTakesInputCheckbox.checked,
      q.parameters || []
    );
    starterCodeInput.value = gen;
    if (!q.starter_code) q.starter_code = {};
    q.starter_code[activeStarterLang] = gen;
    scheduleAutoSave();
  });

  starterCodeInput.addEventListener("input", () => {
    saveCurrentStarterCode();
    scheduleAutoSave();
  });

  // ---------------------------------------------------------------------------
  // Parameters Section
  // ---------------------------------------------------------------------------
  function renderParameters(params) {
    paramsContainer.innerHTML = "";
    const list = Array.isArray(params) ? params : [];

    if (list.length === 0) {
      paramsContainer.innerHTML = "<p class='text-xs text-muted mb-1'>No parameters defined. Click '+ Add Parameter'.</p>";
      return;
    }

    list.forEach((p, idx) => {
      const row = document.createElement("div");
      row.className = "param-table-row";
      row.innerHTML = `
        <input type="text" class="form-input font-mono text-xs param-name" placeholder="name (e.g. nums)" value="${escapeHtml(p.name || "")}">
        <input type="text" class="form-input font-mono text-xs param-type" placeholder="type (e.g. list[int])" value="${escapeHtml(p.type || "int")}">
        <button type="button" class="btn btn-xs btn-outline btn-outline-danger btn-del-param" data-index="${idx}" title="Remove parameter">
          <i class="fa-solid fa-times"></i>
        </button>
      `;
      paramsContainer.appendChild(row);
    });

    paramsContainer.querySelectorAll(".btn-del-param").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        const idx = parseInt(e.currentTarget.dataset.index, 10);
        removeParameter(idx);
      });
    });

    paramsContainer.querySelectorAll(".param-name, .param-type").forEach((el) => {
      el.addEventListener("input", () => {
        syncParametersFromDOM();
        updateSignaturePreview();
        renderTestCases(questions[activeIndex].test_cases || []);
        scheduleAutoSave();
      });
    });
  }

  function addParameter() {
    if (activeIndex < 0) return;
    const q = questions[activeIndex];
    if (!q.parameters) q.parameters = [];
    syncParametersFromDOM();

    const nextIdx = q.parameters.length + 1;
    q.parameters.push({ name: `arg${nextIdx}`, type: "int" });
    renderParameters(q.parameters);
    updateSignaturePreview();
    renderTestCases(q.test_cases || []);
    scheduleAutoSave();
  }

  function removeParameter(idx) {
    if (activeIndex < 0) return;
    const q = questions[activeIndex];
    syncParametersFromDOM();
    q.parameters.splice(idx, 1);
    renderParameters(q.parameters);
    updateSignaturePreview();
    renderTestCases(q.test_cases || []);
    scheduleAutoSave();
  }

  function syncParametersFromDOM() {
    if (activeIndex < 0 || !questions[activeIndex]) return;
    const rows = paramsContainer.querySelectorAll(".param-table-row");
    const updated = [];
    rows.forEach((row) => {
      const nameEl = row.querySelector(".param-name");
      const typeEl = row.querySelector(".param-type");
      if (nameEl) {
        updated.push({
          name: nameEl.value.trim().replace(/\s+/g, "_"),
          type: typeEl ? typeEl.value.trim() : "int",
        });
      }
    });
    questions[activeIndex].parameters = updated;
  }

  addParamBtn.addEventListener("click", addParameter);

  fnTakesInputCheckbox.addEventListener("change", () => {
    if (activeIndex < 0 || !questions[activeIndex]) return;
    const takesInput = fnTakesInputCheckbox.checked;
    questions[activeIndex].takes_input = takesInput;
    paramsSection.style.display = takesInput ? "block" : "none";
    updateSignaturePreview();
    renderTestCases(questions[activeIndex].test_cases || []);
    scheduleAutoSave();
  });

  fnNameInput.addEventListener("input", () => {
    if (activeIndex < 0 || !questions[activeIndex]) return;
    questions[activeIndex].function_name = fnNameInput.value.trim();
    updateSignaturePreview();
    scheduleAutoSave();
  });

  fnRetTypeInput.addEventListener("input", () => {
    if (activeIndex < 0 || !questions[activeIndex]) return;
    questions[activeIndex].return_type = fnRetTypeInput.value.trim();
    updateSignaturePreview();
    scheduleAutoSave();
  });

  // ---------------------------------------------------------------------------
  // Auto-Save Management
  // ---------------------------------------------------------------------------
  function scheduleAutoSave() {
    if (activeIndex < 0) return;
    if (saveStatusEl) {
      saveStatusEl.textContent = "Unsaved changes...";
    }
    clearTimeout(autoSaveTimer);
    autoSaveTimer = setTimeout(() => {
      saveActiveQuestion(true);
    }, 750);
  }

  function saveActiveQuestion(silent = false) {
    clearTimeout(autoSaveTimer);
    if (activeIndex < 0 || !questions[activeIndex]) {
      return Promise.resolve(null);
    }

    syncParametersFromDOM();
    saveCurrentStarterCode();
    syncCurrentTestCasesFromDOM();

    const title = titleInput.value.trim();
    if (!title) {
      if (saveStatusEl) saveStatusEl.textContent = "Enter question title to auto-save";
      return Promise.resolve(null);
    }

    const currentQ = questions[activeIndex];
    currentQ.title = title;
    currentQ.description_markdown = markdownInput.value;
    currentQ.function_name = fnNameInput.value.trim() || "solve";
    currentQ.return_type = fnRetTypeInput.value.trim() || "void";
    currentQ.takes_input = fnTakesInputCheckbox.checked;

    if (saveStatusEl) {
      saveStatusEl.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Saving...';
    }

    return fetch(data.saveUrl, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-CSRFToken": data.csrfToken,
      },
      body: JSON.stringify({
        id: currentQ.id || null,
        title: currentQ.title,
        description_markdown: currentQ.description_markdown,
        function_name: currentQ.function_name,
        return_type: currentQ.return_type,
        takes_input: currentQ.takes_input,
        parameters: currentQ.parameters || [],
        starter_code: currentQ.starter_code || {},
        test_cases: currentQ.test_cases || [],
      }),
    })
      .then((res) => res.json())
      .then((result) => {
        if (result.status === "ok" && result.question) {
          questions[activeIndex] = result.question;
          if (saveStatusEl) {
            const timeStr = new Date().toLocaleTimeString([], {
              hour: "2-digit",
              minute: "2-digit",
              second: "2-digit",
            });
            saveStatusEl.innerHTML = `<i class="fa-solid fa-check text-success"></i> Saved at ${timeStr}`;
          }
          updateSidebarQuestionTitles();
          return result.question;
        } else {
          if (saveStatusEl) saveStatusEl.textContent = "Error saving";
          if (!silent) alert(result.error || "Failed to save question.");
          throw new Error(result.error || "Failed to save");
        }
      })
      .catch((err) => {
        if (saveStatusEl) saveStatusEl.textContent = "Network error";
        if (!silent) alert("Error saving: " + err);
        throw err;
      });
  }

  function updateSidebarQuestionTitles() {
    const items = questionsListEl.querySelectorAll(".question-item");
    if (items[activeIndex] && questions[activeIndex]) {
      const q = questions[activeIndex];
      const span = items[activeIndex].querySelector("span");
      if (span) span.textContent = q.title || "Untitled";
      const meta = items[activeIndex].querySelector(".text-xs");
      if (meta) meta.textContent = `${(q.test_cases || []).length} test case(s)`;
    }
  }

  // ---------------------------------------------------------------------------
  // Question List Rendering
  // ---------------------------------------------------------------------------
  function renderQuestionList() {
    questionCountEl.textContent = questions.length;
    questionsListEl.innerHTML = "";

    if (questions.length === 0) {
      questionsListEl.innerHTML = "<p class='text-xs text-muted'>No questions yet. Click '+ Add'.</p>";
      clearEditor();
      return;
    }

    questions.forEach((q, idx) => {
      const item = document.createElement("div");
      item.className = "question-item" + (idx === activeIndex ? " active" : "");
      item.innerHTML = `
        <div>
          <strong>Q${idx + 1}:</strong> <span>${escapeHtml(q.title || "Untitled")}</span>
          <div class="text-xs text-muted">${(q.test_cases || []).length} test case(s)</div>
        </div>
      `;
      item.addEventListener("click", () => {
        selectQuestion(idx);
      });
      questionsListEl.appendChild(item);
    });

    if (activeIndex >= 0 && activeIndex < questions.length) {
      loadQuestionIntoEditor(questions[activeIndex]);
    }
  }

  function clearEditor() {
    activeIndex = -1;
    editorHeadingEl.textContent = "Question Editor";
    titleInput.value = "";
    fnNameInput.value = "solve";
    fnRetTypeInput.value = "void";
    fnTakesInputCheckbox.checked = true;
    paramsContainer.innerHTML = "";
    starterCodeInput.value = "";
    markdownInput.value = "";
    updateMarkdownPreview();
    testcasesContainer.innerHTML = "<p class='text-sm text-muted'>Add a question first.</p>";
    deleteQuestionBtn.disabled = true;
    addTestcaseBtn.disabled = true;
    if (saveStatusEl) saveStatusEl.textContent = "";
  }

  function selectQuestion(idx) {
    if (idx === activeIndex) return;
    if (activeIndex >= 0 && titleInput.value.trim()) {
      saveActiveQuestion(true);
    }
    activeIndex = idx;
    window.switchMarkdownTab("write");
    renderQuestionList();
  }

  function loadQuestionIntoEditor(q) {
    deleteQuestionBtn.disabled = false;
    addTestcaseBtn.disabled = false;

    editorHeadingEl.textContent = `Question ${activeIndex + 1}`;
    titleInput.value = q.title || "";
    markdownInput.value = q.description_markdown || "";
    updateMarkdownPreview();

    fnNameInput.value = q.function_name || "solve";
    fnRetTypeInput.value = q.return_type || "void";
    fnTakesInputCheckbox.checked = q.takes_input !== false;
    paramsSection.style.display = q.takes_input !== false ? "block" : "none";

    renderParameters(q.parameters || []);
    updateSignaturePreview();

    renderStarterLangTabs();
    loadStarterCodeForLang(activeStarterLang);

    renderTestCases(q.test_cases || []);
    if (saveStatusEl) saveStatusEl.textContent = "";
  }

  // ---------------------------------------------------------------------------
  // Test Cases Rendering
  // ---------------------------------------------------------------------------
  function renderTestCases(testCases) {
    testcasesContainer.innerHTML = "";
    const currentQ = activeIndex >= 0 ? questions[activeIndex] : null;
    const takesInput = currentQ ? currentQ.takes_input !== false : true;
    const params = currentQ && takesInput ? currentQ.parameters || [] : [];

    if (testCases.length === 0) {
      testcasesContainer.innerHTML = `
        <div class="testcase-card empty-state" style="padding: 1.5rem; text-align: center;">
          <p class="text-sm text-muted mb-1">No test cases yet.</p>
          <button type="button" class="btn btn-xs btn-outline" id="btn-add-first-testcase">
            <i class="fa-solid fa-plus"></i> Add first test case
          </button>
        </div>
      `;
      const btn = document.getElementById("btn-add-first-testcase");
      if (btn) btn.addEventListener("click", addTestCase);
      return;
    }

    testCases.forEach((tc, idx) => {
      const card = document.createElement("div");
      card.className = "testcase-card";
      card.dataset.index = idx;

      let inputFieldsHtml = "";
      if (takesInput) {
        if (params.length === 0) {
          inputFieldsHtml = `
            <div class="form-group mb-1">
              <label class="form-label text-xs font-mono">input =</label>
              <textarea class="form-textarea font-mono tc-input" rows="2" placeholder="Input string (leave blank if none)">${escapeHtml(tc.input_data || "")}</textarea>
            </div>
          `;
        } else {
          inputFieldsHtml = `<div class="mb-2"><label class="form-label text-xs font-semibold">input =</label>`;
          params.forEach((p) => {
            const val = tc.input_params && tc.input_params[p.name] !== undefined
              ? tc.input_params[p.name]
              : "";
            inputFieldsHtml += `
              <div class="tc-param-grid">
                <span class="badge font-mono text-xs" style="justify-content: flex-start;">${escapeHtml(p.name)} =</span>
                <input type="text" class="form-input font-mono text-xs tc-param-val" data-param="${escapeHtml(p.name)}" placeholder="Value (e.g. [2,7,11,15] or 9)" value="${escapeHtml(val)}">
              </div>
            `;
          });
          inputFieldsHtml += `</div>`;
        }
      } else {
        inputFieldsHtml = `
          <div class="p-1 mb-1 text-xs text-muted" style="background: var(--surface-dim); border-radius: var(--radius-sm);">
            <i class="fa-solid fa-info-circle"></i> This question takes no input parameters.
          </div>
        `;
      }

      card.innerHTML = `
        <div class="flex items-center justify-between mb-1">
          <strong>Case #${idx + 1}</strong>
          <button type="button" class="btn btn-xs btn-outline btn-outline-danger btn-del-case" data-index="${idx}" title="Remove test case">
            <i class="fa-solid fa-trash"></i>
          </button>
        </div>
        ${inputFieldsHtml}
        <div class="form-group mb-1">
          <label class="form-label text-xs font-mono">output = <span class="text-danger">*</span></label>
          <textarea class="form-textarea font-mono tc-output" rows="2" placeholder="e.g. [0,1] or Hello World">${escapeHtml(tc.expected_output || "")}</textarea>
        </div>
        <label class="checkbox-label text-xs">
          <input type="checkbox" class="tc-hidden form-checkbox" ${tc.is_hidden ? "checked" : ""}>
          <span>Hidden test case (evaluate only on submission)</span>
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

    testcasesContainer.querySelectorAll(".tc-input, .tc-output, .tc-param-val").forEach((el) => {
      el.addEventListener("input", scheduleAutoSave);
    });
    testcasesContainer.querySelectorAll(".tc-hidden").forEach((el) => {
      el.addEventListener("change", scheduleAutoSave);
    });
  }

  function addTestCase() {
    if (activeIndex < 0) return;
    if (!questions[activeIndex].test_cases) {
      questions[activeIndex].test_cases = [];
    }
    syncCurrentTestCasesFromDOM();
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
    syncCurrentTestCasesFromDOM();
    questions[activeIndex].test_cases.splice(idx, 1);
    renderTestCases(questions[activeIndex].test_cases);
    scheduleAutoSave();
  }

  function syncCurrentTestCasesFromDOM() {
    if (activeIndex < 0 || !questions[activeIndex]) return;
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
        if (paramName) {
          inputParams[paramName] = pEl.value;
        }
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

  // ---------------------------------------------------------------------------
  // Input Auto-Save Event Listeners
  // ---------------------------------------------------------------------------
  titleInput.addEventListener("input", scheduleAutoSave);
  markdownInput.addEventListener("input", () => {
    updateMarkdownPreview();
    scheduleAutoSave();
  });

  // ---------------------------------------------------------------------------
  // Question Actions (Add, Delete)
  // ---------------------------------------------------------------------------
  addQuestionBtn.addEventListener("click", () => {
    if (activeIndex >= 0 && titleInput.value.trim()) {
      saveActiveQuestion(true);
    }
    const newQ = {
      id: null,
      title: "New Question",
      description_markdown: "",
      function_name: "solve",
      return_type: "void",
      takes_input: true,
      parameters: [],
      starter_code: {},
      test_cases: [
        {
          input_params: {},
          input_data: "",
          expected_output: "",
          is_hidden: false,
        },
      ],
    };
    questions.push(newQ);
    selectQuestion(questions.length - 1);
    titleInput.focus();
    titleInput.select();
    scheduleAutoSave();
  });

  addTestcaseBtn.addEventListener("click", addTestCase);

  deleteQuestionBtn.addEventListener("click", () => {
    if (activeIndex < 0) return;
    const q = questions[activeIndex];
    if (!confirm(`Delete "${q.title || "this question"}"?`)) return;

    clearTimeout(autoSaveTimer);

    if (!q.id) {
      questions.splice(activeIndex, 1);
      activeIndex = Math.max(0, activeIndex - 1);
      renderQuestionList();
      return;
    }

    fetch(data.saveUrl, {
      method: "DELETE",
      headers: {
        "Content-Type": "application/json",
        "X-CSRFToken": data.csrfToken,
      },
      body: JSON.stringify({ id: q.id }),
    })
      .then((res) => res.json())
      .then((result) => {
        if (result.status === "ok") {
          questions.splice(activeIndex, 1);
          activeIndex = Math.max(0, activeIndex - 1);
          renderQuestionList();
        } else {
          alert(result.error || "Failed to delete question.");
        }
      })
      .catch((err) => {
        alert("Network error: " + err);
      });
  });

  // ---------------------------------------------------------------------------
  // Publish & Start Form Interception
  // ---------------------------------------------------------------------------
  if (publishForm) {
    publishForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const confirmed = confirm("Publish and start this exam now?");
      if (!confirmed) return;

      clearTimeout(autoSaveTimer);
      if (activeIndex >= 0 && titleInput.value.trim()) {
        if (saveStatusEl) {
          saveStatusEl.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Saving changes...';
        }
        try {
          await saveActiveQuestion(true);
        } catch (_) {}
      }
      publishForm.submit();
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

  // Initial render
  if (questions.length === 0) {
    addQuestionBtn.click();
  } else {
    renderQuestionList();
  }
})();
