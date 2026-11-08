// SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
// DOM rendering and tab switching for LeetCode-style test cases and test result drawer.
// Shared between exam workspace and live broadcast student workspace.

(function (root, factory) {
  if (typeof module === "object" && module.exports) {
    module.exports = factory();
  } else {
    root.LeetCodeDrawer = factory();
  }
})(typeof self !== "undefined" ? self : this, function () {
  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#039;");
  }

  function renderTestcaseDrawer(
    tabsContainer,
    paramsDisplay,
    question,
    activeIndex,
    onSelect,
  ) {
    if (!tabsContainer || !paramsDisplay) return;
    tabsContainer.innerHTML = "";
    paramsDisplay.innerHTML = "";

    if (!question) return;
    const testCases = (question.test_cases || []).filter((tc) => !tc.is_hidden);
    if (testCases.length === 0) {
      tabsContainer.innerHTML =
        "<span class='text-xs text-muted'>No public test cases.</span>";
      return;
    }

    const currentIdx = activeIndex >= testCases.length ? 0 : activeIndex;
    tabsContainer.className = "leetcode-case-row";

    testCases.forEach((tc, idx) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className =
        "leetcode-case-btn" + (idx === currentIdx ? " active" : "");
      btn.textContent = `Case ${idx + 1}`;
      btn.addEventListener("click", () => {
        if (typeof onSelect === "function") onSelect(idx);
      });
      tabsContainer.appendChild(btn);
    });

    const activeCase = testCases[currentIdx];
    if (!activeCase) return;

    let contentHtml = "";
    if (question.takes_input !== false) {
      const params = question.parameters || [];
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

    paramsDisplay.innerHTML = contentHtml;
  }

  function clearResults(statusBanner, caseTabsContainer, detailContainer) {
    if (statusBanner) {
      statusBanner.innerHTML =
        "<div class='text-xs text-muted'>Click <strong>Run</strong> to evaluate against test cases.</div>";
    }
    if (caseTabsContainer) {
      caseTabsContainer.style.display = "none";
      caseTabsContainer.innerHTML = "";
    }
    if (detailContainer) {
      detailContainer.innerHTML = "";
    }
  }

  function renderResults(
    statusBanner,
    caseTabsContainer,
    detailContainer,
    question,
    testResults,
    activeIdx,
    onSelect,
  ) {
    if (!statusBanner || !caseTabsContainer || !detailContainer) return;
    const passedCount = testResults.filter((r) => r.passed).length;
    const allPassed =
      passedCount === testResults.length && testResults.length > 0;
    const totalDuration = testResults.reduce(
      (acc, r) => acc + (r.durationMs || 0),
      0,
    );

    if (allPassed) {
      statusBanner.innerHTML = `
        <div class="leetcode-status-line">
          <span class="text-success" style="color: var(--success);"><i class="fa-solid fa-check"></i><span>Accepted</span></span>
          <span class="text-xs text-muted" style="font-weight: 400;">Runtime: ${totalDuration} ms</span>
        </div>
      `;
    } else {
      const anyError = testResults.some((r) => r.error);
      const titleText = anyError ? "Runtime Error" : "Wrong Answer";
      statusBanner.innerHTML = `
        <div class="leetcode-status-line">
          <span class="text-danger" style="color: var(--destructive);"><i class="fa-solid fa-times"></i><span>${titleText}</span></span>
          <span class="text-xs text-muted" style="font-weight: 400;">Runtime: ${totalDuration} ms &middot; ${passedCount}/${testResults.length} passed</span>
        </div>
      `;
    }

    caseTabsContainer.className = "leetcode-case-row";
    caseTabsContainer.style.display = "flex";
    caseTabsContainer.innerHTML = "";

    testResults.forEach((r, idx) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className =
        "leetcode-case-btn" + (idx === activeIdx ? " active" : "");
      const icon = r.passed
        ? '<i class="fa-solid fa-check text-success" style="color: var(--success); margin-left: 0.25rem;"></i>'
        : '<i class="fa-solid fa-times text-danger" style="color: var(--destructive); margin-left: 0.25rem;"></i>';
      btn.innerHTML = `Case ${idx + 1} ${icon}`;
      btn.addEventListener("click", () => {
        if (typeof onSelect === "function") onSelect(idx);
      });
      caseTabsContainer.appendChild(btn);
    });

    renderResultCaseDetail(detailContainer, question, testResults[activeIdx]);
  }

  function renderResultCaseDetail(detailContainer, question, result) {
    if (!detailContainer || !result) return;
    let inputHtml = "";
    if (question && question.takes_input !== false) {
      const params = question.parameters || [];
      if (params.length > 0) {
        params.forEach((p) => {
          const val =
            result.input_params && result.input_params[p.name] !== undefined
              ? result.input_params[p.name]
              : "";
          inputHtml += `
            <div class="leetcode-label">${escapeHtml(p.name)} =</div>
            <div class="leetcode-box">${escapeHtml(val)}</div>
          `;
        });
      } else if (result.input_data) {
        inputHtml += `
          <div class="leetcode-label">input =</div>
          <div class="leetcode-box">${escapeHtml(result.input_data)}</div>
        `;
      }
    }

    let errorBlock = "";
    if (result.error) {
      errorBlock = `
        <div class="leetcode-label text-danger">Error / Traceback:</div>
        <div class="leetcode-box text-danger" style="color: var(--destructive); background: rgba(239, 68, 68, 0.08);">${escapeHtml(result.error)}</div>
      `;
    }

    let stdoutBlock = "";
    if (result.stdout) {
      stdoutBlock = `
        <div class="leetcode-label">Stdout:</div>
        <div class="leetcode-box">${escapeHtml(result.stdout)}</div>
      `;
    }

    detailContainer.innerHTML = `
      ${inputHtml}
      <div class="leetcode-label">Output =</div>
      <div class="leetcode-box" style="border-color: ${result.passed ? "rgba(34, 197, 94, 0.3)" : "rgba(239, 68, 68, 0.3)"}">${escapeHtml(result.actual_output || "(no output)")}</div>
      <div class="leetcode-label">Expected =</div>
      <div class="leetcode-box">${escapeHtml(result.expected_output || "")}</div>
      ${stdoutBlock}
      ${errorBlock}
    `;
  }

  return {
    escapeHtml,
    renderTestcaseDrawer,
    clearResults,
    renderResults,
    renderResultCaseDetail,
  };
});
