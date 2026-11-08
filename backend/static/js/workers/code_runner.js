// SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
// Client-side code runner Web Worker for student Python, C, C++, and Java programs.
// Executes in an isolated thread off the UI loop with stdout/stderr streaming.

/* global importScripts, __BRYTHON__, picocjs, LabCastCpp, LabCastJava */

let brythonLoaded = false;
let cLoaded = false;
let cppLoaded = false;
let javaLoaded = false;

function loadRuntime(lang, customUrl) {
  try {
    if (lang === "python" && !brythonLoaded) {
      importScripts(customUrl || "/static/vendor/compilers/python.min.js");
      try {
        importScripts("/static/vendor/runners/brython_stdlib.min.js");
      } catch (_) {
      }
      if (typeof self.brython === "function") {
        self.brython({ debug: 1, indexedDB: false });
      }
      brythonLoaded = true;
    } else if (lang === "c" && !cLoaded) {
      importScripts(customUrl || "/static/vendor/compilers/c.wasm.js");
      cLoaded = true;
    } else if (lang === "cpp" && !cppLoaded) {
      importScripts(customUrl || "/static/vendor/compilers/cpp.min.js");
      cppLoaded = true;
    } else if (lang === "java" && !javaLoaded) {
      importScripts(customUrl || "/static/vendor/compilers/java.min.js");
      javaLoaded = true;
    }
  } catch (err) {
  }
}

let pyodideInstance = null;
let pyodideLoadingPromise = null;
let clangApiInstance = null;
let clangLoadingPromise = null;

async function getPyodide() {
  if (pyodideInstance) return pyodideInstance;
  if (!pyodideLoadingPromise) {
    pyodideLoadingPromise = (async () => {
      try {
        importScripts("/static/vendor/compilers/pyodide/pyodide.js");
        if (typeof self.loadPyodide !== "function") {
          throw new Error("loadPyodide is not defined");
        }
        const py = await self.loadPyodide({
          indexURL: "/static/vendor/compilers/pyodide/",
        });
        pyodideInstance = py;
        return py;
      } catch (err) {
        pyodideLoadingPromise = null;
        throw err;
      }
    })();
  }
  return pyodideLoadingPromise;
}

async function runPython(
  code,
  emitStdout,
  emitStderr,
  runtimeUrl,
  stdinText,
  harnessMeta,
  emitProgress,
) {
  try {
    if (typeof emitProgress === "function") {
      emitProgress(
        pyodideInstance
          ? "Preparing Python environment…"
          : "Loading Python WebAssembly runtime (Pyodide)…",
        30,
        "Pyodide WebAssembly",
      );
    }
    const py = await getPyodide();
    if (typeof emitProgress === "function") {
      emitProgress(
        "Compiling and preparing Python script…",
        70,
        "Pyodide WebAssembly",
      );
    }
    py.setStdout({ batched: (msg) => emitStdout(msg + "\n") });
    py.setStderr({ batched: (msg) => emitStderr(msg + "\n") });

    let scriptToRun = code;
    if (stdinText) {
      scriptToRun =
        `import sys, io\nsys.stdin = io.StringIO(${JSON.stringify(stdinText)})\n` +
        scriptToRun;
    }

    if (harnessMeta && harnessMeta.functionName) {
      const fnName = harnessMeta.functionName;
      const argsList = harnessMeta.argsList || [];
      const harnessScript = `
\n# LabCast LeetCode Evaluator Harness
try:
    import sys, json
    __sol = Solution() if 'Solution' in globals() else None
    __fn = None
    if __sol and hasattr(__sol, ${JSON.stringify(fnName)}):
        __fn = getattr(__sol, ${JSON.stringify(fnName)})
    elif ${JSON.stringify(fnName)} in globals():
        __fn = globals()[${JSON.stringify(fnName)}]
    elif 'solve' in globals():
        __fn = globals()['solve']
    elif 'main' in globals():
        __fn = globals()['main']

    if __fn is not None:
        __args = ${JSON.stringify(argsList)}
        __ret = __fn(*__args)
        if __ret is not None:
            sys.stdout.write("__LABCAST_RETURN__:" + json.dumps(__ret) + "\\n")
    else:
        sys.stderr.write("Method '${fnName}' not found in Solution class.\\n")
except Exception as __ex:
    import traceback
    traceback.print_exc(file=sys.stderr)
`;
      scriptToRun += harnessScript;
    }

    if (typeof emitProgress === "function") {
      emitProgress(
        "Executing Python program…",
        90,
        "Pyodide WebAssembly",
      );
    }
    await py.runPythonAsync(scriptToRun);
    return;
  } catch (err) {
    if (!pyodideInstance) {
      if (typeof emitProgress === "function") {
        emitProgress("Loading Brython fallback runtime…", 50, "Brython");
      }
      runPythonBrython(
        code,
        emitStdout,
        emitStderr,
        runtimeUrl,
        stdinText,
        harnessMeta,
        emitProgress,
      );
      return;
    }
    emitStderr((err && err.message ? err.message : String(err)) + "\n");
  }
}

