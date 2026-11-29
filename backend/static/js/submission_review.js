// SPDX-License-Identifier: MIT
// SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
// Render the 3-column review workspace, test cases drawer, and GitHub-style inline line comments.

(() => {
  const prompt = document.getElementById("review-prompt");
  if (prompt) prompt.innerHTML = window.labcastMarkdown(prompt.textContent);

  const results = window.ExamResults;
  const casesScript = document.getElementById("review-cases-data");
  const casesData = casesScript ? JSON.parse(casesScript.textContent) : null;
  const editorScript = document.getElementById("review-editor-data");
  const data = editorScript ? JSON.parse(editorScript.textContent) : null;

  const testcaseTabs = document.getElementById("review-testcase-tabs");
  const testcaseDetail = document.getElementById("review-testcase-detail");
  const tabTestcase = document.getElementById("review-tab-btn-testcase");
  const tabResults = document.getElementById("review-tab-btn-results");
  const panelTestcase = document.getElementById("review-drawer-testcase");
  const panelResults = document.getElementById("review-drawer-results");
  const runButton = document.getElementById("review-run");
  const pubState = document.getElementById("review-publication-state");
  const pubHint = document.getElementById("review-publish-hint");
  const host = document.getElementById("review-editor");
  const verdictForm = document.querySelector(".review-actions");
  let attentionTimer = null;

  function syncPublicationState(payload) {
    if (!payload?.token) return;
    if (host) host.dataset.token = payload.token;
    for (const input of document.querySelectorAll('input[name="token"]')) {
      input.value = payload.token;
    }
    if (pubHint && !payload.first_pending_question_id) {
      pubHint.hidden = true;
    }
    if (!pubState || payload.published || !payload.ended) return;
    const existingBtn = pubState.querySelector('button[value="publish"]');
    if (existingBtn) {
      if (payload.first_pending_question_id) {
        existingBtn.dataset.pendingQuestion = String(payload.first_pending_question_id);
      } else {
        delete existingBtn.dataset.pendingQuestion;
      }
      return;
    }
    const csrfToken =
      verdictForm?.querySelector('input[name="csrfmiddlewaretoken"]')?.value
      || host?.dataset.csrf
      || "";
    const form = document.createElement("form");
    form.method = "post";
    form.id = "review-publish-form";
    for (const [name, value] of [
      ["csrfmiddlewaretoken", csrfToken],
      ["token", payload.token],
    ]) {
      const input = document.createElement("input");
      input.type = "hidden";
      input.name = name;
      input.value = value;
      form.append(input);
    }
    const btn = document.createElement("button");
    btn.type = "submit";
    btn.className = "btn btn-primary btn-sm";
    btn.id = "review-publish-btn";
    btn.name = "action";
    btn.value = "publish";
    btn.textContent = "Publish results";
    if (payload.first_pending_question_id) {
      btn.dataset.pendingQuestion = String(payload.first_pending_question_id);
    }
    form.append(btn);
    pubState.replaceChildren(form);
  }

  function syncVerdictUI(payload) {
    if (verdictForm) {
      verdictForm
        .querySelector('button[value="correct"]')
        ?.classList.toggle("is-selected-correct", payload.verdict === "correct");
      verdictForm
        .querySelector('button[value="incorrect"]')
        ?.classList.toggle("is-selected-incorrect", payload.verdict === "incorrect");
      verdictForm.classList.remove("is-verdict-attention");
    }
    const statusPill = document.querySelector(".review-status-pill");
    if (statusPill && payload.verdict_label) {
      statusPill.textContent = payload.verdict_label;
      statusPill.dataset.verdict = payload.verdict_label.toLowerCase();
    }
    const activeLink = document.querySelector('.review-question-list a[aria-current="page"]');
    if (activeLink && payload.verdict_label) {
      activeLink.dataset.verdict = payload.verdict_label.toLowerCase();
      const status = activeLink.querySelector(".review-question-status");
      if (status) status.textContent = payload.verdict_label;
    }
    const marksEl = document.querySelector(".review-marks");
    if (marksEl && payload.marks) {
      marksEl.textContent = `Marks: ${payload.marks}`;
    }
    syncPublicationState(payload);
  }

  if (verdictForm) {
    verdictForm.addEventListener("submit", async (event) => {
      const submitter = event.submitter;
      const action = submitter?.value;
      if (action !== "correct" && action !== "incorrect") return;
      event.preventDefault();
      if (verdictForm.dataset.saving === "1") return;
      verdictForm.dataset.saving = "1";
      const buttons = Array.from(verdictForm.querySelectorAll('button[name="action"]'));
      for (const btn of buttons) {
        btn.disabled = true;
      }
      submitter?.setAttribute("aria-busy", "true");
      if (pubHint) pubHint.hidden = true;
      try {
        const body = new FormData(verdictForm);
        body.set("action", action);
        const csrfToken = body.get("csrfmiddlewaretoken") || "";
        const response = await fetch(window.location.href, {
          method: "POST",
          headers: {
            Accept: "application/json",
            "X-CSRFToken": String(csrfToken),
          },
          body,
        });
        const payload = await response.json().catch(() => ({}));
        if (!response.ok) {
          throw new Error(payload.error || "Could not save verdict.");
        }
        syncVerdictUI(payload);
      } catch (error) {
        if (pubHint) {
          pubHint.textContent = error.message || "Could not save verdict. Reload and try again.";
          pubHint.hidden = false;
        }
      } finally {
        delete verdictForm.dataset.saving;
        for (const btn of buttons) {
          btn.disabled = false;
        }
        submitter?.removeAttribute("aria-busy");
      }
    });
  }

  function highlightVerdictButtons() {
    const actions = document.querySelector(".review-actions");
    if (!actions) return;
    if (pubHint) {
      pubHint.textContent = "Mark Correct or Incorrect before publishing.";
      pubHint.hidden = false;
    }
    actions.classList.remove("is-verdict-attention");
    void actions.offsetWidth;
    actions.classList.add("is-verdict-attention");
    actions.scrollIntoView({block: "nearest"});
    actions.querySelector('button[value="correct"]')?.focus({preventScroll: true});
    window.clearTimeout(attentionTimer);
    attentionTimer = window.setTimeout(() => {
      actions.classList.remove("is-verdict-attention");
    }, 2400);
  }

  if (pubState) {
    pubState.addEventListener("submit", (event) => {
      const form = event.target.closest("form");
      const button = form?.querySelector('button[name="action"][value="publish"]');
      const pendingQuestion = button?.dataset.pendingQuestion;
      if (!pendingQuestion) return;
      event.preventDefault();
      const params = new URLSearchParams(window.location.search);
      const currentQuestion = document.querySelector(".review-layout")?.dataset.questionId || "";
      if (pendingQuestion !== currentQuestion || params.has("attempt")) {
        params.set("question", pendingQuestion);
        params.delete("attempt");
        params.set("mark_needed", "1");
        window.location.assign(`${window.location.pathname}?${params.toString()}`);
        return;
      }
      highlightVerdictButtons();
    });
  }

  const initialParams = new URLSearchParams(window.location.search);
  if (initialParams.get("mark_needed") === "1") {
    initialParams.delete("mark_needed");
    const cleanQuery = initialParams.toString();
    window.history.replaceState(null, "", cleanQuery ? `?${cleanQuery}` : window.location.pathname);
    highlightVerdictButtons();
  }

  function switchTab(name) {
    if (!tabTestcase || !panelTestcase) return;
    const showResults = name === "results" && Boolean(tabResults && panelResults);
    tabTestcase.classList.toggle("active", !showResults);
    tabTestcase.setAttribute("aria-selected", String(!showResults));
    tabTestcase.tabIndex = showResults ? -1 : 0;
    panelTestcase.hidden = showResults;
    if (tabResults && panelResults) {
      tabResults.classList.toggle("active", showResults);
      tabResults.setAttribute("aria-selected", String(showResults));
      tabResults.tabIndex = showResults ? 0 : -1;
      panelResults.hidden = !showResults;
    }
  }

  if (tabTestcase && tabResults) {
    const tabs = [tabTestcase, tabResults];
    tabs.forEach((button, index) => {
      button.addEventListener("click", () => switchTab(index === 1 ? "results" : "testcase"));
      button.addEventListener("keydown", (event) => {
        const next = {ArrowLeft: 1 - index, ArrowRight: 1 - index, Home: 0, End: 1}[event.key];
        if (next === undefined) return;
        event.preventDefault();
        switchTab(next === 1 ? "results" : "testcase");
        tabs[next].focus();
      });
    });
  }

  if (results && testcaseTabs && testcaseDetail) {
    results.showReviewCases(testcaseTabs, testcaseDetail, casesData, {
      canInput: Boolean(runButton && data?.runner && !data.runner.config && !data.runner.consoleCases),
    });
  }

  let editor = null;

  const drawer = document.getElementById("review-console-drawer");
  const gutter = document.getElementById("review-console-gutter");
  const toggleDrawerBtn = document.getElementById("review-toggle-drawer");
  if (drawer && gutter) {
    const answerPane = drawer.parentElement;
    let drawerSnap = 216;
    gutter.addEventListener("pointerdown", (event) => {
      if (window.matchMedia("(max-width: 63.99rem)").matches) return;
      event.preventDefault();
      const startY = event.clientY;
      const startHeight = drawer.getBoundingClientRect().height;
      const maxHeight = Math.max(140, answerPane.getBoundingClientRect().height - 160);
      document.body.classList.add("is-resizing", "is-resizing-row");
      const onMove = (moveEvent) => {
        const nextHeight = Math.max(40, Math.min(maxHeight, startHeight + (startY - moveEvent.clientY)));
        drawer.style.flex = `0 0 ${Math.round(nextHeight)}px`;
        editor?.layout();
      };
      const onUp = () => {
        document.body.classList.remove("is-resizing", "is-resizing-row");
        window.removeEventListener("pointermove", onMove);
        window.removeEventListener("pointerup", onUp);
      };
      window.addEventListener("pointermove", onMove);
      window.addEventListener("pointerup", onUp);
    });
    if (toggleDrawerBtn) {
      toggleDrawerBtn.addEventListener("click", () => {
        const current = drawer.getBoundingClientRect().height;
        const next = current < 80 ? drawerSnap : current > 280 ? 40 : 340;
        if (current >= 80 && current <= 280) drawerSnap = 216;
        drawer.style.flex = `0 0 ${next}px`;
        editor?.layout();
      });
    }
  }

  function focusLine(line) {
    if (!editor) return;
    editor.setPosition({lineNumber: line, column: 1});
    editor.revealLineInCenter(line);
    editor.focus();
  }

  function setupInlineComments(monaco, hostElement, editorData) {
    const lineCount = editor.getModel().getLineCount();
    const canComment = hostElement.dataset.canComment === "true";
    const overlayLayer = document.createElement("div");
    overlayLayer.className = "review-inline-zone-layer";
    const overflowGuard = hostElement.querySelector(".overflow-guard") || hostElement;
    overflowGuard.append(overlayLayer);

    const zones = new Set();
    const commentZones = [];
    const commentDecorations = editor.createDecorationsCollection([]);
    let composerZone = null;

    function syncCardOffsets() {
      const contentLeft = Math.max(12, editor.getLayoutInfo().contentLeft - 6);
      for (const entry of zones) {
        entry.card.style.left = `${contentLeft}px`;
      }
    }

    function addInlineZone(line, card) {
      overlayLayer.append(card);
      syncCardOffsets();
      const lineHeight = editor.getOption(monaco.editor.EditorOption.lineHeight);
      const initialTop = editor.getTopForLineNumber(line) + lineHeight - editor.getScrollTop();
      card.style.top = `${Math.round(initialTop)}px`;
      const measure = () => Math.max(48, Math.ceil(card.getBoundingClientRect().height) + 10);
      const entry = {line, card, zoneId: null, height: measure(), observer: null};
      zones.add(entry);
      editor.changeViewZones((accessor) => {
        entry.zoneId = accessor.addZone({
          afterLineNumber: line,
          heightInPx: entry.height,
          domNode: document.createElement("div"),
          onDomNodeTop(top) {
            card.style.top = `${Math.round(top + 4)}px`;
          },
          onComputedHeight() {},
        });
      });
      if (typeof ResizeObserver === "function") {
        entry.observer = new ResizeObserver(() => {
          const nextHeight = measure();
          if (Math.abs(nextHeight - entry.height) < 2 || entry.zoneId === null) return;
          entry.height = nextHeight;
          editor.changeViewZones((accessor) => {
            accessor.removeZone(entry.zoneId);
            entry.zoneId = accessor.addZone({
              afterLineNumber: line,
              heightInPx: nextHeight,
              domNode: document.createElement("div"),
              onDomNodeTop(top) {
                card.style.top = `${Math.round(top + 4)}px`;
              },
              onComputedHeight() {},
            });
          });
        });
        entry.observer.observe(card);
      }
      return entry;
    }

    function removeInlineZone(entry) {
      if (!entry) return;
      entry.observer?.disconnect();
      if (entry.zoneId !== null) {
        editor.changeViewZones((accessor) => accessor.removeZone(entry.zoneId));
      }
      entry.card.remove();
      zones.delete(entry);
    }

    async function postCommentAction(fields) {
      const body = new FormData();
      body.set("csrfmiddlewaretoken", hostElement.dataset.csrf || "");
      body.set("token", hostElement.dataset.token || "");
      body.set("answer", hostElement.dataset.answer || "");
      for (const [key, value] of Object.entries(fields)) {
        body.set(key, String(value));
      }
      const response = await fetch(window.location.href, {
        method: "POST",
        headers: {
          Accept: "application/json",
          "X-CSRFToken": hostElement.dataset.csrf || "",
        },
        body,
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(payload.error || "Could not update comment.");
      }
      syncPublicationState(payload);
      editorData.comments = payload.comments || [];
      return editorData.comments;
    }

    function buildCommentForm({
      initialText = "",
      submitLabel = "Save comment",
      textareaId,
      onCancel,
      onSubmit,
    }) {
      const form = document.createElement("form");
      form.method = "post";
      form.className = "review-inline-form";

      const label = document.createElement("label");
      label.htmlFor = textareaId;
      label.className = "visually-hidden";
      label.textContent = "Comment";
      form.append(label);

      const textarea = document.createElement("textarea");
      textarea.id = textareaId;
      textarea.name = "comment";
      textarea.className = "form-input review-inline-textarea";
      textarea.rows = 3;
      textarea.maxLength = 2000;
      textarea.required = true;
      textarea.placeholder = "Add your comment...";
      textarea.value = initialText;
      form.append(textarea);

      const errorNote = document.createElement("p");
      errorNote.className = "review-inline-error";
      errorNote.role = "alert";
      errorNote.hidden = true;

      const actions = document.createElement("div");
      actions.className = "review-inline-actions";
      const cancelBtn = document.createElement("button");
      cancelBtn.type = "button";
      cancelBtn.className = "btn btn-outline btn-xs";
      cancelBtn.textContent = "Cancel";
      cancelBtn.addEventListener("click", onCancel);

      const saveBtn = document.createElement("button");
      saveBtn.type = "submit";
      saveBtn.className = "btn btn-primary btn-xs";
      saveBtn.textContent = submitLabel;

      actions.append(cancelBtn, saveBtn);
      form.append(errorNote, actions);
      form.addEventListener("submit", async (event) => {
        event.preventDefault();
        errorNote.hidden = true;
        saveBtn.disabled = true;
        saveBtn.setAttribute("aria-busy", "true");
        try {
          await onSubmit(textarea.value);
        } catch (error) {
          errorNote.textContent = error.message || "Could not update comment. Try again.";
          errorNote.hidden = false;
        } finally {
          saveBtn.disabled = false;
          saveBtn.removeAttribute("aria-busy");
        }
      });
      form.addEventListener("keydown", (event) => {
        if (event.key === "Escape") {
          event.preventDefault();
          onCancel();
        }
      });
      return {form, textarea};
    }

    function renderSavedComments(comments) {
      while (commentZones.length) removeInlineZone(commentZones.pop());
      const grouped = new Map();
      (comments || []).forEach((item, index) => {
        const line = Number(item.line);
        if (!Number.isInteger(line) || line < 1 || line > lineCount) return;
        if (!grouped.has(line)) grouped.set(line, []);
        grouped.get(line).push({index, text: item.text});
      });

      commentDecorations.set(Array.from(grouped.keys()).map((line) => ({
        range: new monaco.Range(line, 1, line, 1),
        options: {isWholeLine: true, linesDecorationsClassName: "review-editor-comment"},
      })));

      for (const [line, items] of grouped.entries()) {
        const card = document.createElement("div");
        card.className = "review-inline-card";
        const header = document.createElement("div");
        header.className = "review-inline-card__header";
        const jumpBtn = document.createElement("button");
        jumpBtn.type = "button";
        jumpBtn.dataset.reviewLine = String(line);
        jumpBtn.className = "btn btn-outline btn-xs";
        jumpBtn.textContent = `Line ${line}`;
        jumpBtn.addEventListener("click", () => focusLine(line));
        header.append(jumpBtn);
        card.append(header);

        const list = document.createElement("div");
        list.className = "review-inline-comment-list";
        for (const item of items) {
          const row = document.createElement("div");
          row.className = "review-inline-comment-row";
          const main = document.createElement("div");
          main.className = "review-inline-comment-main";
          const p = document.createElement("p");
          p.className = "review-inline-comment-item";
          p.textContent = item.text;
          main.append(p);

          if (canComment) {
            const controls = document.createElement("div");
            controls.className = "review-inline-comment-controls";

            const editBtn = document.createElement("button");
            editBtn.type = "button";
            editBtn.className = "btn btn-outline btn-xs";
            editBtn.textContent = "Edit";
            editBtn.setAttribute("aria-label", `Edit comment on line ${line}`);
            editBtn.addEventListener("click", () => {
              const {form, textarea} = buildCommentForm({
                initialText: item.text,
                submitLabel: "Save",
                textareaId: `review-comment-edit-${item.index}`,
                onCancel: () => row.replaceChildren(main),
                onSubmit: async (text) => {
                  const updated = await postCommentAction({
                    action: "edit_comment",
                    index: item.index,
                    comment: text,
                  });
                  renderSavedComments(updated);
                },
              });
              row.replaceChildren(form);
              requestAnimationFrame(() => textarea.focus({preventScroll: true}));
            });

            const deleteBtn = document.createElement("button");
            deleteBtn.type = "button";
            deleteBtn.className = "btn btn-outline btn-xs";
            deleteBtn.textContent = "Delete";
            deleteBtn.setAttribute("aria-label", `Delete comment on line ${line}`);
            deleteBtn.addEventListener("click", async () => {
              deleteBtn.disabled = true;
              deleteBtn.setAttribute("aria-busy", "true");
              try {
                const updated = await postCommentAction({
                  action: "delete_comment",
                  index: item.index,
                });
                renderSavedComments(updated);
              } catch (error) {
                deleteBtn.disabled = false;
                deleteBtn.removeAttribute("aria-busy");
                let err = row.querySelector(".review-inline-error");
                if (!err) {
                  err = document.createElement("p");
                  err.className = "review-inline-error";
                  err.role = "alert";
                  row.append(err);
                }
                err.textContent = error.message || "Could not delete comment.";
              }
            });

            controls.append(editBtn, deleteBtn);
            main.append(controls);
          }

          row.append(main);
          list.append(row);
        }
        card.append(list);
        commentZones.push(addInlineZone(line, card));
      }
    }

    renderSavedComments(editorData.comments);

    const fallbackComments = document.getElementById("review-comments-fallback");
    if (fallbackComments) fallbackComments.hidden = true;

    editor.onDidLayoutChange(syncCardOffsets);

    if (!canComment) return;

    function openComposer(line) {
      if (!Number.isInteger(line) || line < 1 || line > lineCount) return;
      if (composerZone) {
        const sameLine = composerZone.line === line;
        removeInlineZone(composerZone);
        composerZone = null;
        if (sameLine) return;
      }

      const card = document.createElement("div");
      card.className = "review-inline-card review-inline-card-composer";
      const header = document.createElement("div");
      header.className = "review-inline-card__header";
      const title = document.createElement("span");
      title.textContent = `Add a comment on line ${line}`;
      header.append(title);
      card.append(header);

      const closeComposer = () => {
        removeInlineZone(composerZone);
        composerZone = null;
        editor.focus();
      };
      const {form, textarea} = buildCommentForm({
        textareaId: "review-comment-body",
        onCancel: closeComposer,
        onSubmit: async (text) => {
          const updated = await postCommentAction({
            action: "comment",
            line,
            comment: text,
          });
          removeInlineZone(composerZone);
          composerZone = null;
          renderSavedComments(updated);
        },
      });

      card.append(form);
      composerZone = addInlineZone(line, card);
      editor.revealLineInCenterIfOutsideViewport(line);
      requestAnimationFrame(() => textarea.focus({preventScroll: true}));
    }

    const hoverDecorations = editor.createDecorationsCollection([]);
    let hoveredLine = null;

    function setHoverLine(line) {
      if (line === hoveredLine) return;
      hoveredLine = line;
      if (!line || line < 1 || line > lineCount) {
        hoverDecorations.set([]);
        return;
      }
      hoverDecorations.set([{
        range: new monaco.Range(line, 1, line, 1),
        options: {
          glyphMarginClassName: "review-gutter-add",
          glyphMarginHoverMessage: {value: `Add a comment on line ${line}`},
        },
      }]);
    }

    editor.onMouseMove((event) => {
      const line = event.target?.position?.lineNumber ?? null;
      setHoverLine(line);
    });

    editor.onMouseLeave(() => setHoverLine(null));

    editor.onMouseDown((event) => {
      const target = event.target;
      const isGutterAdd =
        target.type === monaco.editor.MouseTargetType.GUTTER_GLYPH_MARGIN
        || target.element?.classList?.contains("review-gutter-add");
      if (!isGutterAdd) return;
      const line = target.position?.lineNumber;
      if (!line) return;
      event.event.preventDefault();
      event.event.stopPropagation();
      openComposer(line);
    });

    editor.addAction({
      id: "labcast.review.addLineComment",
      label: "Add comment on current line",
      keybindings: [monaco.KeyMod.Alt | monaco.KeyCode.KeyC],
      run: () => openComposer(editor.getPosition()?.lineNumber ?? 1),
    });
  }

  if (host && data && window.require?.config) {
    window.require.config({paths: {vs: host.dataset.assets + "vendor/monaco/vs"}});
    window.require(["vs/editor/editor.main"], () => {
      const monaco = window.monaco;
      const language = data.language === "c" ? "cpp" : data.language;
      const canComment = host.dataset.canComment === "true";
      host.hidden = false;
      editor = monaco.editor.create(host, {
        value: data.code,
        language,
        readOnly: true,
        domReadOnly: true,
        ariaLabel: "Submitted code",
        automaticLayout: true,
        scrollBeyondLastLine: false,
        minimap: {enabled: false},
        tabFocusMode: true,
        glyphMargin: canComment,
        lineNumbersMinChars: 3,
        fontSize: 14,
        fontFamily: "'JetBrains Mono', monospace",
        theme: document.documentElement.dataset.theme === "dark" ? "vs-dark" : "vs",
      });
      document.getElementById("review-editor-fallback").hidden = true;
      const themeObserver = new MutationObserver(() => {
        monaco.editor.setTheme(document.documentElement.dataset.theme === "dark" ? "vs-dark" : "vs");
      });
      themeObserver.observe(document.documentElement, {
        attributes: true,
        attributeFilter: ["data-theme"],
      });
      setupInlineComments(monaco, host, data);
    });
  } else {
    for (const button of document.querySelectorAll("[data-review-line]")) {
      button.addEventListener("click", () => focusLine(Number(button.dataset.reviewLine)));
    }
  }

  if (!runButton || !data?.runner) return;
  const resultStatus = document.getElementById("review-run-status");
  const tabs = document.getElementById("review-result-tabs");
  const panel = document.getElementById("review-result");
  let run;
  runButton.addEventListener("click", async () => {
    if (run) {
      run.cancel();
      return;
    }
    switchTab("results");
    resultStatus.textContent = "";
    tabs.replaceChildren();
    panel.replaceChildren();
    results.showProgress("starting");
    runButton.textContent = "Stop";
    const {config, consoleCases} = data.runner;
    try {
      run = window.ExamRunner.run(host.dataset.assets, {
        language: data.language,
        source: data.code,
        config,
        consoleCases,
        stdin: document.getElementById("review-stdin")?.value ?? "",
      }, results.showProgress);
      const output = await run.promise;
      resultStatus.textContent = results.summary(output, config, consoleCases);
      results.show(tabs, panel, output, config, consoleCases);
      results.markers(editor?.getModel(), output.diagnostics);
    } catch {
      resultStatus.textContent = "The local runner could not start.";
    } finally {
      run = null;
      runButton.textContent = "Run";
      results.hideProgress();
    }
  });
  addEventListener("pagehide", () => run?.cancel());
})();
