// SPDX-License-Identifier: MIT
// SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
// Exam question authoring: dual mode (Console stdin/stdout vs Function signature), starter presets, friendly types, and test cases.

/* global marked, EXAM_DATA */

(function initExamBuilder() {
  const data = window.EXAM_DATA;
  if (!data) return;

  const allowedLanguages =
    Array.isArray(data.allowedLanguages) && data.allowedLanguages.length > 0
      ? data.allowedLanguages
      : ["python", "c", "cpp", "java"];

  let questions = Array.isArray(data.questions) ? [...data.questions] : [];
  let activeIndex = questions.length > 0 ? 0 : -1;
  let activeStarterLang = allowedLanguages[0] || "python";
  let autoSaveTimer = null;
  let saveQueue = Promise.resolve();
  const unsaved = new Set();

  const questionsListEl = document.getElementById("questions-list");
  const questionCountEl = document.getElementById("question-count");
  const addQuestionBtn = document.getElementById("btn-add-question");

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
  const publishForm = document.getElementById("publish-exam-form");
  const editorCard = document.getElementById("question-editor-card");
  const editorOverlay = document.getElementById("editor-empty-overlay");
  const editorIndicator = document.getElementById("editor-empty-indicator");
  let emptyIndicatorTimer = null;

  const CANONICAL_TYPES = {
    void: { c: "void", cpp: "void", java: "void", python: "void" },
    int: { c: "int", cpp: "int", java: "int", python: "int" },
    str: { c: "char*", cpp: "string", java: "String", python: "str" },
    bool: { c: "bool", cpp: "bool", java: "boolean", python: "bool" },
    float: { c: "double", cpp: "double", java: "double", python: "float" },
    "list[int]": {
      c: "int*",
      cpp: "vector<int>",
      java: "int[]",
      python: "list[int]",
    },
    "list[str]": {
      c: "char**",
      cpp: "vector<string>",
      java: "String[]",
      python: "list[str]",
    },
    "list[list[int]]": {
      c: "int**",
      cpp: "vector<vector<int>>",
      java: "int[][]",
      python: "list[list[int]]",
    },
  };

  const FRIENDLY_TYPES = [
    { value: "int", label: "Number (int)" },
    { value: "float", label: "Decimal (float)" },
    { value: "str", label: "Text (string)" },
    { value: "bool", label: "True / False (bool)" },
    { value: "list[int]", label: "List of Numbers (array)" },
    { value: "list[str]", label: "List of Text" },
    { value: "list[list[int]]", label: "2D Matrix of Numbers" },
  ];

  const STARTER_PRESETS = {
    add_numbers: {
      title: "Add Two Numbers",
      fnName: "add",
      retType: "int",
      params: [
        { name: "a", type: "int" },
        { name: "b", type: "int" },
      ],
      description:
        "Write a function `add(a, b)` that returns the sum of two integers.\n\n### Example 1:\n**Input:** a = 5, b = 7\n**Output:** 12",
      testCases: [
        {
          input_params: { a: "5", b: "7" },
          input_data: "",
          expected_output: "12",
          is_hidden: false,
        },
        {
          input_params: { a: "-3", b: "8" },
          input_data: "",
          expected_output: "5",
          is_hidden: false,
        },
      ],
    },
    array_sum: {
      title: "Array Sum",
      fnName: "sumArray",
      retType: "int",
      params: [{ name: "nums", type: "list[int]" }],
      description:
        "Write a function `sumArray(nums)` that returns the sum of all elements in the array `nums`.\n\n### Example 1:\n**Input:** nums = [1, 2, 3, 4, 5]\n**Output:** 15",
      testCases: [
        {
          input_params: { nums: "[1, 2, 3, 4, 5]" },
          input_data: "",
          expected_output: "15",
          is_hidden: false,
        },
        {
          input_params: { nums: "[10, -2, 5]" },
          input_data: "",
          expected_output: "13",
          is_hidden: false,
        },
      ],
    },
    two_sum: {
      title: "Two Sum",
      fnName: "twoSum",
      retType: "list[int]",
      params: [
        { name: "nums", type: "list[int]" },
        { name: "target", type: "int" },
      ],
      description:
        "Given an array of integers `nums` and an integer `target`, return indices of the two numbers such that they add up to `target`.\n\n### Example 1:\n**Input:** nums = [2, 7, 11, 15], target = 9\n**Output:** [0, 1]",
      testCases: [
        {
          input_params: { nums: "[2, 7, 11, 15]", target: "9" },
          input_data: "",
          expected_output: "[0, 1]",
          is_hidden: false,
        },
        {
          input_params: { nums: "[3, 2, 4]", target: "6" },
          input_data: "",
          expected_output: "[1, 2]",
          is_hidden: false,
        },
      ],
    },
    palindrome: {
      title: "Valid Palindrome",
      fnName: "isPalindrome",
      retType: "bool",
      params: [{ name: "s", type: "str" }],
      description:
        'Given a string `s`, return `true` if it is a palindrome, or `false` otherwise.\n\n### Example 1:\n**Input:** s = "racecar"\n**Output:** true',
      testCases: [
        {
          input_params: { s: '"racecar"' },
          input_data: "",
          expected_output: "true",
          is_hidden: false,
        },
        {
          input_params: { s: '"hello"' },
          input_data: "",
          expected_output: "false",
          is_hidden: false,
        },
      ],
    },
  };

  function toCanonicalType(typeStr) {
    const t = (typeStr || "").trim();
    if (!t || t === "void" || t === "None") return "void";
    if (t === "int") return "int";
    if (
      t === "str" ||
      t === "string" ||
      t === "String" ||
      t === "char*" ||
      t === "char *"
    )
      return "str";
    if (t === "bool" || t === "boolean") return "bool";
    if (t === "float" || t === "double") return "float";
    if (
      t === "list[int]" ||
      t === "int*" ||
      t === "int *" ||
      t === "int[]" ||
      t === "vector<int>"
    )
      return "list[int]";
    if (
      t === "list[str]" ||
      t === "char**" ||
      t === "char **" ||
      t === "String[]" ||
      t === "vector<string>"
    )
      return "list[str]";
    if (
      t === "list[list[int]]" ||
      t === "int[][]" ||
      t === "int**" ||
      t === "vector<vector<int>>"
    )
      return "list[list[int]]";
    return t;
  }

  function fromCanonicalType(canonicalType, lang) {
    const c = toCanonicalType(canonicalType);
    if (CANONICAL_TYPES[c] && CANONICAL_TYPES[c][lang]) {
      return CANONICAL_TYPES[c][lang];
    }
    return canonicalType || "void";
  }

  function isQuestionInConsoleMode(q) {
    if (!q) return false;
    if (q.question_mode === "console") return true;
    if (q.question_mode === "function") return false;
    const hasParams = Array.isArray(q.parameters) && q.parameters.length > 0;
    const isMainOrEmpty = !q.function_name || q.function_name === "main";
    const hasStdin = (q.test_cases || []).some(
      (tc) => (tc.input_data || "").trim().length > 0,
    );
    return isMainOrEmpty && !hasParams && hasStdin;
  }

  function normalizeArrayInput(rawVal) {
    const s = (rawVal || "").trim();
    if (!s) return s;
    if (s.startsWith("[") && s.endsWith("]")) return s;
    if (s.includes(",")) {
      const items = s
        .split(",")
        .map((x) => x.trim())
        .filter((x) => x.length > 0);
      const isAllNum = items.every((x) => !isNaN(Number(x)));
      if (isAllNum) {
        return `[${items.join(", ")}]`;
      }
      const quoted = items.map((x) => {
        if (
          (x.startsWith('"') && x.endsWith('"')) ||
          (x.startsWith("'") && x.endsWith("'"))
        ) {
          return JSON.stringify(x.slice(1, -1));
        }
        return JSON.stringify(x);
      });
      return `[${quoted.join(", ")}]`;
    }
    return s;
  }

  function normalizeExpectedOutput(rawVal) {
    const s = (rawVal || "").trim();
    if (s.toLowerCase() === "true") return "true";
    if (s.toLowerCase() === "false") return "false";
    return s;
  }

  function generateConsoleBoilerplate(lang) {
    if (lang === "python") {
      return "# Read input from standard input (stdin)\n# Example:\n# n = int(input().strip())\n# print(n)\n";
    }
    if (lang === "c") {
      return "#include <stdio.h>\n\nint main() {\n    // Read input using scanf or fgets\n    \n    return 0;\n}\n";
    }
    if (lang === "cpp") {
      return "#include <iostream>\nusing namespace std;\n\nint main() {\n    // Read input using cin\n    \n    return 0;\n}\n";
    }
    if (lang === "java") {
      return "import java.util.Scanner;\n\npublic class Main {\n    public static void main(String[] args) {\n        Scanner scanner = new Scanner(System.in);\n        // Read input using scanner\n        \n    }\n}\n";
    }
    return `// Write your ${lang} program here\n`;
  }

  function generateBoilerplate(
    lang,
    fnName,
    canonicalRetType,
    params,
    isConsole,
  ) {
    if (isConsole) {
      return generateConsoleBoilerplate(lang);
    }
    const fn = (fnName || "").trim() || "solve";
    const canonRet = toCanonicalType(canonicalRetType);
    const safeParams = Array.isArray(params) ? params : [];

    if (lang === "python") {
      const paramStr =
        safeParams.length > 0
          ? safeParams
              .map(
                (p, i) =>
                  `${(p.name || "").trim() || `arg${i + 1}`}: ${fromCanonicalType(p.type, "python")}`,
              )
              .join(", ")
          : "";
      const retStr =
        canonRet === "void" ? "None" : fromCanonicalType(canonRet, "python");
      const args = paramStr ? `self, ${paramStr}` : "self";
      return `class Solution:\n    def ${fn}(${args}) -> ${retStr}:\n        pass\n`;
    }

    if (lang === "cpp") {
      const cppRet = fromCanonicalType(canonRet, "cpp");
      const paramParts = safeParams.map((p, i) => {
        const cppT = fromCanonicalType(p.type, "cpp");
        const isComplex = cppT.includes("vector") || cppT === "string";
        const pName = (p.name || "").trim() || `arg${i + 1}`;
        return isComplex ? `const ${cppT}& ${pName}` : `${cppT} ${pName}`;
      });
      const paramStr = paramParts.join(", ");
      return `class Solution {\npublic:\n    ${cppRet} ${fn}(${paramStr}) {\n        \n    }\n};\n`;
    }

    if (lang === "java") {
      const javaRet = fromCanonicalType(canonRet, "java");
      const paramStr =
        safeParams.length > 0
          ? safeParams
              .map(
                (p, i) =>
                  `${fromCanonicalType(p.type, "java")} ${(p.name || "").trim() || `arg${i + 1}`}`,
              )
              .join(", ")
          : "";
      return `class Solution {\n    public ${javaRet} ${fn}(${paramStr}) {\n        \n    }\n}\n`;
    }

    if (lang === "c") {
      const cRet = fromCanonicalType(canonRet, "c");
      const paramParts = [];
      safeParams.forEach((p, i) => {
        const pName = (p.name || "").trim() || `arg${i + 1}`;
        const cType = fromCanonicalType(p.type, "c");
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
      const paramStr = paramParts.length > 0 ? paramParts.join(", ") : "void";
      return `${cRet} ${fn}(${paramStr}) {\n    \n}\n`;
    }

    return `// Write your ${lang} solution here\n`;
  }

  function updateSignaturePreview() {
    if (!signaturePreviewBox || activeIndex < 0 || !questions[activeIndex])
      return;
    const q = questions[activeIndex];
    const isConsole = isQuestionInConsoleMode(q);
    if (isConsole) {
      signaturePreviewBox.textContent =
        "// Standard Console Program (stdin -> stdout)";
      return;
    }

    const fn = (fnNameInput.value || "").trim() || "solve";
    const canonRet = toCanonicalType(q.return_type);
    const lang = activeStarterLang || "python";
    const params = Array.isArray(q.parameters) ? q.parameters : [];

    let sigText = "";
    if (lang === "c") {
      const ret = fromCanonicalType(canonRet, "c");
      const paramParts = [];
      params.forEach((p, i) => {
        const pName = (p.name || "").trim() || `arg${i + 1}`;
        const cType = fromCanonicalType(p.type, "c");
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
      const paramStr = paramParts.length > 0 ? paramParts.join(", ") : "void";
      sigText = `${ret} ${fn}(${paramStr})`;
    } else if (lang === "cpp") {
      const ret = fromCanonicalType(canonRet, "cpp");
      const paramParts = params.map((p, i) => {
        const cppT = fromCanonicalType(p.type, "cpp");
        const isComplex = cppT.includes("vector") || cppT === "string";
        const pName = (p.name || "").trim() || `arg${i + 1}`;
        return isComplex ? `const ${cppT}& ${pName}` : `${cppT} ${pName}`;
      });
      const paramStr = paramParts.join(", ");
      sigText = `${ret} ${fn}(${paramStr})`;
    } else if (lang === "java") {
      const ret = fromCanonicalType(canonRet, "java");
      const paramStr =
        params.length > 0
          ? params
              .map(
                (p, i) =>
                  `${fromCanonicalType(p.type, "java")} ${(p.name || "").trim() || `arg${i + 1}`}`,
              )
              .join(", ")
          : "";
      sigText = `public ${ret} ${fn}(${paramStr})`;
    } else {
      const ret = fromCanonicalType(canonRet, "python");
      const retStr = ret === "void" ? "None" : ret;
      const paramStr =
        params.length > 0
          ? params
              .map(
                (p, i) =>
                  `${(p.name || "").trim() || `arg${i + 1}`}: ${fromCanonicalType(p.type, "python")}`,
              )
              .join(", ")
          : "";
      const args = paramStr ? `self, ${paramStr}` : "self";
      sigText = `def ${fn}(${args}) -> ${retStr}:`;
    }

    signaturePreviewBox.textContent = sigText;
  }

  function renderMarkdown(rawText) {
    return window.labcastMarkdown(rawText || "");
  }

  function updateMarkdownPreview() {
    if (!previewPane) return;
    previewPane.innerHTML = renderMarkdown(
      markdownInput ? markdownInput.value : "",
    );
  }

  window.switchMarkdownTab = function (mode) {
    const isWrite = mode === "write";
    if (tabBtnWrite) tabBtnWrite.classList.toggle("active", isWrite);
    if (tabBtnPreview) tabBtnPreview.classList.toggle("active", !isWrite);

    if (markdownContainer) {
      markdownContainer.classList.remove("mode-write", "mode-preview");
      markdownContainer.classList.add(isWrite ? "mode-write" : "mode-preview");
    }

    if (!isWrite) {
      updateMarkdownPreview();
    } else if (markdownInput) {
      markdownInput.focus();
    }
  };

  if (tabBtnWrite)
    tabBtnWrite.addEventListener("click", () =>
      window.switchMarkdownTab("write"),
    );
  if (tabBtnPreview)
    tabBtnPreview.addEventListener("click", () =>
      window.switchMarkdownTab("preview"),
    );

  function renderStarterLangTabs() {
    if (!starterLangTabs) return;
    starterLangTabs.innerHTML = "";

    allowedLanguages.forEach((lang) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className =
        "lang-tab-btn" + (lang === activeStarterLang ? " active" : "");
      btn.textContent = lang.toUpperCase();
      btn.addEventListener("click", () => {
        switchLanguageTab(lang);
      });
      starterLangTabs.appendChild(btn);
    });
  }

  function switchLanguageTab(lang) {
    if (activeIndex >= 0 && questions[activeIndex]) {
      saveCurrentStarterCode();
    }

    activeStarterLang = lang;
    renderStarterLangTabs();

    if (activeIndex >= 0 && questions[activeIndex]) {
      updateSignaturePreview();
      loadStarterCodeForLang(lang);
    }
  }

  function autoUpdateStarterCode() {
    if (activeIndex < 0 || !questions[activeIndex]) return;
    const q = questions[activeIndex];
    if (!q.starter_code) q.starter_code = {};

    const isConsole = isQuestionInConsoleMode(q);
    const fn = (fnNameInput.value || "").trim() || "solve";
    const ret = q.return_type || "void";
    const params = q.parameters || [];

    allowedLanguages.forEach((lang) => {
      const code = generateBoilerplate(lang, fn, ret, params, isConsole);
      q.starter_code[lang] = code;
      if (lang === activeStarterLang && starterCodeInput) {
        starterCodeInput.value = code;
      }
    });
  }

  function saveCurrentStarterCode() {
    if (activeIndex < 0 || !questions[activeIndex] || !starterCodeInput) return;
    const q = questions[activeIndex];
    if (!q.starter_code) q.starter_code = {};
    q.starter_code[activeStarterLang] = starterCodeInput.value;
  }

  function loadStarterCodeForLang(lang) {
    if (activeIndex < 0 || !questions[activeIndex] || !starterCodeInput) return;
    const q = questions[activeIndex];
    if (!q.starter_code) q.starter_code = {};

    if (
      q.starter_code[lang] !== undefined &&
      q.starter_code[lang].trim() !== ""
    ) {
      starterCodeInput.value = q.starter_code[lang];
    } else {
      const isConsole = isQuestionInConsoleMode(q);
      const gen = generateBoilerplate(
        lang,
        q.function_name,
        q.return_type,
        q.parameters || [],
        isConsole,
      );
      starterCodeInput.value = gen;
      q.starter_code[lang] = gen;
    }
  }

  starterCodeInput.addEventListener("input", () => {
    saveCurrentStarterCode();
    scheduleAutoSave();
  });

  function setQuestionMode(mode) {
    if (activeIndex < 0 || !questions[activeIndex]) return;
    const q = questions[activeIndex];
    q.question_mode = mode;

    const isConsole = mode === "console";
    if (modeRadioConsole) modeRadioConsole.checked = isConsole;
    if (modeRadioFunction) modeRadioFunction.checked = !isConsole;
    if (modeOptConsole) modeOptConsole.classList.toggle("active", isConsole);
    if (modeOptFunction) modeOptFunction.classList.toggle("active", !isConsole);

    if (consoleModeNotice)
      consoleModeNotice.style.display = isConsole ? "flex" : "none";
    if (functionSignatureSection)
      functionSignatureSection.style.display = isConsole ? "none" : "block";

    if (isConsole) {
      if (Array.isArray(q.parameters) && q.parameters.length > 0) {
        q._cached_parameters = [...q.parameters];
      }
      q.function_name = "main";
      q.takes_input = false;
      q.parameters = [];
    } else {
      if (q.function_name === "main" || !q.function_name) {
        q.function_name = "solve";
      }
      q.takes_input = true;
      if (
        Array.isArray(q._cached_parameters) &&
        q._cached_parameters.length > 0
      ) {
        q.parameters = [...q._cached_parameters];
      } else if (!Array.isArray(q.parameters) || q.parameters.length === 0) {
        q.parameters = [{ name: "nums", type: "list[int]" }];
      }
    }

    renderParameters(q.parameters || []);
    updateSignaturePreview();
    autoUpdateStarterCode();
    renderTestCases(q.test_cases || []);
    scheduleAutoSave();
  }

  if (modeRadioConsole) {
    modeRadioConsole.addEventListener("change", () =>
      setQuestionMode("console"),
    );
  }
  if (modeRadioFunction) {
    modeRadioFunction.addEventListener("change", () =>
      setQuestionMode("function"),
    );
  }
  if (modeOptConsole) {
    modeOptConsole.addEventListener("click", () => setQuestionMode("console"));
  }
  if (modeOptFunction) {
    modeOptFunction.addEventListener("click", () =>
      setQuestionMode("function"),
    );
  }

  function applyPreset(presetKey) {
    if (activeIndex < 0 || !questions[activeIndex]) return;
    const preset = STARTER_PRESETS[presetKey];
    if (!preset) return;

    const q = questions[activeIndex];
    const hasCustomContent =
      (titleInput.value.trim() &&
        !titleInput.value.startsWith("Question") &&
        titleInput.value !== "New Question") ||
      markdownInput.value.trim().length > 10;

    if (hasCustomContent) {
      const ok = confirm(
        `Apply preset "${preset.title}"? This will replace your current question title, description, and test cases.`,
      );
      if (!ok) return;
    }

    q.question_mode = "function";

    titleInput.value = preset.title;
    q.title = preset.title;

    fnNameInput.value = preset.fnName;
    q.function_name = preset.fnName;

    if (fnRetTypeSelect) {
      fnRetTypeSelect.value = preset.retType;
    }
    q.return_type = preset.retType;
    q.takes_input = true;
    q.parameters = JSON.parse(JSON.stringify(preset.params));

    markdownInput.value = preset.description;
    q.description_markdown = preset.description;
    updateMarkdownPreview();

    q.test_cases = JSON.parse(JSON.stringify(preset.testCases));

    setQuestionMode("function");
    renderParameters(q.parameters);
    updateSignaturePreview();
    autoUpdateStarterCode();
    renderTestCases(q.test_cases);
    scheduleAutoSave();
  }

  document.querySelectorAll(".preset-chip").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      const chip = e.currentTarget;
      const key = chip.dataset.preset;
      applyPreset(key);
    });
  });

  function renderParameters(params) {
    if (!paramsContainer) return;
    paramsContainer.innerHTML = "";
    const list = Array.isArray(params) ? params : [];

    if (list.length === 0) {
      paramsContainer.innerHTML = `
        <p class="text-xs text-muted mb-1" style="font-style: italic;">
          No parameters defined. The function will be called with no arguments: <code>solve()</code>
        </p>
      `;
      return;
    }

    list.forEach((p, idx) => {
      const row = document.createElement("div");
      row.className = "param-table-row";
      const canon = toCanonicalType(p.type);

      let optionsHtml = "";
      FRIENDLY_TYPES.forEach((ft) => {
        const selected = ft.value === canon ? "selected" : "";
        optionsHtml += `<option value="${escapeHtml(ft.value)}" ${selected}>${escapeHtml(ft.label)}</option>`;
      });

      row.innerHTML = `
        <input type="text" class="form-input font-mono text-sm param-name" placeholder="name (e.g. nums)" value="${escapeHtml(p.name || "")}" autocomplete="off">
        <select class="form-select font-mono text-sm param-type">
          ${optionsHtml}
        </select>
        <button type="button" class="btn btn-outline btn-outline-danger btn-del-param" data-index="${idx}" title="Remove parameter" style="height: 2.5rem; width: 2.5rem; padding: 0; display: inline-flex; align-items: center; justify-content: center;">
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

    paramsContainer.querySelectorAll(".param-name").forEach((el) => {
      el.addEventListener("input", () => {
        syncParametersFromDOM();
        updateSignaturePreview();
        autoUpdateStarterCode();
        renderTestCases(questions[activeIndex].test_cases || []);
        scheduleAutoSave();
      });
    });

    paramsContainer.querySelectorAll(".param-type").forEach((el) => {
      el.addEventListener("change", () => {
        syncParametersFromDOM();
        updateSignaturePreview();
        autoUpdateStarterCode();
        renderTestCases(questions[activeIndex].test_cases || []);
        scheduleAutoSave();
      });
    });
  }

  function addParameter() {
    if (activeIndex < 0 || !questions[activeIndex]) return;
    const q = questions[activeIndex];
    if (!q.parameters) q.parameters = [];
    syncParametersFromDOM();

    const nextIdx = q.parameters.length + 1;
    q.parameters.push({ name: `arg${nextIdx}`, type: "int" });
    renderParameters(q.parameters);
    updateSignaturePreview();
    autoUpdateStarterCode();
    renderTestCases(q.test_cases || []);
    scheduleAutoSave();
  }

  function removeParameter(idx) {
    if (activeIndex < 0 || !questions[activeIndex]) return;
    const q = questions[activeIndex];
    syncParametersFromDOM();
    q.parameters.splice(idx, 1);
    renderParameters(q.parameters);
    updateSignaturePreview();
    autoUpdateStarterCode();
    renderTestCases(q.test_cases || []);
    scheduleAutoSave();
  }

  function syncParametersFromDOM() {
    if (activeIndex < 0 || !questions[activeIndex] || !paramsContainer) return;
    const q = questions[activeIndex];
    const oldParams = Array.isArray(q.parameters) ? q.parameters : [];
    const rows = paramsContainer.querySelectorAll(".param-table-row");
    const updated = [];
    const renameMap = {};

    rows.forEach((row, i) => {
      const nameEl = row.querySelector(".param-name");
      const typeEl = row.querySelector(".param-type");
      if (nameEl) {
        let rawName = nameEl.value.trim().replace(/\s+/g, "_");
        const rawType = typeEl ? typeEl.value : "int";
        if (!rawName) {
          rawName = `arg${i + 1}`;
        }
        const oldName = oldParams[i] ? oldParams[i].name : null;
        if (oldName && oldName !== rawName) {
          renameMap[oldName] = rawName;
        }
        updated.push({
          name: rawName,
          type: toCanonicalType(rawType),
        });
      }
    });

    if (Object.keys(renameMap).length > 0 && Array.isArray(q.test_cases)) {
      q.test_cases.forEach((tc) => {
        if (tc.input_params) {
          for (const [oldK, newK] of Object.entries(renameMap)) {
            if (tc.input_params[oldK] !== undefined) {
              tc.input_params[newK] = tc.input_params[oldK];
              delete tc.input_params[oldK];
            }
          }
        }
      });
    }

    q.parameters = updated;
  }

  if (addParamBtn) addParamBtn.addEventListener("click", addParameter);

  fnNameInput.addEventListener("input", () => {
    if (activeIndex < 0 || !questions[activeIndex]) return;
    questions[activeIndex].function_name = fnNameInput.value.trim();
    updateSignaturePreview();
    autoUpdateStarterCode();
    scheduleAutoSave();
  });

  if (fnRetTypeSelect) {
    fnRetTypeSelect.addEventListener("change", () => {
      if (activeIndex < 0 || !questions[activeIndex]) return;
      questions[activeIndex].return_type = toCanonicalType(
        fnRetTypeSelect.value,
      );
      updateSignaturePreview();
      autoUpdateStarterCode();
      scheduleAutoSave();
    });
  }

  function scheduleAutoSave() {
    if (activeIndex < 0) return;
    if (saveStatusEl) {
      saveStatusEl.textContent = "Unsaved changes...";
    }
    clearTimeout(autoSaveTimer);
    autoSaveTimer = setTimeout(() => {
      saveActiveQuestion(true).catch(() => {});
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
    const currentQ = questions[activeIndex];
    currentQ.title = title;
    currentQ.description_markdown = markdownInput.value;
    if (!title) {
      unsaved.add(currentQ);
      if (saveStatusEl)
        saveStatusEl.textContent = "Enter question title to auto-save";
      return Promise.reject(new Error("Enter a question title before starting."));
    }

    const isConsole = isQuestionInConsoleMode(currentQ);
    if (isConsole) {
      currentQ.function_name = "main";
      currentQ.return_type = "void";
      currentQ.takes_input = false;
      currentQ.parameters = [];
    } else {
      currentQ.function_name = fnNameInput.value.trim() || "solve";
      currentQ.return_type = toCanonicalType(
        fnRetTypeSelect ? fnRetTypeSelect.value : currentQ.return_type,
      );
      const hasParams = (currentQ.parameters || []).length > 0;
      currentQ.takes_input = hasParams;
    }

    if (saveStatusEl) {
      saveStatusEl.innerHTML =
        '<span class="m3-loading-indicator" style="--m3-loader-size:14px;" aria-hidden="true"><svg viewBox="0 0 100 100"><path d="M50,6 C57,6 60,14 67,16 C74,18 81,13 86,18 C91,23 86,30 88,37 C90,44 96,47 96,54 C96,61 88,64 86,71 C84,78 89,85 84,90 C79,95 72,90 65,92 C58,94 55,98 48,98 C41,98 38,91 31,89 C24,87 17,92 12,87 C7,82 12,75 10,68 C8,61 4,58 4,50 C4,42 10,39 12,32 C14,25 9,18 14,13 C19,8 26,13 33,11 C40,9 43,6 50,6 Z"/></svg></span><span>Saving...</span>';
    }

    const snapshot = structuredClone(currentQ);
    unsaved.add(currentQ);
    const save = saveQueue.catch(() => {}).then(() => fetch(data.saveUrl, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-CSRFToken": data.csrfToken,
      },
      body: JSON.stringify({
        id: currentQ.id || null,
        client_key: currentQ.client_key,
        revision: currentQ.revision || null,
        title: snapshot.title,
        description_markdown: snapshot.description_markdown,
        function_name: snapshot.function_name,
        return_type: snapshot.return_type,
        takes_input: snapshot.takes_input,
        parameters: snapshot.parameters || [],
        starter_code: snapshot.starter_code || {},
        test_cases: snapshot.test_cases || [],
      }),
    })
      .then((res) => res.json())
      .then((result) => {
        if (result.status === "ok" && result.question) {
          currentQ.id = result.question.id;
          currentQ.revision = result.question.revision;
          if (currentQ.title === snapshot.title &&
              currentQ.description_markdown === snapshot.description_markdown) {
            unsaved.delete(currentQ);
          }
          if (saveStatusEl && questions[activeIndex] === currentQ) {
            const timeStr = new Date().toLocaleTimeString([], {
              hour: "2-digit",
              minute: "2-digit",
              second: "2-digit",
            });
            saveStatusEl.innerHTML = `<i class="fa-solid fa-check text-success"></i><span>Saved at ${timeStr}</span>`;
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
        if (saveStatusEl) saveStatusEl.textContent = "Save failed. Retry to keep editing.";
        throw err;
      }));
    saveQueue = save;
    return save;
  }

  function updateSidebarQuestionTitles() {
    const items = questionsListEl.querySelectorAll(".question-item");
    if (items[activeIndex] && questions[activeIndex]) {
      const q = questions[activeIndex];
      const span = items[activeIndex].querySelector("span");
      if (span) span.textContent = q.title || "Untitled";
      const meta = items[activeIndex].querySelector(".text-xs");
      if (meta)
        meta.textContent = `${(q.test_cases || []).length} test case(s)`;
    }
  }

  function renderQuestionList() {
    questionCountEl.textContent = questions.length;
    questionsListEl.innerHTML = "";

    if (questions.length === 0) {
      questionsListEl.innerHTML =
        "<p class='text-xs text-muted'>No questions yet. Click '+ Add'.</p>";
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

  function showEmptyIndicator() {
    if (!editorIndicator) return;
    editorIndicator.classList.remove("shake");
    void editorIndicator.offsetWidth;
    editorIndicator.classList.add("visible", "shake");

    if (addQuestionBtn) {
      addQuestionBtn.classList.remove("btn-pulse");
      void addQuestionBtn.offsetWidth;
      addQuestionBtn.classList.add("btn-pulse");
    }

    clearTimeout(emptyIndicatorTimer);
    emptyIndicatorTimer = setTimeout(() => {
      editorIndicator.classList.remove("visible", "shake");
      if (addQuestionBtn) addQuestionBtn.classList.remove("btn-pulse");
    }, 2500);
  }

  function setEditorEmptyState(isEmpty) {
    titleInput.disabled = isEmpty;
    markdownInput.disabled = isEmpty;
    fnNameInput.disabled = isEmpty;
    if (fnRetTypeSelect) fnRetTypeSelect.disabled = isEmpty;
    if (starterCodeInput) starterCodeInput.disabled = isEmpty;
    if (modeRadioConsole) modeRadioConsole.disabled = isEmpty;
    if (modeRadioFunction) modeRadioFunction.disabled = isEmpty;
    if (addParamBtn) addParamBtn.disabled = isEmpty;
    if (tabBtnWrite) tabBtnWrite.disabled = isEmpty;
    if (tabBtnPreview) tabBtnPreview.disabled = isEmpty;
    deleteQuestionBtn.disabled = isEmpty;
    addTestcaseBtn.disabled = isEmpty;

    if (editorOverlay) {
      editorOverlay.style.display = isEmpty ? "block" : "none";
    }
    if (editorCard) {
      editorCard.classList.toggle("is-empty", isEmpty);
    }
    if (!isEmpty) {
      clearTimeout(emptyIndicatorTimer);
      if (editorIndicator) {
        editorIndicator.classList.remove("visible", "shake");
      }
      if (addQuestionBtn) {
        addQuestionBtn.classList.remove("btn-pulse");
      }
    }
  }

  function clearEditor() {
    activeIndex = -1;
    editorHeadingEl.textContent = "Question Editor";
    titleInput.value = "";
    fnNameInput.value = "solve";
    if (fnRetTypeSelect) fnRetTypeSelect.value = "int";
    if (paramsContainer) paramsContainer.innerHTML = "";
    starterCodeInput.value = "";
    markdownInput.value = "";
    updateMarkdownPreview();
    testcasesContainer.innerHTML =
      "<p class='text-sm text-muted'>Add a question first.</p>";
    deleteQuestionBtn.disabled = true;
    addTestcaseBtn.disabled = true;
    if (saveStatusEl) saveStatusEl.textContent = "";
    setEditorEmptyState(true);
  }

  function selectQuestion(idx) {
    if (idx === activeIndex) return;
    if (activeIndex >= 0) {
      saveActiveQuestion(true).catch(() => {});
    }
    activeIndex = idx;
    window.switchMarkdownTab("write");
    renderQuestionList();
  }

  function loadQuestionIntoEditor(q) {
    setEditorEmptyState(false);
    deleteQuestionBtn.disabled = false;
    addTestcaseBtn.disabled = false;

    editorHeadingEl.textContent = `Question ${activeIndex + 1}`;
    titleInput.value = q.title || "";
    markdownInput.value = q.description_markdown || "";
    updateMarkdownPreview();

    const isConsole = isQuestionInConsoleMode(q);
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
      fnRetTypeSelect.value = toCanonicalType(q.return_type || "int");
    }

    renderParameters(q.parameters || []);
    updateSignaturePreview();

    renderStarterLangTabs();
    loadStarterCodeForLang(activeStarterLang);

    renderTestCases(q.test_cases || []);
    if (saveStatusEl) saveStatusEl.textContent = "";
  }

  function renderTestCases(testCases) {
    if (!testcasesContainer) return;
    testcasesContainer.innerHTML = "";
    const currentQ = activeIndex >= 0 ? questions[activeIndex] : null;
    const isConsole = isQuestionInConsoleMode(currentQ);
    const params =
      currentQ && Array.isArray(currentQ.parameters) ? currentQ.parameters : [];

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
      if (isConsole || params.length === 0) {
        inputFieldsHtml = `
          <div class="form-group mb-2">
            <label class="form-label text-xs font-mono font-semibold">Standard Input (stdin)</label>
            <textarea class="form-textarea font-mono tc-input" rows="3" placeholder="e.g. 5\n1 2 3 4 5 (leave blank if program requires no input)">${escapeHtml(tc.input_data || "")}</textarea>
          </div>
        `;
      } else {
        inputFieldsHtml = `<div class="mb-2"><label class="form-label text-xs font-semibold mb-1">Function Arguments:</label>`;
        params.forEach((p, i) => {
          const paramName = (p.name || "").trim() || `arg${i + 1}`;
          const val =
            tc.input_params && tc.input_params[paramName] !== undefined
              ? tc.input_params[paramName]
              : "";
          const isArr =
            (p.type || "").includes("list") ||
            (p.type || "").includes("*") ||
            (p.type || "").includes("[]");
          const placeholder = isArr
            ? "e.g. [2, 7, 11, 15] or 2, 7, 11, 15"
            : 'e.g. 9 or "hello"';
          inputFieldsHtml += `
            <div class="tc-param-grid">
              <span class="badge font-mono text-xs" style="justify-content: flex-start;">${escapeHtml(paramName)} =</span>
              <input type="text" class="form-input font-mono text-sm tc-param-val" data-param="${escapeHtml(paramName)}" data-is-arr="${isArr ? "1" : "0"}" placeholder="${placeholder}" value="${escapeHtml(val)}">
            </div>
          `;
        });
        inputFieldsHtml += `</div>`;
      }

      const outLabel = isConsole
        ? "Expected Output (stdout)"
        : "Expected Return Value";
      const outPlaceholder = isConsole
        ? "e.g. 15 or Hello World"
        : "e.g. [0, 1] or 15 or true";

      card.innerHTML = `
        <div class="flex items-center justify-between mb-2">
          <strong>Case #${idx + 1}</strong>
          <button type="button" class="btn btn-xs btn-outline btn-outline-danger btn-del-case" data-index="${idx}" title="Remove test case">
            <i class="fa-solid fa-trash"></i>
          </button>
        </div>
        ${inputFieldsHtml}
        <div class="form-group mb-2">
          <label class="form-label text-xs font-mono font-semibold">${outLabel} <span class="text-danger">*</span></label>
          <textarea class="form-textarea font-mono tc-output" rows="2" placeholder="${outPlaceholder}">${escapeHtml(tc.expected_output || "")}</textarea>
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
      el.addEventListener("blur", () => {
        if (el.dataset.isArr === "1") {
          const norm = normalizeArrayInput(el.value);
          if (norm !== el.value) {
            el.value = norm;
            syncCurrentTestCasesFromDOM();
            scheduleAutoSave();
          }
        }
      });
      el.addEventListener("input", scheduleAutoSave);
    });

    testcasesContainer.querySelectorAll(".tc-output").forEach((el) => {
      el.addEventListener("blur", () => {
        const norm = normalizeExpectedOutput(el.value);
        if (norm !== el.value) {
          el.value = norm;
          syncCurrentTestCasesFromDOM();
          scheduleAutoSave();
        }
      });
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

  titleInput.addEventListener("input", scheduleAutoSave);
  markdownInput.addEventListener("input", () => {
    updateMarkdownPreview();
    scheduleAutoSave();
  });

  addQuestionBtn.addEventListener("click", () => {
    const currentMode = "console";
    const newQ = {
      id: null,
      client_key: crypto.randomUUID?.(),
      title: "New Question",
      description_markdown: "",
      function_name: currentMode === "console" ? "main" : "solve",
      return_type: currentMode === "console" ? "void" : "int",
      takes_input: currentMode !== "console",
      parameters:
        currentMode === "console" ? [] : [{ name: "nums", type: "list[int]" }],
      starter_code: {},
      test_cases: [
        {
          input_params: {},
          input_data: "",
          expected_output: "",
          is_hidden: false,
        },
      ],
      question_mode: currentMode,
    };
    questions.push(newQ);
    selectQuestion(questions.length - 1);
    titleInput.focus();
    titleInput.select();
  });

  addTestcaseBtn.addEventListener("click", addTestCase);

  deleteQuestionBtn.addEventListener("click", async () => {
    if (activeIndex < 0) return;
    const q = questions[activeIndex];
    if (!confirm(`Delete "${q.title || "this question"}"?`)) return;

    clearTimeout(autoSaveTimer);

    try { await saveQueue; } catch (_) {}
    const index = questions.indexOf(q);
    if (index < 0) return;
    if (!q.id) {
      unsaved.delete(q);
      questions.splice(index, 1);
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
          unsaved.delete(q);
          questions.splice(questions.indexOf(q), 1);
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

  if (publishForm) {
    publishForm.addEventListener("submit", async (e) => {
      e.preventDefault();

      const errors = document.getElementById("publish-errors");
      if (errors) errors.replaceChildren();
      try {
        await saveActiveQuestion(true);
        await saveQueue;
        if (unsaved.size) throw new Error("Retry the failed question saves before starting.");
        const issues = questions.flatMap((q, index) => {
          const prefix = `Question ${index + 1}`;
          const problems = [];
          if (!q.id || !q.title.trim() || q.title === "New Question") {
            problems.push(`${prefix} needs a title.`);
          }
          if (!q.description_markdown.trim()) problems.push(`${prefix} needs a prompt.`);
          if (!q.test_cases.some((item) => !item.is_hidden && item.expected_output.trim())) {
            problems.push(`${prefix} needs a sample with expected output.`);
          }
          return problems;
        });
        if (!questions.length) issues.push("Add a question before starting.");
        if (issues.length) {
          if (errors) {
            for (const issue of issues) {
              const item = document.createElement("li");
              item.textContent = issue;
              errors.append(item);
            }
            errors.focus();
          } else {
            alert(issues.join("\n"));
          }
          return;
        }

        const confirmed = confirm(
          "Publish and start this exam now? Students will immediately be able to join and code.",
        );
        if (!confirmed) return;

        HTMLFormElement.prototype.submit.call(publishForm);
      } catch (error) {
        if (errors) {
          const item = document.createElement("li");
          item.textContent = error.message;
          errors.append(item);
          errors.focus();
        } else {
          alert(error.message);
        }
      }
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

  if (editorOverlay) {
    editorOverlay.addEventListener("click", () => {
      showEmptyIndicator();
    });
  }

  if (editorCard) {
    editorCard.addEventListener("click", () => {
      if (questions.length === 0 || activeIndex < 0) {
        showEmptyIndicator();
      }
    });
  }

  if (questions.length === 0) {
    addQuestionBtn.click();
  } else {
    renderQuestionList();
  }
})();
