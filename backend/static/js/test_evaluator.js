// SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
// Client-side test case evaluation pipeline via Web Worker.
// Shared between exam workspace and live broadcast student workspace.

(function (root, factory) {
  if (typeof module === "object" && module.exports) {
    module.exports = factory();
  } else {
    root.TestEvaluator = factory();
  }
})(typeof self !== "undefined" ? self : this, function () {
  let _codeWorker = null;
  let _executionIdCounter = 0;
  let _currentRunCancelled = false;

  function stopAllTests() {
    _currentRunCancelled = true;
    if (_codeWorker) {
      try {
        _codeWorker.terminate();
      } catch (_) {}
      _codeWorker = null;
    }
  }

  function getWorker() {
    if (!_codeWorker) {
      _codeWorker = new Worker("/static/js/workers/code_runner.js");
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
  ) {
    const worker = getWorker();
    const id = ++_executionIdCounter;
    let finished = false;

    const timer = setTimeout(() => {
      if (finished) return;
      finished = true;
      worker.removeEventListener("message", handleMessage);
      worker.removeEventListener("error", handleError);
      if (typeof onStderr === "function") {
        onStderr("\n[Execution timed out: 25 second limit exceeded.]\n");
      }
      try {
        worker.terminate();
      } catch (_) {}
      _codeWorker = new Worker("/static/js/workers/code_runner.js");
      if (typeof onDone === "function") {
        onDone({ id, durationMs: 25000, error: "Timed out" });
      }
    }, 25000);

    function handleError(err) {
      if (finished) return;
      finished = true;
      clearTimeout(timer);
      worker.removeEventListener("message", handleMessage);
      worker.removeEventListener("error", handleError);
      if (typeof onStderr === "function") {
        onStderr("\nWorker error: " + (err.message || String(err)) + "\n");
      }
      if (typeof onDone === "function") {
        onDone({ id, durationMs: 0, error: err.message || String(err) });
      }
    }

    function handleMessage(e) {
      if (e.data.id !== id) return;
      if (e.data.type === "stdout" && typeof onStdout === "function") {
        onStdout(e.data.text);
      }
      if (e.data.type === "stderr" && typeof onStderr === "function") {
        onStderr(e.data.text);
      }
      if (e.data.type === "done") {
        if (finished) return;
        finished = true;
        clearTimeout(timer);
        worker.removeEventListener("message", handleMessage);
        worker.removeEventListener("error", handleError);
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
    _currentRunCancelled = false;
    const { question, code, language, onProgress, onAllDone } = config;
    const testCases = question ? question.test_cases || [] : [];
    if (testCases.length === 0) {
      if (typeof onAllDone === "function") {
        onAllDone([], true, 0);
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
      if (_currentRunCancelled) return;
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
        function () {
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

          if (isMatch) passedCount++;

          results.push({
            order: tc.order || currentIdx + 1,
            is_hidden: tc.is_hidden,
            passed: isMatch,
            actual_output: actualClean,
            expected_output: expectedClean,
            input_params: tc.input_params || {},
            input_data: tc.input_data || "",
            stdout: cleanedStdout,
            error: stderrBuffer,
            durationMs: caseDuration,
          });

          currentIdx++;
          runNext();
        },
      );
    }

    runNext();
  }

  return {
    getWorker,
    executeCodeOnce,
    runAllTests,
    stopAllTests,
  };
});
