// SPDX-License-Identifier: MIT
// SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
// Run visible tests in a worker and reuse completed checks for unchanged code.

(function (root, factory) {
  if (typeof module === "object" && module.exports) {
    module.exports = factory();
  } else {
    root.TestEvaluator = factory();
  }
})(typeof self !== "undefined" ? self : this, function () {
  let _codeWorker = null;
  let _executionIdCounter = 0;
  let _runId = 0;
  let _cancelExecution = null;
  const checks = new Map();

  function signature(question, code, language) {
    return JSON.stringify([code, language, question.test_cases]);
  }

  function rememberCheck(question, code, language, results, status) {
    const check = {
      status: status || (results.length === 0 ? "no_cases"
        : results.some((test) => test.runtime_error) ? "error"
        : results.every((test) => test.passed) ? "passed" : "failed"),
      results,
      signature: signature(question, code, language),
    };
    checks.set(question.id, check);
    return check;
  }

  async function checkSource(question, code, language) {
    const previous = checks.get(question.id);
    if (previous?.signature === signature(question, code, language)) return previous;
    return new Promise((resolve) => {
      try {
        runAllTests({
          question, code, language,
          onAllDone: (results) => resolve(rememberCheck(question, code, language, results)),
        });
      } catch (_) {
        resolve(rememberCheck(question, code, language, [], "error"));
      }
    });
  }

  function needsConfirmation(check) {
    return ["failed", "error", "unchecked"].includes(check.status);
  }

  function confirmSubmission(message, submitLabel = "Submit anyway") {
    const dialog = document.createElement("dialog");
    dialog.className = "modal";
    dialog.setAttribute("aria-label", "Confirm submission");
    const text = document.createElement("p");
    text.textContent = message;
    const form = document.createElement("form");
    form.method = "dialog";
    form.className = "flex gap-1 mt-3";
    const keep = document.createElement("button");
    keep.value = "edit";
    keep.className = "btn btn-outline";
    keep.textContent = "Keep editing";
    const submit = document.createElement("button");
    submit.value = "submit";
    submit.className = "btn btn-primary";
    submit.textContent = submitLabel;
    form.append(keep, submit);
    dialog.append(text, form);
    const host = document.fullscreenElement || document.body;
    host.append(dialog);
    return new Promise((resolve) => {
      dialog.addEventListener("close", () => {
        const confirmed = dialog.returnValue === "submit";
        dialog.remove();
        resolve(confirmed);
      }, { once: true });
      dialog.showModal();
      keep.focus();
    });
  }

  function stopAllTests() {
    _runId++;
    _cancelExecution?.();
    if (_codeWorker) {
      try {
        _codeWorker.terminate();
      } catch (_) {}
      _codeWorker = null;
    }
  }

  function getWorker() {
    if (!_codeWorker) {
      _codeWorker = new Worker(`${window.RUNTIME_ASSETS_URL}js/workers/code_runner.js`);
    }
    return _codeWorker;
  }

  function executeCodeOnce(
    language,
    code,
    stdinText,
    harnessMeta,
    onStdout,
    onStderr,
    onDone,
    onRuntimeProgress,
  ) {
    const worker = getWorker();
    const id = ++_executionIdCounter;
    let finished = false;

    function cleanup() {
      finished = true;
      clearTimeout(timer);
      worker.removeEventListener("message", handleMessage);
      worker.removeEventListener("error", handleError);
      _cancelExecution = null;
    }

    const timer = setTimeout(() => {
      if (finished) return;
      cleanup();
      worker.terminate();
      _codeWorker = null;
      onStderr?.("\n[Execution timed out: 25 second limit exceeded.]\n");
      onDone?.({ id, durationMs: 25000, error: "Timed out" });
    }, 25000);
    _cancelExecution = cleanup;

    function handleError(err) {
      if (finished) return;
      cleanup();
      worker.terminate();
      _codeWorker = null;
      if (typeof onStderr === "function") {
        onStderr("\nWorker error: " + (err.message || String(err)) + "\n");
      }
      if (typeof onDone === "function") {
        onDone({ id, durationMs: 0, error: err.message || String(err) });
      }
    }

    function handleMessage(e) {
      if (e.data.id !== id) return;
      if (e.data.type === "progress") onRuntimeProgress?.(e.data.stage);
      if (e.data.type === "stdout" && typeof onStdout === "function") {
        onStdout(e.data.text);
      }
      if (e.data.type === "stderr" && typeof onStderr === "function") {
        onStderr(e.data.text);
      }
      if (e.data.type === "done") {
        if (finished) return;
        cleanup();
        if (typeof onDone === "function") {
          onDone(e.data);
        }
      }
    }

    worker.addEventListener("message", handleMessage);
    worker.addEventListener("error", handleError);
    worker.postMessage({
      id,
      language,
      code,
      stdin: stdinText || "",
      harnessMeta: harnessMeta || null,
    });
  }

  function runAllTests(config) {
    const runId = ++_runId;
    const { question, code, language, onProgress, onAllDone, onRuntimeProgress } = config;
    const testCases = (question?.test_cases || []).filter((test) => !test.is_hidden);
    if (testCases.length === 0) {
      if (typeof onAllDone === "function") {
        onAllDone([], false, 0);
      }
      return;
    }

    let passedCount = 0;
    let totalDuration = 0;
    const results = [];
    let currentIdx = 0;

    const isConsoleMode =
      question.question_mode === "console" ||
      question.function_name === "main" ||
      (question.takes_input === false &&
        (!question.parameters || question.parameters.length === 0)) ||
      !question.parameters ||
      question.parameters.length === 0;

    function runNext() {
      if (runId !== _runId) return;
      if (currentIdx >= testCases.length) {
        const allPassed = passedCount === testCases.length;
        if (typeof onAllDone === "function") {
          onAllDone(results, allPassed, totalDuration);
        }
        return;
      }

      const tc = testCases[currentIdx];
      let stdoutBuffer = "";
      let stderrBuffer = "";

      const argsList = [];
      if (!isConsoleMode && Array.isArray(question.parameters)) {
        question.parameters.forEach((p) => {
          const rawVal =
            tc.input_params && tc.input_params[p.name] !== undefined
              ? tc.input_params[p.name]
              : "";
          let parsed = rawVal;
          try {
            parsed = JSON.parse(rawVal);
          } catch (_) {}
          argsList.push(parsed);
          if (language === "c") {
            const isArr =
              (p.type || "").includes("list") ||
              (p.type || "").includes("*") ||
              (p.type || "").includes("[]");
            if (isArr) {
              argsList.push(Array.isArray(parsed) ? parsed.length : 0);
            }
          }
        });
      }

      const harnessMeta = isConsoleMode
        ? null
        : {
            functionName: question.function_name || "solve",
            returnType: question.return_type || "void",
            takesInput: question.takes_input !== false,
            parameters: question.parameters || [],
            argsList: argsList,
          };

      if (typeof onProgress === "function") {
        onProgress(currentIdx, testCases.length);
      }

      const caseStart = Date.now();
      executeCodeOnce(
        language,
        code,
        tc.input_data || "",
        harnessMeta,
        function (out) {
          stdoutBuffer += out;
        },
        function (err) {
          stderrBuffer += err;
        },
        function (execution) {
          const caseDuration = Date.now() - caseStart;
          totalDuration += caseDuration;

          let actualValue = "";
          let cleanedStdout = "";
          const lines = stdoutBuffer.split("\n");
          const cleanLines = [];

          for (const line of lines) {
            if (line.startsWith("__LABCAST_RETURN__:")) {
              actualValue = line.substring("__LABCAST_RETURN__:".length).trim();
            } else {
              cleanLines.push(line);
            }
          }
          cleanedStdout = cleanLines.join("\n").trim();

          if (!actualValue) {
            actualValue = cleanedStdout;
          }

          const expectedClean = (tc.expected_output || "")
            .replace(/\r\n/g, "\n")
            .trim();
          const actualClean = actualValue.replace(/\r\n/g, "\n").trim();

          let isMatch = actualClean === expectedClean;
          if (!isMatch) {
            try {
              const jActual = JSON.parse(actualClean);
              const jExpected = JSON.parse(expectedClean);
              isMatch = JSON.stringify(jActual) === JSON.stringify(jExpected);
            } catch (_) {}
          }

          const runtimeError = Boolean(execution?.error || execution?.exitCode);
          if (runtimeError) isMatch = false;
          if (isMatch) passedCount++;

          results.push({
            order: tc.order || currentIdx + 1,
            is_hidden: tc.is_hidden,
            passed: isMatch,
            runtime_error: runtimeError,
            actual_output: actualClean,
            expected_output: expectedClean,
            input_params: tc.input_params || {},
            input_data: tc.input_data || "",
            stdout: cleanedStdout,
            error: stderrBuffer,
            durationMs: caseDuration,
          });

          currentIdx = runtimeError ? testCases.length : currentIdx + 1;
          runNext();
        },
        onRuntimeProgress,
      );
    }

    runNext();
  }

  return {
    getWorker,
    executeCodeOnce,
    runAllTests,
    stopAllTests,
    checkSource,
    rememberCheck,
    needsConfirmation,
    confirmSubmission,
  };
});
