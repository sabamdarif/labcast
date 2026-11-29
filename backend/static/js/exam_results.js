// SPDX-License-Identifier: MIT
// SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
// Render typed case tabs, value blocks, and runner diagnostics in the exam drawer.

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

  function show(tabs, target, result, config) {
    function diagnostics() {
      for (const note of result.diagnostics) {
        const label = note.severity + (note.line ? " · Line " + note.line + (note.column ? ":" + note.column : "") : "");
        append(target, "pre", label, note.message).className = "leetcode-box";
      }
    }
    caseTabs(tabs, target, result.cases, (item) => {
      diagnostics();
      append(target, "p", "Case " + (item.index + 1) + " · " + item.status).className = "exam-case-status";
      if (item.message) append(target, "p", item.message);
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
      if (item.stdout) append(target, "pre", "Stdout", item.stdout).className = "leetcode-box";
      if (item.stderr) append(target, "pre", "Stderr", item.stderr).className = "leetcode-box";
    });
    if (!result.cases.length) diagnostics();
    if (!config) {
      append(target, "pre", "Stdout", result.stdout || "");
      if (result.stderr) append(target, "pre", "Stderr", result.stderr);
    }
  }

  window.ExamResults = {contract, show, showCases, tested};
})();
