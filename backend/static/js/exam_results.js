// SPDX-License-Identifier: MIT
// SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
// Display local run progress and case results in workspaces and reviews.

(() => {
  function append(parent, tag, label, value) {
    const node = document.createElement(tag);
    node.textContent = value === undefined ? label : label + "\n" + value;
    parent.append(node);
    return node;
  }

  function values(target, label, rows, cells) {
    if (!rows.length) return;
    const group = append(target, "section", "");
    group.className = "exam-value-group";
    if (label) append(group, "h4", label);
    rows.forEach(({name, id}, index) => {
      append(group, "div", (name || "Return value " + (index + 1)) + " =").className = "leetcode-label";
      const value = cells[id];
      append(group, "pre", JSON.stringify(value) ?? "(no output)").className = "leetcode-box";
    });
    return group;
  }

  function caseTabs(tabs, target, items, renderCase) {
    tabs.replaceChildren();
    target.replaceChildren();
    tabs.style.display = items.length ? "flex" : "none";
    if (!items.length) {
      tabs.removeAttribute("role");
      target.removeAttribute("role");
      target.removeAttribute("aria-labelledby");
      return;
    }
    tabs.setAttribute("role", "tablist");
    tabs.setAttribute("aria-label", "Test cases");
    target.setAttribute("role", "tabpanel");
    target.tabIndex = 0;
    function select(index, focus = false) {
      Array.from(tabs.children).forEach((tab, current) => {
        tab.classList.toggle("active", current === index);
        tab.setAttribute("aria-selected", String(current === index));
        tab.tabIndex = current === index ? 0 : -1;
      });
      target.setAttribute("aria-labelledby", tabs.children[index].id);
      target.replaceChildren();
      renderCase(items[index]);
      if (focus) tabs.children[index].focus();
    }
    items.forEach((item, index) => {
      const tab = append(tabs, "button", "Case " + ((item.index ?? index) + 1));
      tab.type = "button";
      tab.id = tabs.id + "-" + index;
      tab.className = "leetcode-case-btn";
      tab.setAttribute("role", "tab");
      tab.setAttribute("aria-controls", target.id);
      if (item.status) {
        tab.dataset.status = item.status;
        tab.setAttribute("aria-label", tab.textContent + " · " + item.status);
        const icon = append(tab, "span", item.status === "passed" ? "✓" :
          item.status === "skipped" ? "○" : "×");
        icon.setAttribute("aria-hidden", "true");
      }
      tab.addEventListener("click", () => select(index));
      tab.addEventListener("keydown", (event) => {
        const next = {ArrowLeft: (index + items.length - 1) % items.length,
          ArrowRight: (index + 1) % items.length, Home: 0, End: items.length - 1}[event.key];
        if (next === undefined) return;
        event.preventDefault();
        select(next, true);
      });
    });
    const failed = items.findIndex((item) => item.status && item.status !== "passed");
    select(failed < 0 ? 0 : failed);
  }

  const tested = (question) => question.definition.mode === "tested";
  const contract = (question, language) => tested(question) ? question.definition.languages[language] : null;
  function starter(question, language) {
    const config = contract(question, language);
    return config?.starter ?? window.ExamContract.starter(language, config);
  }

  function summary(result, config, consoleCases) {
    if (result.message) return result.message;
    const cases = config?.cases || consoleCases;
    if (!cases) return "Run complete";
    return result.cases.filter((item) => item.status === "passed").length
      + "/" + cases.length + " passed";
  }

  function browserCheck(result) {
    if (result.status === "passed") return "passed";
    return result.status === "failed" && result.cases.every((item) =>
      ["passed", "failed"].includes(item.status)) ? "failed" : "error";
  }

  function currentCheck(question, source, language, stored) {
    if (!tested(question)) return "no_cases";
    if (stored?.source === source && stored.language === language) return stored.status;
    if (question.submitted_code === source && question.submitted_language === language) {
      return question.browser_check || "unchecked";
    }
    return "unchecked";
  }

  const progressLabels = {
    starting: "Starting local runner…",
    download: "Downloading runtime files…",
    initialize: "Initializing WebAssembly…",
    compile: "Compiling code…",
    setup: "Preparing test case…",
    run: "Running code…",
  };

  function formatSize(bytes) {
    return bytes >= 1048576 ? (bytes / 1048576).toFixed(1) + " MB"
      : Math.floor(bytes / 1024) + " KB";
  }

  function showProgress(phase, transfer) {
    const panel = document.getElementById("runtime-progress");
    const stage = document.getElementById("runtime-progress-stage");
    const bytes = document.getElementById("runtime-progress-bytes");
    const track = document.getElementById("runtime-progress-track");
    const label = progressLabels[phase] ?? phase;
    if (stage.textContent !== label) stage.textContent = label;
    if (transfer?.total > 0) {
      const percent = Math.min(100, Math.floor(100 * transfer.received / transfer.total));
      track.setAttribute("aria-valuenow", percent);
      track.style.setProperty("--runtime-progress-width", percent + "%");
      bytes.textContent = percent + "% · " + formatSize(transfer.received)
        + " of " + formatSize(transfer.total);
    } else {
      track.removeAttribute("aria-valuenow");
      track.style.removeProperty("--runtime-progress-width");
      bytes.textContent = transfer?.received ? formatSize(transfer.received) + " loaded" : "";
    }
    panel.hidden = false;
  }

  function hideProgress() {
    document.getElementById("runtime-progress").hidden = true;
  }

  function markers(model, notes = []) {
    if (!model) return;
    const {editor, MarkerSeverity} = window.monaco;
    editor.setModelMarkers(model, "exam-runtime", notes.filter(
      (note) => note.line > 0 && note.line <= model.getLineCount(),
    ).map((note) => {
      const column = Math.max(1, Math.min(note.column || 1, model.getLineMaxColumn(note.line)));
      return {
        message: note.message,
        severity: note.severity === "error" ? MarkerSeverity.Error :
          note.severity === "warning" ? MarkerSeverity.Warning : MarkerSeverity.Info,
        startLineNumber: note.line, endLineNumber: note.line,
        startColumn: column, endColumn: column + 1,
      };
    }));
  }

  function showCases(tabs, target, question, language, stdin) {
    caseTabs(tabs, target, [], () => {});
    const config = contract(question, language);
    if (!config) {
      append(target, "label", "Standard input (optional)").htmlFor = "exam-run-stdin";
      const field = append(target, "textarea", "");
      field.id = "exam-run-stdin";
      field.rows = 4;
      field.maxLength = 8192;
      field.value = stdin;
      return field;
    }
    caseTabs(tabs, target, config.cases.map((cells, index) => ({cells, index})), ({cells}) => {
      for (const [group, name] of [
        ["constructor", "Constructor inputs"], ["arguments", ""], ["outputs", "Expected"],
      ]) {
        values(target, name, config[group], cells);
      }
    });
    return null;
  }

  function showReviewCases(tabs, target, casesData, {canInput = false, stdin = ""} = {}) {
    caseTabs(tabs, target, [], () => {});
    if (casesData?.config) {
      const {config} = casesData;
      caseTabs(tabs, target, config.cases.map((cells, index) => ({cells, index})), ({cells}) => {
        for (const [group, name] of [
          ["constructor", "Constructor inputs"], ["arguments", ""], ["outputs", "Expected"],
        ]) {
          values(target, name, config[group], cells);
        }
      });
      return null;
    }
    if (casesData?.consoleCases?.length) {
      caseTabs(tabs, target, casesData.consoleCases.map((test, index) => ({test, index})), ({test}) => {
        append(target, "div", "Stdin =").className = "leetcode-label";
        append(target, "pre", test.stdin || "(none)").className = "leetcode-box";
        append(target, "div", "Expected =").className = "leetcode-label";
        append(target, "pre", test.expected || "").className = "leetcode-box";
      });
      return null;
    }
    if (canInput) {
      const label = append(target, "label", "Standard input (optional)");
      label.htmlFor = "review-stdin";
      const field = append(target, "textarea", "");
      field.id = "review-stdin";
      field.className = "form-input";
      field.rows = 3;
      field.maxLength = 8192;
      field.value = stdin;
      return field;
    }
    append(target, "p", "No public test cases.").className = "results-empty-state";
    return null;
  }

  function show(tabs, target, result, config, consoleCases) {
    function diagnostics() {
      for (const note of result.diagnostics) {
        const label = note.severity + (note.line ? " · Line " + note.line + (note.column ? ":" + note.column : "") : "");
        append(target, "pre", label, note.message).className = "leetcode-box";
      }
    }
    caseTabs(tabs, target, result.cases, (item) => {
      diagnostics();
      append(target, "p", "Case " + (item.index + 1) + " · " + item.status).className = "exam-case-status";
      if (item.message) {
        const group = append(target, "section", "");
        group.className = "exam-value-group";
        group.dataset.status = item.status;
        append(group, "pre", item.message).className = "leetcode-box";
      }
      if (config) {
        const cells = config.cases[item.index];
        values(target, "Constructor inputs", config.constructor, cells);
        values(target, "", config.arguments, cells);
        if (item.status !== "skipped") {
          if (item.actual) {
            const output = values(target, "Output", config.outputs, Object.fromEntries(
              config.outputs.map(({id}, index) => [id, item.actual[index]]),
            ));
            if (output) output.dataset.status = item.status;
          }
          values(target, "Expected", config.outputs, cells);
        }
      } else if (consoleCases) {
        const test = consoleCases[item.index];
        append(target, "pre", "Stdin", test.stdin).className = "leetcode-box";
        append(target, "pre", "Expected", test.expected).className = "leetcode-box";
      }
      if (item.stdout || (consoleCases && item.status !== "skipped")) {
        append(target, "pre", "Stdout", item.stdout || "").className = "leetcode-box";
      }
      if (item.stderr) append(target, "pre", "Stderr", item.stderr).className = "leetcode-box";
    });
    if (!result.cases.length) diagnostics();
    if (!config && !consoleCases) {
      append(target, "pre", "Stdout", result.stdout || "");
      if (result.stderr) append(target, "pre", "Stderr", result.stderr);
    }
  }

  window.ExamResults = {
    browserCheck, contract, currentCheck, hideProgress, markers, show, showCases,
    showProgress, showReviewCases, starter, summary, tested,
  };
})();
