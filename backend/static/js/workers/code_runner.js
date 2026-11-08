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
        // Continue if stdlib already registered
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
    // Continue: engine will use built-in execution parser as fallback
  }
}

// ---------------------------------------------------------------------------
// Python Runner (via Brython WebAssembly / JS engine)
// ---------------------------------------------------------------------------
function runPython(
  code,
  emitStdout,
  emitStderr,
  runtimeUrl,
  stdinText,
  harnessMeta,
) {
  loadRuntime("python", runtimeUrl);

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

// ---------------------------------------------------------------------------
// C Runner (PicoC WebAssembly compiler with fallback interpreter)
// ---------------------------------------------------------------------------
function runC(
  code,
  emitStdout,
  emitStderr,
  runtimeUrl,
  stdinText,
  harnessMeta,
) {
  loadRuntime("c", runtimeUrl);

  if (self.picocjs && typeof self.picocjs.runC === "function") {
    try {
      self.picocjs.runC(code, function (line) {
        emitStdout(String(line) + "\n");
      });
      return;
    } catch (err) {
      emitStderr(
        "C Compiler/Runtime Error: " + (err.message || String(err)) + "\n",
      );
      return;
    }
  }

  // Fallback lightweight C runner
  fallbackRunC(code, emitStdout, emitStderr, harnessMeta);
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

// ---------------------------------------------------------------------------
// C++ Runner (Dedicated runtime with stream emulation)
// ---------------------------------------------------------------------------
function runCpp(
  code,
  emitStdout,
  emitStderr,
  runtimeUrl,
  stdinText,
  harnessMeta,
) {
  loadRuntime("cpp", runtimeUrl);

  if (self.LabCastCpp && typeof self.LabCastCpp.run === "function") {
    self.LabCastCpp.run(code, emitStdout, emitStderr);
    return;
  }

  fallbackRunCpp(code, emitStdout, emitStderr, harnessMeta);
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

  // Handle class Solution { public: ... }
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

// ---------------------------------------------------------------------------
// Java Runner (Dedicated runtime with class isolation)
// ---------------------------------------------------------------------------
function runJava(
  code,
  emitStdout,
  emitStderr,
  runtimeUrl,
  stdinText,
  harnessMeta,
) {
  loadRuntime("java", runtimeUrl);

  if (self.LabCastJava && typeof self.LabCastJava.run === "function") {
    self.LabCastJava.run(code, emitStdout, emitStderr);
    return;
  }

  fallbackRunJava(code, emitStdout, emitStderr, harnessMeta);
}

function fallbackRunJava(code, emitStdout, emitStderr, harnessMeta) {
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
    /\b(?:int|float|double|char|long|short|byte|boolean|String)\s*(?:\[\s*\])?\s+([^;]+);/g,
    (m, vars) => {
      return "let " + vars + ";";
    },
  );

  cleaned = cleaned.replace(/System\.out\.println\s*\(/g, "__println(");
  cleaned = cleaned.replace(/System\.out\.print\s*\(/g, "__print(");

  const __print = function (arg) {
    emitStdout(arg !== undefined ? String(arg) : "");
  };

  const __println = function (arg) {
    emitStdout((arg !== undefined ? String(arg) : "") + "\n");
  };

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
      let __main__ = null;
      ${cleaned}
      ${callerCode}
    `;
    const fn = new Function("__print", "__println", wrapped);
    fn(__print, __println);
  } catch (err) {
    emitStderr("Java Runtime/Syntax Error: " + err.message + "\n");
  }
}

// ---------------------------------------------------------------------------
// Worker Message Dispatcher
// ---------------------------------------------------------------------------
self.onmessage = function (e) {
  const { id, language, code, runtimeUrl, stdin, harnessMeta } = e.data;
  const start = Date.now();

  function emitStdout(text) {
    self.postMessage({ id, type: "stdout", text });
  }

  function emitStderr(text) {
    self.postMessage({ id, type: "stderr", text });
  }

  try {
    if (language === "python") {
      runPython(code, emitStdout, emitStderr, runtimeUrl, stdin, harnessMeta);
    } else if (language === "c") {
      runC(code, emitStdout, emitStderr, runtimeUrl, stdin, harnessMeta);
    } else if (language === "cpp") {
      runCpp(code, emitStdout, emitStderr, runtimeUrl, stdin, harnessMeta);
    } else if (language === "java") {
      runJava(code, emitStdout, emitStderr, runtimeUrl, stdin, harnessMeta);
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
