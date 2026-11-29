// SPDX-License-Identifier: MIT
// SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
// Stream local assets into the isolated runner and track progress and deadlines.

(() => {
  const roots = {
    python: [
      "pyodide/pyodide.js", "pyodide/pyodide.asm.js", "pyodide/pyodide.asm.wasm",
      "pyodide/python_stdlib.zip", "pyodide/pyodide-lock.json",
    ],
    c: ["clang/clang_runner.js", "clang/memfs", "clang/sysroot.tar", "clang/clang", "clang/lld"],
    java: [
      "java21/compiler/javac-host.mjs", "java21/compiler/javac.wasm-runtime.js",
      "java21/compiler/javac.wasm", "java21/compiler/java-base-sdk.bin",
      "java21/runner/runner-host.mjs", "java21/runner/wasi-host.mjs", "java21/runner/runner.js",
      "java21/runner/runner.core.wasm", "java21/runner/runner.core2.wasm",
      "java21/runner/runner.core3.wasm", "java21/runner/jdk.zip",
    ],
  };
  roots.cpp = roots.c;

  const executionLimit = 5000;
  const preparationLimit = 60000;
  const suiteLimit = 90000;

  function run(base, job, onUpdate = () => {}) {
    const abort = new AbortController();
    const iframe = document.createElement("iframe");
    iframe.hidden = true;
    iframe.title = "Isolated exam runner";
    iframe.sandbox = "allow-scripts";
    iframe.src = base + "js/workers/exam_sandbox.html";
    const cases = [];
    let diagnostics = [];
    let consoleOutput = {};
    let ready;
    let preparing;
    let downloading;
    let remaining;
    let timeout;
    let deadline;
    let progressFrame;
    let runningCase = false;
    let finish;
    const promise = new Promise((resolve) => {
      finish = (result) => {
        if (abort.signal.aborted) return;
        abort.abort();
        clearTimeout(timeout);
        clearTimeout(deadline);
        cancelAnimationFrame(progressFrame);
        window.removeEventListener("message", receive);
        iframe.remove();
        const pending = (job.config?.cases || job.consoleCases || []).slice(cases.length);
        const skipped = (result.status === "cancelled" || result.status === "timeout")
          ? pending.map((_, index) => ({
            index: cases.length + index,
            status: index === 0 && result.status === "timeout" && runningCase ? "timeout" : "skipped",
          })) : [];
        resolve({...consoleOutput, cases: [...cases, ...skipped], diagnostics, ...result});
      };

      function reportTimer(ms, message) {
        clearTimeout(timeout);
        timeout = setTimeout(() => finish({status: "timeout", message}), ms);
      }
      preparing = () => reportTimer(preparationLimit, "Local runtime setup timed out.");
      downloading = () => reportTimer(preparationLimit, "Runtime download stalled. Try running again.");
      remaining = () => reportTimer(executionLimit, "Program execution timed out.");
      preparing();
      window.addEventListener("message", receive);
      document.body.append(iframe);
    });

    function receive(event) {
      if (event.source !== iframe.contentWindow || event.origin !== "null") return;
      const payload = event.data;
      if (payload?.type === "ready" && !ready) {
        ready = true;
        prepare().catch((error) => finish({status: "unavailable", message: error.message}));
      } else if (payload?.type === "phase") {
        runningCase = payload.phase === "run";
        if (runningCase) {
          if (!deadline) deadline = setTimeout(() => finish({
            status: "timeout", message: "The complete test run exceeded its time limit.",
          }), suiteLimit);
          remaining();
        } else preparing();
        onUpdate(payload.phase);
      } else if (payload?.type === "diagnostics") {
        diagnostics = payload.diagnostics;
      } else if (payload?.type === "case") {
        runningCase = false;
        cases.push(payload.result);
        preparing();
      } else if (payload?.type === "console") {
        consoleOutput = {stdout: payload.stdout, stderr: payload.stderr};
      } else if (payload?.type === "done") {
        finish(payload.result);
      }
    }

    // Fetch decodes compressed assets, so only uncompressed response lengths describe the stream.
    async function prepare() {
      const paths = [
        "js/workers/exam_worker.js", "js/workers/exam_harness.js", "js/exam_contract.js",
        ...(roots[job.language] || []).map((name) => "vendor/compilers/" + name),
      ];
      const transfers = paths.map((path) => ({path, received: 0, total: null}));
      let lastActivity = performance.now();
      function reportDownload() {
        progressFrame = undefined;
        const received = transfers.reduce((sum, item) => sum + item.received, 0);
        const total = transfers.every((item) => item.total !== null)
          ? transfers.reduce((sum, item) => sum + item.total, 0) : null;
        onUpdate("download", {received, total});
      }
      function downloadActivity() {
        if (abort.signal.aborted) return;
        const now = performance.now();
        if (now - lastActivity >= 200) {
          lastActivity = now;
          downloading();
        }
        progressFrame ??= requestAnimationFrame(reportDownload);
      }
      downloading();
      reportDownload();
      const entries = await Promise.all(transfers.map(async (transfer) => {
        const {path} = transfer;
        const response = await fetch(base + path, {signal: abort.signal, credentials: "omit"});
        if (!response.ok || !response.body) {
          throw new Error("Could not load the local " + job.language + " runtime.");
        }
        const encoding = response.headers.get("Content-Encoding");
        const length = Number(response.headers.get("Content-Length"));
        if ((!encoding || encoding === "identity") && length > 0) transfer.total = length;
        downloadActivity();
        const body = response.body.pipeThrough(new TransformStream({
          transform(chunk, controller) {
            transfer.received += chunk.byteLength;
            downloadActivity();
            controller.enqueue(chunk);
          },
        }));
        const bytes = await new Response(body).arrayBuffer();
        transfer.total = bytes.byteLength;
        return [path, bytes];
      }));
      if (abort.signal.aborted) return;
      cancelAnimationFrame(progressFrame);
      preparing();
      onUpdate("initialize");
      iframe.contentWindow.postMessage({
        type: "start", job, assets: Object.fromEntries(entries), base: new URL(base, location.href).href,
      }, "*", entries.map(([, bytes]) => bytes));
    }

    return {promise, cancel: () => finish({status: "cancelled", message: "Run stopped."})};
  }

  window.ExamRunner = {run};
})();