function runPythonBrython(
  code,
  emitStdout,
  emitStderr,
  runtimeUrl,
  stdinText,
  harnessMeta,
  emitProgress,
) {
  loadRuntime("python", runtimeUrl);
  if (typeof emitProgress === "function") {
    emitProgress("Executing with Brython…", 85, "Brython");
  }

  if (self.__BRYTHON__) {
    const customStdout = {
      write: function (text) {
        emitStdout(String(text));
        return self.__BRYTHON__.builtins.None;
      },
      flush: function () {
        return self.__BRYTHON__.builtins.None;
      },
    };
    const customStderr = {
      write: function (text) {
        emitStderr(String(text));
        return self.__BRYTHON__.builtins.None;
      },
      flush: function () {
        return self.__BRYTHON__.builtins.None;
      },
    };

    self.__BRYTHON__.get_stdout = function () {
      return customStdout;
    };
    self.__BRYTHON__.get_stderr = function () {
      return customStderr;
    };

    if (self.__BRYTHON__.imported) {
      if (self.__BRYTHON__.imported._sys) {
        self.__BRYTHON__.imported._sys.stdout = customStdout;
        self.__BRYTHON__.imported._sys.stderr = customStderr;
      }
      if (self.__BRYTHON__.imported.sys) {
        self.__BRYTHON__.imported.sys.stdout = customStdout;
        self.__BRYTHON__.imported.sys.stderr = customStderr;
      }
    }
  }

  try {
    let scriptToRun = code;
    if (stdinText) {
      scriptToRun =
        `import sys, io\nsys.stdin = io.StringIO(${JSON.stringify(stdinText)})\n` +
        scriptToRun;
    }

    if (harnessMeta && harnessMeta.functionName) {
      const fnName = harnessMeta.functionName;
      const argsList = harnessMeta.argsList || [];
      const harnessScript = `
\n# LabCast LeetCode Evaluator Harness
try:
    import sys, json
    __sol = Solution() if 'Solution' in globals() else None
    __fn = None
    if __sol and hasattr(__sol, ${JSON.stringify(fnName)}):
        __fn = getattr(__sol, ${JSON.stringify(fnName)})
    elif ${JSON.stringify(fnName)} in globals():
        __fn = globals()[${JSON.stringify(fnName)}]
    elif 'solve' in globals():
        __fn = globals()['solve']
    elif 'main' in globals():
        __fn = globals()['main']

    if __fn is not None:
        __args = ${JSON.stringify(argsList)}
        __ret = __fn(*__args)
        if __ret is not None:
            sys.stdout.write("__LABCAST_RETURN__:" + json.dumps(__ret) + "\\n")
    else:
        sys.stderr.write("Method '${fnName}' not found in Solution class.\\n")
except Exception as __ex:
    import traceback
    traceback.print_exc(file=sys.stderr)
`;
      scriptToRun += harnessScript;
    }

    const scriptId = "py_" + Math.random().toString(36).substring(2);
    self.__BRYTHON__.runPythonSource(scriptToRun, scriptId);
  } catch (err) {
    const msg =
      err && err.__class__
        ? `${err.__class__.__name__}: ${err.args ? err.args[0] : err}`
        : err.message || String(err);
    emitStderr(msg + "\n");
  }
}

