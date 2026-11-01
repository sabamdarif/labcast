// SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
// Student exam workspace: question navigation, monaco editor, local test runner.

/* global require, monaco, marked, STUDENT_EXAM_DATA */

(function initStudentWorkspace() {
  const data = window.STUDENT_EXAM_DATA;
  if (!data) return;

  const questions = Array.isArray(data.questions) ? data.questions : [];
  let activeQIndex = 0;

  const pillsContainer = document.getElementById("question-pills-container");
  const progressTextEl = document.getElementById("exam-progress-text");
  const paneTitleEl = document.getElementById("pane-question-title");
  const paneStatusEl = document.getElementById("pane-question-status");
  const markdownViewEl = document.getElementById("question-markdown-view");
  const sampleCasesEl = document.getElementById("sample-cases-container");
  const langSelect = document.getElementById("code-language");
  const runCodeBtn = document.getElementById("btn-run-code");
  const runTestcasesBtn = document.getElementById("btn-test-cases");
  const resetCodeBtn = document.getElementById("btn-reset-code");
  const runStatus = document.getElementById("run-status");
  const consoleOutput = document.getElementById("console-output");
  const clearConsoleBtn = document.getElementById("btn-clear-console");
  const testResultsList = document.getElementById("test-results-list");
  const testSummaryEl = document.getElementById("test-cases-summary");

  const tabResultsBtn = document.getElementById("tab-btn-test-results");
  const tabRawBtn = document.getElementById("tab-btn-raw-console");
  const drawerResults = document.getElementById("drawer-tab-results");
  const drawerRaw = document.getElementById("console-output");

  let monacoInstance = null;
  let codeWorker = null;
  let activeExecutionId = 0;

  const STARTER_CODE = {
    python: `# Python 3 Solution\nimport sys\n\ndef solve():\n    # Read input from standard input\n    # lines = sys.stdin.read().splitlines()\n    pass\n\nif __name__ == '__main__':\n    solve()\n`,
    c: `#include <stdio.h>\n\nint main() {\n    // Write your solution here\n    return 0;\n}\n`,
    cpp: `#include <iostream>\nusing namespace std;\n\nint main() {\n    // Write your solution here\n    return 0;\n}\n`,
    java: `import java.util.Scanner;\n\npublic class Main {\n    public static void main(String[] args) {\n        // Write your solution here\n    }\n}\n`,
  };

  // ---------------------------------------------------------------------------
  // Local storage helpers per exam and question
  // ---------------------------------------------------------------------------
  function getStorageKey(qId, lang) {
    return `exam_${data.examCode}_q${qId}_${lang}`;
  }

  function getSavedCode(qId, lang, fallbackSubmitted) {
    if (fallbackSubmitted) return fallbackSubmitted;
    return localStorage.getItem(getStorageKey(qId, lang)) || STARTER_CODE[lang] || "";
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
    const theme = document.documentElement.getAttribute("data-theme") || "light";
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
      const initialLang = activeQ.submitted_language || langSelect.value || "python";
      langSelect.value = initialLang;
      const initialCode = getSavedCode(activeQ.id, initialLang, activeQ.submitted_code);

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
      });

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

      // Keyboard shortcut Ctrl+Enter to run test cases
      monacoInstance.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.Enter, function () {
        runTestcasesBtn.click();
      });
    });
  }

  langSelect.addEventListener("change", function () {
    if (!monacoInstance || !questions[activeQIndex]) return;
    const newLang = langSelect.value;
    const model = monacoInstance.getModel();
    if (model) {
      monaco.editor.setModelLanguage(model, getMonacoLang(newLang));
      const code = getSavedCode(questions[activeQIndex].id, newLang);
      monacoInstance.setValue(code);
    }
  });

  resetCodeBtn.addEventListener("click", function () {
    if (!monacoInstance) return;
    const currentLang = langSelect.value;
    if (confirm(`Reset code for Question ${activeQIndex + 1} to default template?`)) {
      const defaultCode = STARTER_CODE[currentLang] || "";
      monacoInstance.setValue(defaultCode);
    }
  });

  // ---------------------------------------------------------------------------
  // Worker runner lifecycle
  // ---------------------------------------------------------------------------
  function getCodeWorker() {
    if (!codeWorker) {
      codeWorker = new Worker("/static/js/workers/code_runner.js");
    }
    return codeWorker;
  }

  function executeCodeOnce(language, code, stdinText, onStdout, onStderr, onDone) {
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
    worker.postMessage({ id, language, code, stdin: stdinText || "" });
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
      pill.className = "q-pill" + (idx === activeQIndex ? " active" : "") + (q.passed ? " passed" : "");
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

    // Save previous code
    if (monacoInstance && questions[activeQIndex]) {
      const prevLang = langSelect.value;
      saveCode(questions[activeQIndex].id, prevLang, monacoInstance.getValue());
    }

    activeQIndex = idx;
    renderNavigationPills();
    loadActiveQuestionDetails();
  }

  function loadActiveQuestionDetails() {
    const q = questions[activeQIndex];
    if (!q) return;

    paneTitleEl.innerHTML = `<i class="fa-solid fa-file-lines"></i> Q${activeQIndex + 1}: ${escapeHtml(q.title)}`;
    if (q.passed) {
      paneStatusEl.innerHTML = '<span class="badge badge-success"><i class="fa-solid fa-check"></i> Solved</span>';
    } else {
      paneStatusEl.innerHTML = '<span class="badge badge-pending">Not solved</span>';
    }

    // Markdown problem statement
    const rawMarkdown = q.description_markdown || "No problem statement provided.";
    markdownViewEl.innerHTML = typeof marked.parse === "function" ? marked.parse(rawMarkdown) : rawMarkdown;

    // Sample test cases
    sampleCasesEl.innerHTML = "";
    const visibleCases = (q.test_cases || []).filter((tc) => !tc.is_hidden);
    if (visibleCases.length === 0) {
      sampleCasesEl.innerHTML = "<p class='text-xs text-muted'>No public sample cases.</p>";
    } else {
      visibleCases.forEach((tc, cIdx) => {
        const item = document.createElement("div");
        item.className = "testcase-result-card mb-1";
        item.innerHTML = `
          <div class="flex items-center justify-between mb-1">
            <strong>Sample Case #${cIdx + 1}</strong>
          </div>
          ${tc.input_data ? `<div class="text-xs text-muted">Input:</div><pre style="margin: 0.25rem 0; padding: 0.4rem; background: var(--surface-dim); border-radius: var(--radius-sm); font-size: 0.8rem;">${escapeHtml(tc.input_data)}</pre>` : ""}
          <div class="text-xs text-muted">Expected Output:</div>
          <pre style="margin: 0.25rem 0; padding: 0.4rem; background: var(--surface-dim); border-radius: var(--radius-sm); font-size: 0.8rem;">${escapeHtml(tc.expected_output)}</pre>
        `;
        sampleCasesEl.appendChild(item);
      });
    }

    // Load code into Monaco
    if (monacoInstance) {
      const preferredLang = q.submitted_language || langSelect.value;
      langSelect.value = preferredLang;
      const code = getSavedCode(q.id, preferredLang, q.submitted_code);
      monacoInstance.setValue(code);
      const model = monacoInstance.getModel();
      if (model) monaco.editor.setModelLanguage(model, getMonacoLang(preferredLang));
    }
  }

  // ---------------------------------------------------------------------------
  // Console & Results Tabs
  // ---------------------------------------------------------------------------
  window.switchConsoleTab = function (tab) {
    if (tab === "results") {
      tabResultsBtn.classList.add("active");
      tabRawBtn.classList.remove("active");
      drawerResults.style.display = "block";
      drawerRaw.style.display = "none";
    } else {
      tabRawBtn.classList.add("active");
      tabResultsBtn.classList.remove("active");
      drawerRaw.style.display = "block";
      drawerResults.style.display = "none";
    }
  };

  clearConsoleBtn.addEventListener("click", function () {
    consoleOutput.textContent = "";
    testResultsList.innerHTML = "";
    testSummaryEl.innerHTML = "Console cleared.";
  });

  // ---------------------------------------------------------------------------
  // Run Code (Quick Execution)
  // ---------------------------------------------------------------------------
  runCodeBtn.addEventListener("click", function () {
    if (!monacoInstance) return;
    const code = monacoInstance.getValue();
    const lang = langSelect.value;

    window.switchConsoleTab("raw");
    consoleOutput.textContent = "Running code...\n";
    runStatus.textContent = "Running...";

    executeCodeOnce(
      lang,
      code,
      "",
      function (text) { consoleOutput.textContent += text; },
      function (err) { consoleOutput.textContent += err; },
      function (done) {
        runStatus.textContent = `Finished in ${done.durationMs}ms`;
      }
    );
  });

  // ---------------------------------------------------------------------------
  // Run Test Cases (Sequential Evaluation)
  // ---------------------------------------------------------------------------
  runTestcasesBtn.addEventListener("click", function () {
    if (!monacoInstance || !questions[activeQIndex]) return;

    const q = questions[activeQIndex];
    const testCases = q.test_cases || [];
    if (testCases.length === 0) {
      alert("This question has no test cases configured.");
      return;
    }

    const code = monacoInstance.getValue();
    const lang = langSelect.value;

    window.switchConsoleTab("results");
    runStatus.textContent = "Evaluating test cases...";
    testResultsList.innerHTML = "";
    testSummaryEl.innerHTML = `<i class="fa-solid fa-spinner fa-spin"></i> Running ${testCases.length} test case(s)...`;

    let passedCount = 0;
    const testResults = [];
    let currentIdx = 0;

    function runNextTestCase() {
      if (currentIdx >= testCases.length) {
        // Evaluation finished
        const allPassed = passedCount === testCases.length;
        if (allPassed) {
          testSummaryEl.innerHTML = `<span class="badge badge-success"><i class="fa-solid fa-check"></i> Passed All ${testCases.length} Test Cases!</span> Question solved and saved.`;
          q.passed = true;
          q.submitted_code = code;
          q.submitted_language = lang;
          renderNavigationPills();
          paneStatusEl.innerHTML = '<span class="badge badge-success"><i class="fa-solid fa-check"></i> Solved</span>';
        } else {
          testSummaryEl.innerHTML = `<span class="badge badge-pending">Passed ${passedCount} / ${testCases.length} test cases</span>. Fix failed cases to submit.`;
        }
        runStatus.textContent = allPassed ? "All cases passed!" : "Some cases failed";

        // Send submission to backend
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

        return;
      }

      const tc = testCases[currentIdx];
      let stdoutBuffer = "";
      let stderrBuffer = "";

      executeCodeOnce(
        lang,
        code,
        tc.input_data || "",
        function (out) { stdoutBuffer += out; },
        function (err) { stderrBuffer += err; },
        function (_) {
          const expectedClean = (tc.expected_output || "").replace(/\r\n/g, "\n").trim();
          const actualClean = stdoutBuffer.replace(/\r\n/g, "\n").trim();
          const isMatch = actualClean === expectedClean;

          if (isMatch) passedCount++;

          const caseResult = {
            order: tc.order,
            is_hidden: tc.is_hidden,
            passed: isMatch,
            actual_output: actualClean,
            error: stderrBuffer,
          };
          testResults.push(caseResult);

          // Render card
          const card = document.createElement("div");
          card.className = "testcase-result-card " + (isMatch ? "passed" : "failed");
          const caseLabel = tc.is_hidden ? `Case #${currentIdx + 1} (Hidden Evaluation)` : `Case #${currentIdx + 1}`;
          card.innerHTML = `
            <div class="flex items-center justify-between mb-1">
              <strong>${caseLabel}</strong>
              <span class="badge badge-${isMatch ? "success" : "ended"}">${isMatch ? "Passed" : "Failed"}</span>
            </div>
            ${!tc.is_hidden && tc.input_data ? `<div class="text-xs text-muted">Input:</div><pre style="margin: 0.2rem 0; font-size: 0.75rem;">${escapeHtml(tc.input_data)}</pre>` : ""}
            ${!tc.is_hidden ? `<div class="text-xs text-muted">Expected Output:</div><pre style="margin: 0.2rem 0; font-size: 0.75rem;">${escapeHtml(tc.expected_output)}</pre>` : ""}
            <div class="text-xs text-muted">Your Output:</div>
            <pre style="margin: 0.2rem 0; font-size: 0.75rem; color: ${isMatch ? "var(--success-foreground)" : "var(--error)"};">${escapeHtml(actualClean || "(No output)")}</pre>
            ${stderrBuffer ? `<div class="text-xs text-danger mt-1">Errors:<pre style="color: var(--error);">${escapeHtml(stderrBuffer)}</pre></div>` : ""}
          `;
          testResultsList.appendChild(card);

          currentIdx++;
          runNextTestCase();
        }
      );
    }

    runNextTestCase();
  });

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
            All test cases must pass before you can submit this exam.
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

  document.getElementById("finish-exam-modal").addEventListener("click", function (e) {
    if (e.target === this) closeFinishExamModal();
  });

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

  const savedSplit = parseFloat(localStorage.getItem("labcast_exam_split") || "0.45");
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
    gutter.addEventListener("touchstart", (e) => {
      if (e.touches.length === 1) startColDrag(e.touches[0]);
    }, { passive: false });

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

  window.addEventListener("touchmove", (e) => {
    if (isDraggingCol && workspace && e.touches.length === 1) {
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
    const paneHeight = rightPane.clientHeight || rightPane.getBoundingClientRect().height;
    const minHeight = 36;
    const maxHeight = Math.max(minHeight + 60, paneHeight - 100);
    const clamped = Math.max(minHeight, Math.min(maxHeight, Math.round(height)));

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

  const savedConsoleHeight = parseFloat(localStorage.getItem("labcast_exam_console_height") || String(DEFAULT_CONSOLE_HEIGHT));
  if (!isNaN(savedConsoleHeight)) {
    setConsoleHeight(savedConsoleHeight);
  }

  function startRowDrag(clientY, target) {
    if (target && target.closest("button")) return;
    isDraggingRow = true;
    startRowY = clientY;
    startConsoleHeight = consoleDrawer.getBoundingClientRect().height;
    startRightPaneHeight = rightPane.clientHeight || rightPane.getBoundingClientRect().height;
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
      if (curHeight <= 45) {
        setConsoleHeight(DEFAULT_CONSOLE_HEIGHT);
      } else {
        setConsoleHeight(36);
      }
    });
  }

  window.addEventListener("mousemove", (e) => {
    if (isDraggingRow) {
      const deltaY = startRowY - e.clientY;
      const minHeight = 36;
      const maxHeight = Math.max(minHeight + 60, startRightPaneHeight - 100);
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
      const minHeight = 36;
      const maxHeight = Math.max(minHeight + 60, startRightPaneHeight - 100);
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
      updateMonacoLayout();
    }
  }

  window.addEventListener("mouseup", endRowDrag);
  window.addEventListener("touchend", endRowDrag);

  window.addEventListener("resize", () => {
    if (window.innerWidth >= 900) {
      const currentSplit = parseFloat(localStorage.getItem("labcast_exam_split") || "0.45");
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

  // Initial startup
  renderNavigationPills();
  loadActiveQuestionDetails();
  setupMonaco();
})();
