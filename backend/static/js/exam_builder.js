// SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
// Exam question authoring, markdown preview, and test case management.

/* global marked, EXAM_DATA */

(function initExamBuilder() {
  const data = window.EXAM_DATA;
  if (!data) return;

  let questions = Array.isArray(data.questions) ? [...data.questions] : [];
  let activeIndex = questions.length > 0 ? 0 : -1;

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
  const saveQuestionBtn = document.getElementById("btn-save-question");
  const deleteQuestionBtn = document.getElementById("btn-delete-question");
  const saveStatusEl = document.getElementById("save-status");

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
    saveQuestionBtn.disabled = true;
    deleteQuestionBtn.disabled = true;
    addTestcaseBtn.disabled = true;
  }

  function selectQuestion(idx) {
    activeIndex = idx;
    window.switchMarkdownTab("write");
    renderQuestionList();
  }

  function loadQuestionIntoEditor(q) {
    saveQuestionBtn.disabled = false;
    deleteQuestionBtn.disabled = false;
    addTestcaseBtn.disabled = false;

    editorHeadingEl.textContent = `Question ${activeIndex + 1}`;
    titleInput.value = q.title || "";
    markdownInput.value = q.description_markdown || "";

    renderTestCases(q.test_cases || []);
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
  }

  function removeTestCase(idx) {
    if (activeIndex < 0) return;
    syncCurrentTestCasesFromDOM();
    questions[activeIndex].test_cases.splice(idx, 1);
    renderTestCases(questions[activeIndex].test_cases);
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
  // Question Actions (Add, Save, Delete)
  // ---------------------------------------------------------------------------
  addQuestionBtn.addEventListener("click", () => {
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
  });

  addTestcaseBtn.addEventListener("click", addTestCase);

  saveQuestionBtn.addEventListener("click", () => {
    if (activeIndex < 0) return;
    saveActiveQuestion();
  });

  deleteQuestionBtn.addEventListener("click", () => {
    if (activeIndex < 0) return;
    const q = questions[activeIndex];
    if (!confirm(`Delete "${q.title || "this question"}"?`)) return;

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

  function saveActiveQuestion() {
    if (activeIndex < 0) return;
    syncCurrentTestCasesFromDOM();

    const title = titleInput.value.trim();
    if (!title) {
      alert("Please enter a question title.");
      titleInput.focus();
      return;
    }

    const currentQ = questions[activeIndex];
    currentQ.title = title;
    currentQ.description_markdown = markdownInput.value;

    saveStatusEl.textContent = "Saving...";

    fetch(data.saveUrl, {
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
          saveStatusEl.textContent = "Saved at " + new Date().toLocaleTimeString();
          renderQuestionList();
        } else {
          saveStatusEl.textContent = "Error saving";
          alert(result.error || "Failed to save question.");
        }
      })
      .catch((err) => {
        saveStatusEl.textContent = "Network error";
        alert("Error saving: " + err);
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