async function getClangApi(emitStdout, emitStderr) {
  if (clangApiInstance) return clangApiInstance;
  if (!clangLoadingPromise) {
    clangLoadingPromise = (async () => {
      try {
        importScripts("/static/vendor/compilers/clang/clang_runner.js");
        const ClangAPI = self.ClangAPI || self.API;
        if (!ClangAPI) {
          throw new Error("Clang WebAssembly API not loaded.");
        }
        const clang = new ClangAPI({
          readBuffer: async (filename) => {
            if (typeof caches !== "undefined") {
              try {
                const cache = await caches.open("labcast-compilers-v1");
                const matched = await cache.match(filename);
                if (matched) {
                  return await matched.arrayBuffer();
                }
              } catch (_) {}
            }
            const resp = await fetch(filename);
            if (!resp.ok)
              throw new Error(`HTTP ${resp.status} fetching ${filename}`);
            const buf = await resp.arrayBuffer();
            if (typeof caches !== "undefined") {
              try {
                const cache = await caches.open("labcast-compilers-v1");
                await cache.put(filename, new Response(buf.slice(0)));
              } catch (_) {}
            }
            return buf;
          },
          compileStreaming: async (filename) => {
            if (typeof caches !== "undefined") {
              try {
                const cache = await caches.open("labcast-compilers-v1");
                const matched = await cache.match(filename);
                if (matched) {
                  return await WebAssembly.compile(await matched.arrayBuffer());
                }
              } catch (_) {}
            }
            const resp = await fetch(filename);
            if (!resp.ok)
              throw new Error(`HTTP ${resp.status} fetching ${filename}`);
            const buf = await resp.arrayBuffer();
            if (typeof caches !== "undefined") {
              try {
                const cache = await caches.open("labcast-compilers-v1");
                await cache.put(filename, new Response(buf.slice(0)));
              } catch (_) {}
            }
            return await WebAssembly.compile(buf);
          },
          hostWrite: (str, fd) => {
            if (!str) return;
            const clean = str.replace(/\x1B\[[0-9;]*[a-zA-Z]/g, "");
            if (fd === 2) {
              emitStderr(clean);
            } else if (fd === 1) {
              emitStdout(clean);
            } else if (clean.includes("error:") || clean.includes("warning:")) {
              emitStderr(clean);
            }
          },
          clang: "/static/vendor/compilers/clang/clang",
          lld: "/static/vendor/compilers/clang/lld",
          sysroot: "/static/vendor/compilers/clang/sysroot.tar",
          memfs: "/static/vendor/compilers/clang/memfs",
          showTiming: false,
        });

        await clang.ready;
        clangApiInstance = clang;
        return clang;
      } catch (err) {
        clangLoadingPromise = null;
        throw err;
      }
    })();
  }
  return clangLoadingPromise;
}

async function runClang(
  lang,
  code,
  emitStdout,
  emitStderr,
  stdinText,
  harnessMeta,
  emitProgress,
) {
  if (typeof emitProgress === "function") {
    emitProgress(
      clangApiInstance
        ? "Preparing Clang compiler…"
        : "Loading Clang WebAssembly compiler & sysroot…",
      25,
      "Clang WebAssembly",
    );
  }
  const api = await getClangApi(emitStdout, emitStderr);
  api.hostWrite = (str, fd) => {
    if (!str) return;
    const clean = str.replace(/\x1B\[[0-9;]*[a-zA-Z]/g, "");
    if (fd === 2) {
      emitStderr(clean);
    } else if (fd === 1) {
      emitStdout(clean);
    } else if (clean.includes("error:") || clean.includes("warning:")) {
      emitStderr(clean);
    }
  };

  let sourceToRun = code;
  if (harnessMeta && harnessMeta.functionName && !code.includes("main(")) {
    const fn = harnessMeta.functionName;
    sourceToRun += `
#include <iostream>
int main() {
    Solution sol;
    std::cout << "__LABCAST_RETURN__:" << sol.${fn}() << std::endl;
    return 0;
}
`;
  }

  const input = lang === "c" ? "test.c" : "test.cc";
  const obj = "test.o";
  const wasm = "test.wasm";
  if (api.memfs && typeof api.memfs.setStdinStr === "function") {
    api.memfs.setStdinStr(stdinText || "");
  }
  const clangLang = lang === "c" ? "c" : "c++";

  if (typeof emitProgress === "function") {
    emitProgress(
      `Compiling ${lang === "c" ? "C" : "C++"} source with Clang…`,
      50,
      "Clang WebAssembly",
    );
  }
  await api.compile({ input, contents: sourceToRun, obj, lang: clangLang });

  if (typeof emitProgress === "function") {
    emitProgress(
      "Linking WebAssembly binary (LLD)…",
      75,
      "Clang WebAssembly",
    );
  }
  await api.link(obj, wasm);

  if (typeof emitProgress === "function") {
    emitProgress(
      "Instantiating WebAssembly binary…",
      88,
      "Clang WebAssembly",
    );
  }
  const buffer = api.memfs.getFileContents(wasm);
  const testMod = await WebAssembly.compile(buffer);

  if (typeof emitProgress === "function") {
    emitProgress(
      "Executing binary…",
      95,
      "Clang WebAssembly",
    );
  }
  await api.run(testMod, wasm);
}

async function runC(
  code,
  emitStdout,
  emitStderr,
  runtimeUrl,
  stdinText,
  harnessMeta,
  emitProgress,
) {
  try {
    await runClang("c", code, emitStdout, emitStderr, stdinText, harnessMeta, emitProgress);
    return;
  } catch (err) {
    if (!clangApiInstance) {
      loadRuntime("c", runtimeUrl);
      if (typeof emitProgress === "function") {
        emitProgress("Executing with fallback C interpreter…", 80, "Fallback Engine");
      }
      if (self.picocjs && typeof self.picocjs.runC === "function") {
        try {
          self.picocjs.runC(code, function (line) {
            emitStdout(String(line) + "\n");
          });
          return;
        } catch (e) {
          emitStderr(
            "C Compiler/Runtime Error: " + (e.message || String(e)) + "\n",
          );
          return;
        }
      }
      fallbackRunC(code, emitStdout, emitStderr, harnessMeta);
      return;
    }
    emitStderr((err && err.message ? err.message : String(err)) + "\n");
  }
}

function fallbackRunC(code, emitStdout, emitStderr, harnessMeta) {
  let cleaned = code
    .replace(/\/\*[\s\S]*?\*\//g, "")
    .replace(/\/\/[^\n]*/g, "");
  cleaned = cleaned.replace(/^\s*#include\s*<[^>]+>\s*$/gm, "");
  cleaned = cleaned.replace(
    /^\s*#define\s+([A-Za-z0-9_]+)\s+([^\n]+)$/gm,
    "const $1 = $2;",
  );
  cleaned = cleaned.replace(
    /\b(?:int|void)\s*\*?\s*main\s*\([^)]*\)\s*\{/,
    "function __main__() {",
  );
  cleaned = cleaned.replace(
    /\b(?:int|float|double|char|long|short|void)[\s*]+([a-zA-Z_]\w*)\s*\(([^)]*)\)\s*\{/g,
    (m, fnName, args) => {
      const cleanArgs = args
        .split(",")
        .map((a) =>
          a
            .trim()
            .split(/\s+/)
            .pop()
            .replace(/[*&\[\]]/g, ""),
        )
        .filter(Boolean)
        .join(", ");
      return "function " + fnName + "(" + cleanArgs + ") {";
    },
  );
  cleaned = cleaned.replace(
    /\b(?:int|float|double|char|long|short|unsigned|auto)\b\s+([^;]+);/g,
    (m, vars) => {
      return "let " + vars + ";";
    },
  );

  function sprintf(fmt, args) {
    let argIdx = 0;
    return fmt.replace(
      /%(-?\d+)?(\.\d+)?([difscuxXgGeE%])/g,
      (match, width, prec, spec) => {
        if (spec === "%") return "%";
        if (argIdx >= args.length) return match;
        const val = args[argIdx++];
        if (spec === "d" || spec === "i") return parseInt(val, 10).toString();
        if (spec === "f")
          return parseFloat(val).toFixed(
            prec ? parseInt(prec.slice(1), 10) : 6,
          );
        if (spec === "s" || spec === "c") return String(val);
        if (spec === "x" || spec === "X") {
          const hex = parseInt(val, 10).toString(16);
          return spec === "X" ? hex.toUpperCase() : hex;
        }
        return String(val);
      },
    );
  }

  const __printf = function (...args) {
    if (args.length === 0) return;
    emitStdout(sprintf(String(args[0]), args.slice(1)));
  };

  const __puts = function (str) {
    emitStdout(String(str) + "\n");
  };

  cleaned = cleaned.replace(/\bprintf\s*\(/g, "__printf(");
  cleaned = cleaned.replace(/\bputs\s*\(/g, "__puts(");

  const mathContext = `
    const sqrt = Math.sqrt;
    const pow = Math.pow;
    const abs = Math.abs;
    const fabs = Math.abs;
    const floor = Math.floor;
    const ceil = Math.ceil;
    const sin = Math.sin;
    const cos = Math.cos;
    const tan = Math.tan;
  `;

  let callerCode = "";
  if (harnessMeta && harnessMeta.functionName) {
    const fnName = harnessMeta.functionName;
    const argsJson = JSON.stringify(harnessMeta.argsList || []);
    callerCode = `
      if (typeof ${fnName} === 'function') {
        const __res = ${fnName}(...${argsJson});
        if (__res !== undefined) {
          __puts("__LABCAST_RETURN__:" + JSON.stringify(__res));
        }
      } else if (typeof __main__ === 'function') {
        __main__();
      } else {
        throw new Error("Function '${fnName}' not found in C program.");
      }
    `;
  } else {
    callerCode = `
      if (typeof __main__ === 'function') {
        __main__();
      } else {
        throw new Error("No main() function found in C program.");
      }
    `;
  }

  try {
    const wrapped = `
      ${mathContext}
      ${cleaned}
      ${callerCode}
    `;
    const fn = new Function("__printf", "__puts", wrapped);
    fn(__printf, __puts);
  } catch (err) {
    emitStderr("C Runtime/Syntax Error: " + err.message + "\n");
  }
}

async function runCpp(
  code,
  emitStdout,
  emitStderr,
  runtimeUrl,
  stdinText,
  harnessMeta,
  emitProgress,
) {
  try {
    await runClang("c++", code, emitStdout, emitStderr, stdinText, harnessMeta, emitProgress);
    return;
  } catch (err) {
    if (!clangApiInstance) {
      loadRuntime("cpp", runtimeUrl);
      if (typeof emitProgress === "function") {
        emitProgress("Executing with fallback C++ engine…", 80, "Fallback Engine");
      }
      if (self.LabCastCpp && typeof self.LabCastCpp.run === "function") {
        self.LabCastCpp.run(code, emitStdout, emitStderr);
        return;
      }
      fallbackRunCpp(code, emitStdout, emitStderr, harnessMeta);
      return;
    }
    emitStderr((err && err.message ? err.message : String(err)) + "\n");
  }
}

function fallbackRunCpp(code, emitStdout, emitStderr, harnessMeta) {
  let cleaned = code
    .replace(/\/\*[\s\S]*?\*\//g, "")
    .replace(/\/\/[^\n]*/g, "");
  cleaned = cleaned.replace(/^\s*#include\s*<[^>]+>\s*$/gm, "");
  cleaned = cleaned.replace(/^\s*using\s+namespace\s+std\s*;\s*$/gm, "");
  cleaned = cleaned.replace(
    /^\s*#define\s+([A-Za-z0-9_]+)\s+([^\n]+)$/gm,
    "const $1 = $2;",
  );

  cleaned = cleaned.replace(/(?:std::)?cout\s*<<\s*([^;]+);/g, (m, exprs) => {
    const parts = [];
    let cur = "";
    let inStr = false;
    let quoteChar = "";
    for (let i = 0; i < exprs.length; i++) {
      const ch = exprs[i];
      if ((ch === '"' || ch === "'") && (i === 0 || exprs[i - 1] !== "\\")) {
        if (!inStr) {
          inStr = true;
          quoteChar = ch;
        } else if (quoteChar === ch) {
          inStr = false;
        }
        cur += ch;
      } else if (!inStr && ch === "<" && exprs[i + 1] === "<") {
        parts.push(cur.trim());
        cur = "";
        i++;
      } else {
        cur += ch;
      }
    }
    if (cur.trim()) parts.push(cur.trim());

    const mapped = parts.map((p) => {
      if (p === "std::endl" || p === "endl") return "__endl";
      return p;
    });
    return "__cout_print(" + mapped.join(", ") + ");";
  });

  cleaned = cleaned.replace(
    /\bclass\s+Solution\s*\{([\s\S]*?)\};?/g,
    (m, body) => {
      let cleanBody = body.replace(/\b(?:public|private|protected)\s*:/g, "");
      cleanBody = cleanBody.replace(
        /\b(?:int|float|double|char|long|short|void|bool|auto|string|std::string|vector<[^>]+>)\s+([a-zA-Z_]\w*)\s*\(([^)]*)\)\s*\{/g,
        (m2, fnName, args) => {
          const cleanArgs = args
            .split(",")
            .map((a) =>
              a
                .trim()
                .split(/\s+/)
                .pop()
                .replace(/^[&*]+/, ""),
            )
            .filter(Boolean)
            .join(", ");
          return fnName + "(" + cleanArgs + ") {";
        },
      );
      return "class Solution {\n" + cleanBody + "\n}";
    },
  );

  cleaned = cleaned.replace(
    /\b(?:int|void)\s+main\s*\([^)]*\)\s*\{/,
    "function __main__() {",
  );
  cleaned = cleaned.replace(
    /\b(?:int|float|double|char|long|short|void|bool|auto|string|std::string|vector<[^>]+>)\s+([a-zA-Z_]\w*)\s*\(([^)]*)\)\s*\{/g,
    (m, fnName, args) => {
      const cleanArgs = args
        .split(",")
        .map((a) =>
          a
            .trim()
            .split(/\s+/)
            .pop()
            .replace(/^[&*]+/, ""),
        )
        .filter(Boolean)
        .join(", ");
      return "function " + fnName + "(" + cleanArgs + ") {";
    },
  );
  cleaned = cleaned.replace(
    /\b(?:int|float|double|char|long|short|unsigned|auto|bool|size_t|string|std::string|vector<[^>]+>)\b\s+([^;]+);/g,
    (m, vars) => {
      return "let " + vars + ";";
    },
  );

  function sprintf(fmt, args) {
    let argIdx = 0;
    return fmt.replace(
      /%(-?\d+)?(\.\d+)?([difscuxXgGeE%])/g,
      (match, width, prec, spec) => {
        if (spec === "%") return "%";
        if (argIdx >= args.length) return match;
        const val = args[argIdx++];
        if (spec === "d" || spec === "i") return parseInt(val, 10).toString();
        if (spec === "f")
          return parseFloat(val).toFixed(
            prec ? parseInt(prec.slice(1), 10) : 6,
          );
        if (spec === "s" || spec === "c") return String(val);
        if (spec === "x" || spec === "X") {
          const hex = parseInt(val, 10).toString(16);
          return spec === "X" ? hex.toUpperCase() : hex;
        }
        return String(val);
      },
    );
  }

  const __printf = function (...args) {
    if (args.length === 0) return;
    emitStdout(sprintf(String(args[0]), args.slice(1)));
  };

  const __puts = function (str) {
    emitStdout(String(str) + "\n");
  };

  const __endl = "\n";
  const __cout_print = function (...args) {
    emitStdout(args.map((a) => (a !== undefined ? String(a) : "")).join(""));
  };

  cleaned = cleaned.replace(/\bprintf\s*\(/g, "__printf(");
  cleaned = cleaned.replace(/\bputs\s*\(/g, "__puts(");

  const mathContext = `
    const sqrt = Math.sqrt;
    const pow = Math.pow;
    const abs = Math.abs;
    const fabs = Math.abs;
    const floor = Math.floor;
    const ceil = Math.ceil;
    const sin = Math.sin;
    const cos = Math.cos;
    const tan = Math.tan;
  `;

  let callerCode = "";
  if (harnessMeta && harnessMeta.functionName) {
    const fnName = harnessMeta.functionName;
    const argsJson = JSON.stringify(harnessMeta.argsList || []);
    callerCode = `
      if (typeof Solution === 'function') {
        const __sol = new Solution();
        if (typeof __sol.${fnName} === 'function') {
          const __res = __sol.${fnName}(...${argsJson});
          if (__res !== undefined) {
            __cout_print("__LABCAST_RETURN__:" + JSON.stringify(__res) + "\\n");
          }
        } else {
          throw new Error("Method '${fnName}' not found in Solution class.");
        }
      } else if (typeof ${fnName} === 'function') {
        const __res = ${fnName}(...${argsJson});
        if (__res !== undefined) {
          __cout_print("__LABCAST_RETURN__:" + JSON.stringify(__res) + "\\n");
        }
      } else if (typeof __main__ === 'function') {
        __main__();
      } else {
        throw new Error("No Solution class or '${fnName}' function found in C++ program.");
      }
    `;
  } else {
    callerCode = `
      if (typeof __main__ === 'function') {
        __main__();
      } else {
        throw new Error("No main() function found in C++ program.");
      }
    `;
  }

  try {
    const wrapped = `
      ${mathContext}
      ${cleaned}
      ${callerCode}
    `;
    const fn = new Function(
      "__printf",
      "__puts",
      "__cout_print",
      "__endl",
      wrapped,
    );
    fn(__printf, __puts, __cout_print, __endl);
  } catch (err) {
    emitStderr("C++ Runtime/Syntax Error: " + err.message + "\n");
  }
}

function runJava(
  code,
  emitStdout,
  emitStderr,
  runtimeUrl,
  stdinText,
  harnessMeta,
  emitProgress,
) {
  if (typeof emitProgress === "function") {
    emitProgress("Preparing Java runtime…", 30, "Java Runner");
  }
  loadRuntime("java", runtimeUrl);

  if (self.LabCastJava && typeof self.LabCastJava.run === "function") {
    if (typeof emitProgress === "function") {
      emitProgress("Executing Java program…", 80, "Java Runner");
    }
    self.LabCastJava.run(code, emitStdout, emitStderr);
    return;
  }

  fallbackRunJava(code, emitStdout, emitStderr, harnessMeta, emitProgress);
}

function fallbackRunJava(code, emitStdout, emitStderr, harnessMeta, emitProgress) {
  if (typeof emitProgress === "function") {
    emitProgress("Parsing and preparing Java classes…", 45, "Java Runner");
  }
  let cleaned = code
    .replace(/\/\*[\s\S]*?\*\//g, "")
    .replace(/\/\/[^\n]*/g, "");
  cleaned = cleaned.replace(/^\s*(?:package|import)\s+[^;]+;\s*$/gm, "");

  cleaned = cleaned.replace(
    /\bclass\s+Solution\s*\{([\s\S]*?)\};?/g,
    (m, body) => {
      let cleanBody = body.replace(
        /\b(?:public|private|protected)\s+(?:static\s+)?(?:int|float|double|char|long|String|boolean|void|int\[\]|String\[\])\s+([a-zA-Z_]\w*)\s*\(([^)]*)\)\s*\{/g,
        (m2, fnName, args) => {
          const cleanArgs = args
            .split(",")
            .map((a) => a.trim().split(/\s+/).pop().replace(/\[\]/, ""))
            .filter(Boolean)
            .join(", ");
          return fnName + "(" + cleanArgs + ") {";
        },
      );
      return "class Solution {\n" + cleanBody + "\n}";
    },
  );

  cleaned = cleaned.replace(/\b(?:public\s+)?class\s+\w+\s*\{/, "");
  const lastBrace = cleaned.lastIndexOf("}");
  if (lastBrace !== -1) {
    cleaned =
      cleaned.substring(0, lastBrace) + cleaned.substring(lastBrace + 1);
  }

  cleaned = cleaned.replace(
    /\b(?:public\s+|private\s+|protected\s+)?(?:static\s+)?void\s+main\s*\([^)]*\)\s*\{/,
    "__main__ = function() {",
  );
  cleaned = cleaned.replace(
    /\b(?:public\s+|private\s+|protected\s+)?(?:static\s+)?(?:void|int|float|double|char|long|String|boolean|int\[\]|String\[\])\s+([a-zA-Z_]\w*)\s*\(([^)]*)\)\s*\{/g,
    (m, fnName, args) => {
      const cleanArgs = args
        .split(",")
        .map((a) => a.trim().split(/\s+/).pop().replace(/\[\]/, ""))
        .filter(Boolean)
        .join(", ");
      return "function " + fnName + "(" + cleanArgs + ") {";
    },
  );

  cleaned = cleaned.replace(
    /new\s+[a-zA-Z_]\w*\s*\[\s*\]\s*\{([^}]*)\}/g,
    "[$1]",
  );
  cleaned = cleaned.replace(/=\s*\{([^}]*)\}/g, "= [$1]");
  cleaned = cleaned.replace(/<[A-Za-z0-9_,\s\?]+>/g, "");
  cleaned = cleaned.replace(
    /\b(?:ArrayList|HashMap|HashSet|List|Map|Set)\s+(\w+)\s*=/g,
    "let $1 =",
  );
  cleaned = cleaned.replace(
    /\b(?:int|long|short|byte)\s+(\w+)\s*=\s*([^;]+);/g,
    (m, varName, expr) => "let " + varName + " = Math.trunc(" + expr + ");",
  );
  cleaned = cleaned.replace(
    /\b(?:int|float|double|char|long|short|byte|boolean|String)\s*(?:\[\s*\])?\s+([^;]+);/g,
    (m, vars) => {
      return "let " + vars + ";";
    },
  );

  cleaned = cleaned.replace(/\(int\)\s*/g, "Math.trunc");
  cleaned = cleaned.replace(/System\.out\.println\s*\(/g, "__println(");
  cleaned = cleaned.replace(/System\.out\.print\s*\(/g, "__print(");

  const __print = function (arg) {
    emitStdout(arg !== undefined ? String(arg) : "");
  };

  const __println = function (arg) {
    emitStdout((arg !== undefined ? String(arg) : "") + "\n");
  };

  const helperClasses = `
    class ArrayList extends Array {
      add(val) { this.push(val); return true; }
      get(i) { return this[i]; }
      set(i, val) { const old = this[i]; this[i] = val; return old; }
      size() { return this.length; }
      remove(i) { return this.splice(i, 1)[0]; }
      isEmpty() { return this.length === 0; }
      clear() { this.length = 0; }
    }
    class HashMap extends Map {
      put(k, v) { this.set(k, v); return v; }
      containsKey(k) { return this.has(k); }
      size() { return this.size; }
      remove(k) { return this.delete(k); }
      isEmpty() { return this.size === 0; }
    }
    class HashSet extends Set {
      contains(v) { return this.has(v); }
      size() { return this.size; }
      remove(v) { return this.delete(v); }
      isEmpty() { return this.size === 0; }
    }
  `;

  let callerCode = "";
  if (harnessMeta && harnessMeta.functionName) {
    const fnName = harnessMeta.functionName;
    const argsJson = JSON.stringify(harnessMeta.argsList || []);
    callerCode = `
      if (typeof Solution === 'function') {
        const __sol = new Solution();
        if (typeof __sol.${fnName} === 'function') {
          const __res = __sol.${fnName}(...${argsJson});
          if (__res !== undefined) {
            __println("__LABCAST_RETURN__:" + JSON.stringify(__res));
          }
        } else {
          throw new Error("Method '${fnName}' not found in Solution class.");
        }
      } else if (typeof ${fnName} === 'function') {
        const __res = ${fnName}(...${argsJson});
        if (__res !== undefined) {
          __println("__LABCAST_RETURN__:" + JSON.stringify(__res));
        }
      } else if (typeof __main__ === 'function') {
        __main__();
      } else {
        throw new Error("No Solution class or '${fnName}' method found in Java program.");
      }
    `;
  } else {
    callerCode = `
      if (typeof __main__ === 'function') {
        __main__();
      } else {
        throw new Error("No public static void main(String[] args) method found.");
      }
    `;
  }

  try {
    const wrapped = `
      ${helperClasses}
      let __main__ = null;
      ${cleaned}
      ${callerCode}
    `;
    const fn = new Function("__print", "__println", wrapped);
    if (typeof emitProgress === "function") {
      emitProgress("Executing Java program…", 85, "Java Runner");
    }
    fn(__print, __println);
  } catch (err) {
    emitStderr("Java Runtime/Syntax Error: " + err.message + "\n");
  }
}

self.onmessage = async function (e) {
  const { id, language, code, runtimeUrl, stdin, harnessMeta } = e.data;
  const start = Date.now();

  function emitStdout(text) {
    self.postMessage({ id, type: "stdout", text });
  }

  function emitStderr(text) {
    self.postMessage({ id, type: "stderr", text });
  }

  function emitProgress(stage, progress, badge) {
    self.postMessage({ id, type: "progress", stage, progress, badge });
  }

  try {
    if (language === "python") {
      await runPython(
        code,
        emitStdout,
        emitStderr,
        runtimeUrl,
        stdin,
        harnessMeta,
        emitProgress,
      );
    } else if (language === "c") {
      await runC(
        code,
        emitStdout,
        emitStderr,
        runtimeUrl,
        stdin,
        harnessMeta,
        emitProgress,
      );
    } else if (language === "cpp") {
      await runCpp(
        code,
        emitStdout,
        emitStderr,
        runtimeUrl,
        stdin,
        harnessMeta,
        emitProgress,
      );
    } else if (language === "java") {
      runJava(
        code,
        emitStdout,
        emitStderr,
        runtimeUrl,
        stdin,
        harnessMeta,
        emitProgress,
      );
    } else {
      emitStderr(`Unsupported language: ${language}\n`);
    }

    const durationMs = Date.now() - start;
    self.postMessage({ id, type: "done", durationMs });
  } catch (err) {
    emitStderr(`System error: ${err.message || String(err)}\n`);
    self.postMessage({
      id,
      type: "done",
      durationMs: Date.now() - start,
      exitCode: 1,
    });
  }
};
