// SPDX-License-Identifier: MIT
// SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
// Author exam and practice questions with independent language drafts.

(() => {
  const root = document.getElementById("exam-author");
  if (!root) return;
  const read = (id) => JSON.parse(document.getElementById(id).textContent);
  const capabilities = read("exam-capabilities");
  const languages = read("exam-languages");
  const questions = read("exam-questions");
  const classroom = root.dataset.classroom === "true";
  const questionLanguages = (question) => question.definition.allowed_languages ?? languages;
  const editor = document.getElementById("definition-editor");
  const list = document.getElementById("definition-list");
  const add = document.getElementById("add-definition");
  const publish = document.getElementById("publish-definition");
  const status = document.getElementById("definition-status");
  const csrf = document.querySelector("#definition-token input").value;
  const newKey = () => {
    const parts = crypto.getRandomValues(new Uint8Array(16));
    parts[6] = (parts[6] & 15) | 64;
    parts[8] = (parts[8] & 63) | 128;
    const hex = Array.from(parts, (byte) => byte.toString(16).padStart(2, "0")).join("");
    return hex.replace(/^(........)(....)(....)(....)(............)$/, "$1-$2-$3-$4-$5");
  };
  const pending = new Map();
  let active = questions[0];
  let language = languages[0];
  let timer;
  let saving;
  let errors = [];
  let first;
  let busy = false;

  function node(tag, text, attributes = {}) {
    const el = document.createElement(tag);
    if (text) el.textContent = text;
    for (const [key, value] of Object.entries(attributes)) el.setAttribute(key, value);
    return el;
  }

  function button(text, fn, kind = "outline") {
    const el = node("button", text, {type: "button", class: "btn btn-" + kind});
    el.addEventListener("click", fn);
    return el;
  }

  function edit(patch, key = "base", question = active) {
    const changes = pending.get(question) || new Map();
    changes.set(key, {...changes.get(key), ...structuredClone(patch)});
    pending.set(question, changes);
    status.textContent = "Unsaved changes";
    clearTimeout(timer);
    timer = setTimeout(() => save().catch(showFailure), 650);
  }

  async function request(url, data, method = "POST") {
    const response = await fetch(url, {
      method, headers: {"Content-Type": "application/json", "X-CSRFToken": csrf},
      body: JSON.stringify(data),
    });
    const answer = await response.json().catch(() => ({}));
    if (!response.ok && !answer.errors) throw new Error(answer.error || "Request failed. Try again.");
    return answer;
  }

  async function save() {
    clearTimeout(timer);
    if (saving) {
      await saving;
      if (pending.size) return save();
      return;
    }
    if (!pending.size) return;
    saving = (async () => {
      status.textContent = "Saving…";
      for (const [question, changes] of pending) {
        for (const [key, patch] of changes) {
          changes.delete(key);
          try {
            const answer = await request(root.dataset.save, {
              key: question.key, revision: question.revision, patch,
            });
            Object.assign(question, answer);
          } catch (error) {
            changes.set(key, {...patch, ...changes.get(key)});
            throw error;
          }
        }
        if (!changes.size) pending.delete(question);
      }
      status.textContent = "Saved";
    })();
    try {
      await saving;
    } finally {
      saving = null;
    }
  }

  function showFailure(error) {
    status.textContent = error.message;
  }

  function renderList() {
    list.replaceChildren();
    questions.forEach((question, index) => {
      const item = button(question.title.trim() || "Question " + (index + 1), () => {
        active = question;
        render();
      }, "text");
      if (active === question) item.setAttribute("aria-current", "true");
      list.append(item);
    });
  }

  function removeError(path) {
    const matches = (error) => error.question === active.id
      && (!error.language || error.language === language)
      && (error.field === path || error.field.startsWith(path + "."));
    errors = errors.filter((error) => !matches(error));
    if (first && matches(first)) first = undefined;
    for (const field of editor.querySelectorAll("[data-invalid]")) {
      if (!errors.some((error) => error.question === active.id
          && (!error.language || error.language === language) && error.field === field.dataset.field)) {
        field.removeAttribute("data-invalid");
        field.removeAttribute("data-pulse");
        const control = field.querySelector("[aria-invalid]");
        control?.removeAttribute("aria-invalid");
        control?.removeAttribute("aria-describedby");
        field.querySelector(".exam-author-error")?.remove();
      }
    }
  }

  function wrap(path, content, label) {
    const el = node("div", "", {class: "exam-author-field", "data-field": path});
    if (label) {
      content.id = "author-" + path;
      el.append(node("label", label, {for: content.id}));
    }
    el.append(content);
    return el;
  }

  function textField(path, label, value, update, options = {}) {
    const input = node(options.rows ? "textarea" : "input", "", {
      maxlength: options.max || 64, autocomplete: "off",
      ...(options.rows ? {rows: options.rows} : {type: "text"}),
      ...(options.className ? {class: options.className} : {}),
    });
    input.value = value ?? "";
    input.addEventListener("input", () => {
      update(input.value);
      const valid = options.check ? options.check(input.value) : input.value.trim();
      if (valid) removeError(path);
    });
    return wrap(path, input, label);
  }

  function radios(path, label, current, entries, update) {
    const group = node("fieldset", "", {"data-field": path});
    group.append(node("legend", label));
    const line = node("div", "", {class: "exam-author-options"});
    entries.forEach(([value, name]) => {
      const choice = node("label");
      const input = node("input", "", {type: "radio", name: path, value});
      input.checked = value === current;
      input.addEventListener("change", () => update(value));
      choice.append(input, document.createTextNode(name));
      line.append(choice);
    });
    group.append(line);
    return group;
  }

  const styleNames = {function: "Function", class: "Class", method: "Class + method"};
  const emptyLanguage = () => ({
    style: "", class_name: "", call_name: "", constructor: [], arguments: [],
    outputs: [], cases: [], starter: null,
  });

  function renderLanguage() {
    const selected = questionLanguages(active);
    if (!selected.includes(language)) language = selected[0];
    editor.append(radios("language", "Language", language, selected.map((key) => [
      key, capabilities.languages[key].label,
    ]), (value) => {
      language = value;
      render("language");
    }));
    const config = active.definition.languages[language] ||= emptyLanguage();
    const available = capabilities.languages[language];
    const identifier = (value) => /^[A-Za-z][A-Za-z0-9_]{0,63}$/.test(value)
      && !value.startsWith("labcast") && !capabilities.reserved[language].includes(value);
    function change(path) {
      edit({language: [language, config]}, language);
      if (path) removeError(path);
    }
    function selectStyle(value) {
      config.style = value;
      if (!config.cases.length && !config.outputs.length) {
        config.cases.push({});
        config.outputs.push({
          id: newKey(), name: value === "class" ? "" : "result", type: "",
        });
      }
      change("style");
    }
    if (available.styles.length === 1) {
      if (config.style !== available.styles[0]) selectStyle(available.styles[0]);
    } else {
      editor.append(radios("style", "Test entry point", config.style, available.styles.map(
        (style) => [style, styleNames[style]],
      ), (value) => {
        selectStyle(value);
        render("style");
      }));
    }
    if (!config.style) return;
    const contract = node("div", "", {class: "exam-author-field"});
    const updateStarter = () => {
      const preview = document.getElementById("author-starter");
      if (preview && config.starter === null) {
        preview.value = window.ExamContract.starter(language, config);
      }
    };
    for (const [key, label, visible] of [
      ["class_name", "Class name", config.style !== "function"],
      ["call_name", config.style === "method" ? "Method name" : "Function name", config.style !== "class"],
    ]) {
      if (visible) contract.append(textField(key, label, config[key], (value) => {
        config[key] = value;
        change();
        updateStarter();
      }, {check: (value) => identifier(value) && (key !== "call_name"
        || config.style !== "method" || !["cpp", "java"].includes(language)
        || value !== config.class_name)}));
    }
    const inputs = [];
    if (config.style !== "function") inputs.push(["constructor", "Constructor inputs"]);
    if (config.style !== "class") inputs.push(["arguments", config.style === "method" ? "Method inputs" : "Inputs"]);

    const namedOutputs = config.style === "class" || (
      capabilities.named_multiple_returns.includes(language) && config.outputs.length > 1
    );
    const outputLabel = (row, index) => namedOutputs ? row.name || "Expected value" :
      config.outputs.length > 1 ? "Return value " + (index + 1) : "Return value";

    const addRow = (key) => config[key].push({
      id: newKey(),
      name: key === "outputs" && !config.outputs.length && config.style !== "class" ? "result" : "",
      type: "",
    });

    function definitionRow(key, row, index, label, expected) {
      const rows = config[key];
      const path = key + "." + index;
      const showName = key !== "outputs" || namedOutputs;
      const line = node("div", "", {
        "data-field": path,
        class: expected ? "exam-author-expected-row" : "exam-author-row",
        ...(showName ? {} : {"data-unnamed-output": ""}),
      });
      const choices = available[key === "outputs" ? "outputs" : "inputs"];
      const select = node("select");
      select.append(node("option", "Choose type", {value: ""}));
      for (const choice of choices) select.append(node("option", capabilities.types[choice], {value: choice}));
      select.value = row.type;
      select.addEventListener("change", () => {
        const previous = row.type;
        row.type = select.value;
        if (previous && previous !== row.type) {
          for (const cells of config.cases) {
            if (Object.hasOwn(cells, row.id)
                && !window.ExamContract.parseCell(cells[row.id], row.type).valid) delete cells[row.id];
          }
        }
        change(row.type ? path + ".type" : undefined);
        render(path + ".type");
      });
      const remove = button("Remove", () => {
        rows.splice(index, 1);
        for (const cells of config.cases) delete cells[row.id];
        change(key);
        render(key);
      }, "text");
      remove.setAttribute("aria-label", "Remove " + label.toLowerCase() + " " + (index + 1));
      if (showName) line.append(textField(path + ".name", key === "outputs" ? "Field name" : "Name", row.name, (value) => {
        row.name = value;
        change();
        updateStarter();
        for (const caseLabel of editor.querySelectorAll("[data-case-label='" + CSS.escape(row.id) + "']")) {
          caseLabel.textContent = value || (key === "outputs" ? "Expected value" : "Unnamed input");
        }
      }, {check: (value) => identifier(value)
        && rows.filter((item) => item.name === value).length === 1
        && (language !== "c" || !rows.some((item) =>
          item.type.endsWith("[]") && rows.some((other) => other.name === item.name + "_len"))),
      }));
      line.append(wrap(path + ".type", select, "Type"));
      if (expected) line.append(expected);
      line.append(remove);
      return line;
    }

    for (const [key, label] of inputs) {
      const group = node("fieldset", "", {"data-field": key});
      group.append(node("legend", label));
      const rows = config[key];
      const check = node("input", "", {type: "checkbox"});
      check.checked = rows.length > 0;
      check.addEventListener("change", () => {
        if (check.checked) addRow(key);
        else {
          for (const cells of config.cases) for (const row of rows) delete cells[row.id];
          config[key] = [];
        }
        change(key);
        render(key);
      });
      const toggle = node("label");
      toggle.append(check, document.createTextNode(" Accepts input"));
      group.append(toggle);
      rows.forEach((row, index) => group.append(definitionRow(key, row, index, label + " field")));
      if (rows.length && rows.length < capabilities.limits.fields) {
        group.append(button("Add input", () => {
          addRow(key);
          change(key);
          render(key + "." + (rows.length - 1) + ".name");
        }));
      }
      contract.append(group);
    }
    editor.append(contract);

    function caseValue(cells, index, key, row, rowIndex, label, followsName = true) {
      const path = "cases." + index + "." + key + "." + rowIndex;
      const field = textField(path, label, cells[row.id], (value) => {
        cells[row.id] = value;
        change();
      }, {max: 8192, rows: row.type === "text" ? 2 : undefined,
        check: (value) => window.ExamContract.parseCell(value, row.type).valid});
      if (followsName) field.firstChild.dataset.caseLabel = row.id;
      if (row.type === "text" && !Object.hasOwn(cells, row.id)) {
        field.append(button("Use empty text", () => {
          cells[row.id] = "";
          change(path);
          render(path);
        }, "text"));
      }
      return field;
    }

    const cases = node("fieldset", "", {"data-field": "cases"});
    cases.append(node("legend", "Test cases"));
    config.cases.forEach((cells, index) => {
      const section = node("fieldset");
      section.append(node("legend", "Case " + (index + 1)));
      for (const [key, label] of inputs) {
        if (config[key].length) section.append(node("strong", label));
        config[key].forEach((row, rowIndex) => section.append(
          caseValue(cells, index, key, row, rowIndex, row.name || "Unnamed input"),
        ));
      }
      if (index === 0) {
        const expected = node("div", "", {"data-field": "outputs", class: "exam-author-field"});
        expected.append(node("strong", "Expected output"));
        if (namedOutputs) {
          const target = config.style === "class" ? "the object" : "LabCastResult";
          expected.append(node("p", "Field names must match the fields in " + target + ".", {class: "text-muted text-sm"}));
        }
        if (config.cases.length > 1) {
          const shared = namedOutputs ? "Output names and types" : "Output types";
          expected.append(node("p", shared + " apply to every case.", {class: "text-muted text-sm"}));
        }
        config.outputs.forEach((row, rowIndex) => expected.append(definitionRow("outputs", row, rowIndex,
          "expected output", caseValue(cells, index, "outputs", row, rowIndex,
            namedOutputs || config.outputs.length === 1 ? "Value" : outputLabel(row, rowIndex), false))));
        if (config.outputs.length < capabilities.limits.fields) {
          expected.append(button("Add expected output", () => {
            addRow("outputs");
            change("outputs");
            const needsName = config.style === "class"
              || capabilities.named_multiple_returns.includes(language) && config.outputs.length > 1;
            render("outputs." + (config.outputs.length - 1) + (needsName ? ".name" : ".type"));
          }));
        }
        section.append(expected);
      } else {
        section.append(node("strong", "Expected output"));
        config.outputs.forEach((row, rowIndex) => section.append(
          caseValue(cells, index, "outputs", row, rowIndex, outputLabel(row, rowIndex), namedOutputs),
        ));
      }
      section.append(button("Remove case " + (index + 1), () => {
        config.cases.splice(index, 1);
        change("cases");
        render("cases");
      }, "text"));
      cases.append(section);
    });
    if (config.cases.length < capabilities.limits.cases) cases.append(button("Add test case", () => {
      if (!config.outputs.length) addRow("outputs");
      config.cases.push({});
      change("cases");
      render("cases." + (config.cases.length - 1) + ".outputs.0");
    }));
    editor.append(cases);
    const starter = textField("starter", "Starter code", config.starter ?? window.ExamContract.starter(language, config), (value) => {
      config.starter = value;
      change();
    }, {rows: 12, max: capabilities.limits.starter, className: "exam-author-starter"});
    if (config.starter !== null) starter.append(node("p", "Review edited starter code after changing the contract."));
    starter.append(button("Regenerate starter", () => {
      config.starter = null;
      change("starter");
      render("starter");
    }));
    editor.append(starter);
  }

  function render(focusPath) {
    renderList();
    publish.disabled = busy || (classroom && !active);
    editor.replaceChildren();
    editor.hidden = !active;
    if (!active) return;
    const question = active;
    const title = textField("title", "Question name", question.title, (value) => {
      question.title = value;
      edit({title: value});
      renderList();
    }, {max: 255});
    const markdown = textField("description_markdown", "Problem description (Markdown)", question.description_markdown, (value) => {
      question.description_markdown = value;
      edit({description_markdown: value});
    }, {max: 16000, rows: 7});
    const writing = markdown.querySelector("textarea");
    writing.dataset.validationControl = "";
    const writePane = node("div", "", {
      id: "author-markdown-write", role: "tabpanel", "aria-labelledby": "author-write-tab",
    });
    const preview = node("div", "", {
      class: "exam-markdown-preview", id: "author-markdown-preview", role: "tabpanel",
      "aria-labelledby": "author-preview-tab", tabindex: "0", hidden: "",
    });
    writePane.append(writing);
    const label = markdown.querySelector("label");
    const header = node("div", "", {class: "exam-markdown-header"});
    const toolbar = node("div", "", {
      class: "exam-markdown-toolbar btn-group btn-group-xs", role: "tablist", "aria-label": "Markdown editor",
    });
    const tabs = [
      button("Write", () => selectMarkdownTab(0), "xs"),
      button("Preview", () => selectMarkdownTab(1), "xs"),
    ];
    const panes = [writePane, preview];
    function selectMarkdownTab(selected) {
      tabs.forEach((tab, index) => {
        tab.setAttribute("aria-selected", String(index === selected));
        tab.tabIndex = index === selected ? 0 : -1;
        panes[index].hidden = index !== selected;
      });
      if (selected === 1) preview.innerHTML = window.labcastMarkdown(writing.value);
    }
    tabs.forEach((tab, index) => {
      tab.id = index === 0 ? "author-write-tab" : "author-preview-tab";
      tab.setAttribute("role", "tab");
      tab.setAttribute("aria-controls", panes[index].id);
      tab.addEventListener("keydown", (event) => {
        const move = {ArrowLeft: 1 - index, ArrowRight: 1 - index, Home: 0, End: 1}[event.key];
        if (move === undefined) return;
        event.preventDefault();
        selectMarkdownTab(move);
        tabs[move].focus();
      });
    });
    toolbar.append(...tabs);
    header.append(label, toolbar);
    const surface = node("div", "", {class: "exam-markdown-surface"});
    surface.append(writePane, preview);
    const markdownBox = node("div", "", {class: "exam-markdown-box"});
    markdownBox.append(header, surface);
    markdown.append(markdownBox);
    selectMarkdownTab(0);
    editor.append(title, markdown);
    if (classroom) {
      const selected = questionLanguages(question);
      const group = node("fieldset");
      group.append(node("legend", "Allowed languages"));
      const choices = node("div", "", {class: "exam-author-options"});
      for (const value of languages) {
        const label = node("label");
        const input = node("input", "", {type: "checkbox", id: "practice-language-" + value});
        input.checked = selected.includes(value);
        input.disabled = input.checked && selected.length === 1;
        input.addEventListener("change", () => {
          const allowed_languages = languages.filter((key) => key === value
            ? input.checked : selected.includes(key));
          question.definition.allowed_languages = allowed_languages;
          edit({allowed_languages});
          render();
          document.getElementById(input.id).focus();
        });
        label.append(input, document.createTextNode(capabilities.languages[value].label));
        choices.append(label);
      }
      group.append(choices);
      editor.append(group);
    }
    editor.append(radios("mode", "Question type", question.definition.mode, [
      ["simple", "Simple output"], ["tested", "Class/function with tests"],
    ], (mode) => {
      question.definition.mode = mode;
      delete question.definition.imported;
      edit({mode});
      removeError("mode");
      render("mode");
    }));
    if (question.definition.imported) editor.append(node("p", "Choose a question type and set up this imported question."));
    if (question.definition.mode === "tested") renderLanguage();
    editor.append(button("Delete question", async () => {
      if (busy || (question.id || pending.has(question)) && !confirm("Delete this question?")) return;
      busy = true;
      root.inert = true;
      publish.disabled = true;
      try {
        await save();
        if (question.id) {
          await request(root.dataset.save, {key: question.key, revision: question.revision}, "DELETE");
        }
        questions.splice(questions.indexOf(question), 1);
        active = questions[0] || (classroom ? undefined : appendBlank());
      } catch (error) {
        showFailure(error);
        return;
      } finally {
        busy = false;
        root.inert = false;
        publish.disabled = classroom && !active;
      }
      render("title");
    }, "text"));
    for (const error of errors.filter((item) => item.question === active.id && (!item.language || item.language === language))) {
      const field = editor.querySelector('[data-field="' + CSS.escape(error.field) + '"]');
      if (!field) continue;
      field.setAttribute("data-invalid", "");
      if (error === first) field.setAttribute("data-pulse", "");
      const message = node("p", error.message, {class: "exam-author-error", id: "error-" + error.field});
      const control = field.querySelector("input, textarea, select");
      if (control) {
        control.setAttribute("aria-invalid", "true");
        control.setAttribute("aria-describedby", message.id);
      }
      field.append(message);
    }
    if (focusPath) {
      const field = editor.querySelector('[data-field="' + CSS.escape(focusPath) + '"]');
      const target = field?.querySelector("[data-validation-control], input:checked")
        || field?.querySelector("input:not([hidden]), textarea:not([hidden]), select, button") || field;
      if (target) {
        target.tabIndex = target.tabIndex < 0 ? -1 : target.tabIndex;
        target.focus({preventScroll: true});
        field.scrollIntoView({block: "center", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth"});
      }
    }
  }

  function showErrors(items) {
    errors = items;
    first = items[0];
    status.textContent = first.message;
    if (!first.question) {
      add.setAttribute("data-invalid", "");
      add.setAttribute("data-pulse", "");
      add.setAttribute("aria-describedby", status.id);
      add.focus({preventScroll: true});
      add.scrollIntoView({block: "center"});
      return;
    }
    active = questions.find((question) => question.id === first.question);
    if (first.language) language = first.language;
    render(first.field);
  }

  function appendBlank() {
    const question = {
      key: newKey(), revision: 0, title: "", description_markdown: "",
      definition: {version: capabilities.version, mode: "", languages: {}},
    };
    questions.push(question);
    return question;
  }

  function queuePlaceholder() {
    const question = questions[0];
    if (question && !question.id && !pending.has(question)) edit({title: ""}, "base", question);
  }

  add.addEventListener("click", () => {
    queuePlaceholder();
    active = appendBlank();
    edit({title: ""});
    render("title");
  });

  publish.addEventListener("click", async () => {
    if (busy || (classroom && !active)) return;
    busy = true;
    publish.disabled = true;
    root.inert = true;
    let found;
    try {
      queuePlaceholder();
      await save();
      const selected = classroom ? [active] : questions;
      const allowed = classroom ? questionLanguages(active) : languages;
      const snapshot = {questions: selected.map((question) => [question.id, question.revision]), languages: allowed};
      const check = await request(root.dataset.publish, {...snapshot, validate_only: true});
      if (check.errors) {
        found = check.errors;
        return;
      }
      for (const question of selected.filter((q) => q.definition.mode === "tested")) {
        for (const lang of allowed) {
          const config = question.definition.languages[lang];
          if (config.starter === null) continue;
          status.textContent = "Checking " + capabilities.languages[lang].label + " starter…";
          const result = await window.ExamRunner.run(root.dataset.runtime, {
            language: lang, source: config.starter, config, compileOnly: true,
          }).promise;
          if (result.status !== "compiled") {
            found = [{question: question.id, language: lang, field: "starter",
              message: result.diagnostics?.find((item) => item.severity === "error")?.message || result.message}];
            return;
          }
        }
      }
      const answer = await request(root.dataset.publish, snapshot);
      if (answer.errors) found = answer.errors;
      else if (classroom) {
        questions.splice(questions.indexOf(active), 1);
        active = questions[0];
        window.dispatchEvent(new CustomEvent("labcast:challenge-published", {detail: answer.question}));
        render();
        status.textContent = answer.delivery_pending
          ? "Published. LabCast is retrying delivery to connected students."
          : "Published to students.";
      } else location.assign(answer.redirect);
    } catch (error) {
      showFailure(error);
    } finally {
      busy = false;
      root.inert = false;
      publish.disabled = classroom && !active;
      if (found) showErrors(found);
    }
  });

  window.addEventListener("beforeunload", (event) => {
    if (pending.size) event.preventDefault();
  });
  if (!classroom) active ||= appendBlank();
  render();
})();
