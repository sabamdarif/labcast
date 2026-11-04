// SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
// Exam question authoring with debounced auto-save, markdown preview, and test case management.

/* global marked, EXAM_DATA */

(function initExamBuilder() {
  const data = window.EXAM_DATA;
  if (!data) return;

  let questions = Array.isArray(data.questions) ? [...data.questions] : [];
  let activeIndex = questions.length > 0 ? 0 : -1;
  let autoSaveTimer = null;

  const questionsListEl = document.getElementById("questions-list");
  const questionCountEl = document.getElementById("question-count");
  const addQuestionBtn = document.getElementById("btn-add-question");

  const editorHeadingEl = document.getElementById("editor-heading");
  const titleInput = document.getElementById("question-title-input");
  const markdownInput = document.getElementById("question-markdown-input");
  const writePane = document.getElementById("markdown-write-pane");
  const previewPane = document.getElementById("markdown-preview-pane");
  const tabBtnWrite = document.getElementById("tab-btn-write");
  const tabBtnPreview = document.getElementById("tab-btn-preview");

  const testcasesContainer = document.getElementById("testcases-container");
  const addTestcaseBtn = document.getElementById("btn-add-testcase");
  const deleteQuestionBtn = document.getElementById("btn-delete-question");
  const saveStatusEl = document.getElementById("save-status");
  const publishForm = document.getElementById("publish-exam-form");

  // ---------------------------------------------------------------------------
  // Markdown Preview Tab
  // ---------------------------------------------------------------------------
  window.switchMarkdownTab = function (mode) {
    if (mode === "preview") {
      tabBtnWrite.classList.remove("active");
      tabBtnPreview.classList.add("active");
      writePane.style.display = "none";
      previewPane.style.display = "block";
      const raw = markdownInput.value.trim();
      if (raw) {
        previewPane.innerHTML = typeof marked.parse === "function" ? marked.parse(raw) : raw;
      } else {
        previewPane.innerHTML = "<p class='text-muted'>Nothing to preview.</p>";
      }
    } else {
      tabBtnPreview.classList.remove("active");
      tabBtnWrite.classList.add("active");
      previewPane.style.display = "none";
      writePane.style.display = "block";
      markdownInput.focus();
    }
  };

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

    syncCurrentTestCasesFromDOM();

    const title = titleInput.value.trim();
    if (!title) {
      if (saveStatusEl) saveStatusEl.textContent = "Enter question title to auto-save";
      return Promise.resolve(null);
    }

    const currentQ = questions[activeIndex];
    currentQ.title = title;
    currentQ.description_markdown = markdownInput.value;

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
    markdownInput.value = "";
    previewPane.innerHTML = "";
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

    renderTestCases(q.test_cases || []);
    if (saveStatusEl) saveStatusEl.textContent = "";
  }

  // ---------------------------------------------------------------------------
  // Test Cases Rendering
  // ---------------------------------------------------------------------------
  function renderTestCases(testCases) {
    testcasesContainer.innerHTML = "";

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
      card.innerHTML = `
        <div class="flex items-center justify-between mb-1">
          <strong>Case #${idx + 1}</strong>
          <button type="button" class="btn btn-xs btn-outline btn-outline-danger btn-del-case" data-index="${idx}" title="Remove test case">
            <i class="fa-solid fa-trash"></i>
          </button>
        </div>
        <div class="form-group mb-1">
          <label class="form-label text-xs">Standard Input (stdin)</label>
          <textarea class="form-textarea font-mono tc-input" rows="2" placeholder="Leave blank if no input required">${escapeHtml(tc.input_data || "")}</textarea>
        </div>
        <div class="form-group mb-1">
          <label class="form-label text-xs">Expected Output (stdout) <span class="text-danger">*</span></label>
          <textarea class="form-textarea font-mono tc-output" rows="2" placeholder="Expected program output">${escapeHtml(tc.expected_output || "")}</textarea>
        </div>
        <label class="checkbox-label text-xs">
          <input type="checkbox" class="tc-hidden form-checkbox" ${tc.is_hidden ? "checked" : ""}>
          <span>Hidden test case (do not reveal expected output to students)</span>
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

    // Attach auto-save listeners to test case inputs
    testcasesContainer.querySelectorAll(".tc-input, .tc-output").forEach((el) => {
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
    if (activeIndex < 0) return;
    const cards = testcasesContainer.querySelectorAll(".testcase-card");
    const updated = [];
    cards.forEach((card) => {
      const inputEl = card.querySelector(".tc-input");
      const outputEl = card.querySelector(".tc-output");
      const hiddenEl = card.querySelector(".tc-hidden");
      if (outputEl) {
        updated.push({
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
  markdownInput.addEventListener("input", scheduleAutoSave);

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
      test_cases: [
        {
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
      const confirmed = confirm(
        "Publish and start this exam now? Students will be able to join once started."
      );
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
