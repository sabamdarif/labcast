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
    if (lang === 'python' && !brythonLoaded) {
      importScripts(customUrl || '/static/vendor/compilers/python.min.js');
      if (typeof self.brython === 'function') {
        self.brython({ debug: 1, indexedDB: false });
      }
      brythonLoaded = true;
    } else if (lang === 'c' && !cLoaded) {
      importScripts(customUrl || '/static/vendor/compilers/c.wasm.js');
      cLoaded = true;
    } else if (lang === 'cpp' && !cppLoaded) {
      importScripts(customUrl || '/static/vendor/compilers/cpp.min.js');
      cppLoaded = true;
    } else if (lang === 'java' && !javaLoaded) {
      importScripts(customUrl || '/static/vendor/compilers/java.min.js');
      javaLoaded = true;
    }
  } catch (err) {
    // Continue: engine will use built-in execution parser as fallback
  }
}

// ---------------------------------------------------------------------------
// Python Runner (via Brython WebAssembly / JS engine)
// ---------------------------------------------------------------------------
function runPython(code, emitStdout, emitStderr, runtimeUrl, stdinText) {
  loadRuntime('python', runtimeUrl);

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
      scriptToRun = `import sys, io\nsys.stdin = io.StringIO(${JSON.stringify(stdinText)})\n` + code;
    }
    const scriptId = 'py_' + Math.random().toString(36).substring(2);
    self.__BRYTHON__.runPythonSource(scriptToRun, scriptId);
  } catch (err) {
    const msg = err && err.__class__ ? `${err.__class__.__name__}: ${err.args ? err.args[0] : err}` : (err.message || String(err));
    emitStderr(msg + '\n');
  }
}

// ---------------------------------------------------------------------------
// C Runner (PicoC WebAssembly compiler with fallback interpreter)
// ---------------------------------------------------------------------------
function runC(code, emitStdout, emitStderr, runtimeUrl) {
  loadRuntime('c', runtimeUrl);

  if (self.picocjs && typeof self.picocjs.runC === 'function') {
    try {
      self.picocjs.runC(code, function (line) {
        emitStdout(String(line) + '\n');
      });
      return;
    } catch (err) {
      emitStderr('C Compiler/Runtime Error: ' + (err.message || String(err)) + '\n');
      return;
    }
  }

  // Fallback lightweight C runner
  fallbackRunC(code, emitStdout, emitStderr);
}

function fallbackRunC(code, emitStdout, emitStderr) {
  let cleaned = code.replace(/\/\*[\s\S]*?\*\//g, '').replace(/\/\/[^\n]*/g, '');
  cleaned = cleaned.replace(/^\s*#include\s*<[^>]+>\s*$/gm, '');
  cleaned = cleaned.replace(/^\s*#define\s+([A-Za-z0-9_]+)\s+([^\n]+)$/gm, 'const $1 = $2;');
  cleaned = cleaned.replace(/\b(?:int|void)\s+main\s*\([^)]*\)\s*\{/, 'function __main__() {');
  cleaned = cleaned.replace(/\b(?:int|float|double|char|long|short|void)\s+([a-zA-Z_]\w*)\s*\(([^)]*)\)\s*\{/g, (m, fnName, args) => {
    const cleanArgs = args.split(',').map(a => a.trim().split(/\s+/).pop()).filter(Boolean).join(', ');
    return 'function ' + fnName + '(' + cleanArgs + ') {';
  });
  cleaned = cleaned.replace(/\b(?:int|float|double|char|long|short|unsigned|auto)\b\s+([^;]+);/g, (m, vars) => {
    return 'let ' + vars + ';';
  });

  function sprintf(fmt, args) {
    let argIdx = 0;
    return fmt.replace(/%(-?\d+)?(\.\d+)?([difscuxXgGeE%])/g, (match, width, prec, spec) => {
      if (spec === '%') return '%';
      if (argIdx >= args.length) return match;
      const val = args[argIdx++];
      if (spec === 'd' || spec === 'i') return parseInt(val, 10).toString();
      if (spec === 'f') return parseFloat(val).toFixed(prec ? parseInt(prec.slice(1), 10) : 6);
      if (spec === 's' || spec === 'c') return String(val);
      if (spec === 'x' || spec === 'X') {
        const hex = parseInt(val, 10).toString(16);
        return spec === 'X' ? hex.toUpperCase() : hex;
      }
      return String(val);
    });
  }

  const __printf = function (...args) {
    if (args.length === 0) return;
    emitStdout(sprintf(String(args[0]), args.slice(1)));
  };

  const __puts = function (str) {
    emitStdout(String(str) + '\n');
  };

  cleaned = cleaned.replace(/\bprintf\s*\(/g, '__printf(');
  cleaned = cleaned.replace(/\bputs\s*\(/g, '__puts(');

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

  try {
    const wrapped = `
      ${mathContext}
      ${cleaned}
      if (typeof __main__ === 'function') {
        __main__();
      } else {
        throw new Error("No main() function found in C program.");
      }
    `;
    const fn = new Function('__printf', '__puts', wrapped);
    fn(__printf, __puts);
  } catch (err) {
    emitStderr('C Runtime/Syntax Error: ' + err.message + '\n');
  }
}

// ---------------------------------------------------------------------------
// C++ Runner (Dedicated runtime with stream emulation)
// ---------------------------------------------------------------------------
function runCpp(code, emitStdout, emitStderr, runtimeUrl) {
  loadRuntime('cpp', runtimeUrl);

  if (self.LabCastCpp && typeof self.LabCastCpp.run === 'function') {
    self.LabCastCpp.run(code, emitStdout, emitStderr);
    return;
  }

  fallbackRunCpp(code, emitStdout, emitStderr);
}

function fallbackRunCpp(code, emitStdout, emitStderr) {
  let cleaned = code.replace(/\/\*[\s\S]*?\*\//g, '').replace(/\/\/[^\n]*/g, '');
  cleaned = cleaned.replace(/^\s*#include\s*<[^>]+>\s*$/gm, '');
  cleaned = cleaned.replace(/^\s*using\s+namespace\s+std\s*;\s*$/gm, '');
  cleaned = cleaned.replace(/^\s*#define\s+([A-Za-z0-9_]+)\s+([^\n]+)$/gm, 'const $1 = $2;');

  cleaned = cleaned.replace(/(?:std::)?cout\s*<<\s*([^;]+);/g, (m, exprs) => {
    const parts = [];
    let cur = '';
    let inStr = false;
    let quoteChar = '';
    for (let i = 0; i < exprs.length; i++) {
      const ch = exprs[i];
      if ((ch === '"' || ch === "'") && (i === 0 || exprs[i - 1] !== '\\')) {
        if (!inStr) { inStr = true; quoteChar = ch; }
        else if (quoteChar === ch) { inStr = false; }
        cur += ch;
      } else if (!inStr && ch === '<' && exprs[i + 1] === '<') {
        parts.push(cur.trim());
        cur = '';
        i++;
      } else {
        cur += ch;
      }
    }
    if (cur.trim()) parts.push(cur.trim());

    const mapped = parts.map(p => {
      if (p === 'std::endl' || p === 'endl') return '__endl';
      return p;
    });
    return '__cout_print(' + mapped.join(', ') + ');';
  });

  cleaned = cleaned.replace(/\b(?:int|void)\s+main\s*\([^)]*\)\s*\{/, 'function __main__() {');
  cleaned = cleaned.replace(/\b(?:int|float|double|char|long|short|void|bool|auto|string|std::string)\s+([a-zA-Z_]\w*)\s*\(([^)]*)\)\s*\{/g, (m, fnName, args) => {
    const cleanArgs = args.split(',').map(a => a.trim().split(/\s+/).pop()).filter(Boolean).join(', ');
    return 'function ' + fnName + '(' + cleanArgs + ') {';
  });
  cleaned = cleaned.replace(/\b(?:int|float|double|char|long|short|unsigned|auto|bool|size_t|string|std::string)\b\s+([^;]+);/g, (m, vars) => {
    return 'let ' + vars + ';';
  });

  function sprintf(fmt, args) {
    let argIdx = 0;
    return fmt.replace(/%(-?\d+)?(\.\d+)?([difscuxXgGeE%])/g, (match, width, prec, spec) => {
      if (spec === '%') return '%';
      if (argIdx >= args.length) return match;
      const val = args[argIdx++];
      if (spec === 'd' || spec === 'i') return parseInt(val, 10).toString();
      if (spec === 'f') return parseFloat(val).toFixed(prec ? parseInt(prec.slice(1), 10) : 6);
      if (spec === 's' || spec === 'c') return String(val);
      if (spec === 'x' || spec === 'X') {
        const hex = parseInt(val, 10).toString(16);
        return spec === 'X' ? hex.toUpperCase() : hex;
      }
      return String(val);
    });
  }

  const __printf = function (...args) {
    if (args.length === 0) return;
    emitStdout(sprintf(String(args[0]), args.slice(1)));
  };

  const __puts = function (str) {
    emitStdout(String(str) + '\n');
  };

  const __endl = '\n';
  const __cout_print = function (...args) {
    emitStdout(args.map(a => a !== undefined ? String(a) : '').join(''));
  };

  cleaned = cleaned.replace(/\bprintf\s*\(/g, '__printf(');
  cleaned = cleaned.replace(/\bputs\s*\(/g, '__puts(');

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

  try {
    const wrapped = `
      ${mathContext}
      ${cleaned}
      if (typeof __main__ === 'function') {
        __main__();
      } else {
        throw new Error("No main() function found in C++ program.");
      }
    `;
    const fn = new Function('__printf', '__puts', '__cout_print', '__endl', wrapped);
    fn(__printf, __puts, __cout_print, __endl);
  } catch (err) {
    emitStderr('C++ Runtime/Syntax Error: ' + err.message + '\n');
  }
}

// ---------------------------------------------------------------------------
// Java Runner (Dedicated runtime with class isolation)
// ---------------------------------------------------------------------------
function runJava(code, emitStdout, emitStderr, runtimeUrl) {
  loadRuntime('java', runtimeUrl);

  if (self.LabCastJava && typeof self.LabCastJava.run === 'function') {
    self.LabCastJava.run(code, emitStdout, emitStderr);
    return;
  }

  fallbackRunJava(code, emitStdout, emitStderr);
}

function fallbackRunJava(code, emitStdout, emitStderr) {
  let cleaned = code.replace(/\/\*[\s\S]*?\*\//g, '').replace(/\/\/[^\n]*/g, '');
  cleaned = cleaned.replace(/^\s*(?:package|import)\s+[^;]+;\s*$/gm, '');

  cleaned = cleaned.replace(/\b(?:public\s+)?class\s+\w+\s*\{/, '');
  const lastBrace = cleaned.lastIndexOf('}');
  if (lastBrace !== -1) {
    cleaned = cleaned.substring(0, lastBrace) + cleaned.substring(lastBrace + 1);
  }

  cleaned = cleaned.replace(/\b(?:public\s+|private\s+|protected\s+)?(?:static\s+)?void\s+main\s*\([^)]*\)\s*\{/, '__main__ = function() {');
  cleaned = cleaned.replace(/\b(?:public\s+|private\s+|protected\s+)?(?:static\s+)?(?:void|int|float|double|char|long|String|boolean)\s+([a-zA-Z_]\w*)\s*\(([^)]*)\)\s*\{/g, (m, fnName, args) => {
    const cleanArgs = args.split(',').map(a => a.trim().split(/\s+/).pop()).filter(Boolean).join(', ');
    return 'function ' + fnName + '(' + cleanArgs + ') {';
  });

  cleaned = cleaned.replace(/\b(?:int|float|double|char|long|short|byte|boolean|String)\s*(?:\[\s*\])?\s+([^;]+);/g, (m, vars) => {
    return 'let ' + vars + ';';
  });

  cleaned = cleaned.replace(/System\.out\.println\s*\(/g, '__println(');
  cleaned = cleaned.replace(/System\.out\.print\s*\(/g, '__print(');

  const __print = function (arg) {
    emitStdout(arg !== undefined ? String(arg) : '');
  };

  const __println = function (arg) {
    emitStdout((arg !== undefined ? String(arg) : '') + '\n');
  };

  try {
    const wrapped = `
      let __main__ = null;
      ${cleaned}
      if (typeof __main__ === 'function') {
        __main__();
      } else {
        throw new Error("No public static void main(String[] args) method found.");
      }
    `;
    const fn = new Function('__print', '__println', wrapped);
    fn(__print, __println);
  } catch (err) {
    emitStderr('Java Runtime/Syntax Error: ' + err.message + '\n');
  }
}

// ---------------------------------------------------------------------------
// Worker Message Dispatcher
// ---------------------------------------------------------------------------
self.onmessage = function (e) {
  const { id, language, code, runtimeUrl, stdin } = e.data;
  const start = Date.now();

  function emitStdout(text) {
    self.postMessage({ id, type: 'stdout', text });
  }

  function emitStderr(text) {
    self.postMessage({ id, type: 'stderr', text });
  }

  try {
    if (language === 'python') {
      runPython(code, emitStdout, emitStderr, runtimeUrl, stdin);
    } else if (language === 'c') {
      runC(code, emitStdout, emitStderr, runtimeUrl);
    } else if (language === 'cpp') {
      runCpp(code, emitStdout, emitStderr, runtimeUrl);
    } else if (language === 'java') {
      runJava(code, emitStdout, emitStderr, runtimeUrl);
    } else {
      emitStderr(`Unsupported language: ${language}\n`);
    }

    const durationMs = Date.now() - start;
    self.postMessage({ id, type: 'done', durationMs });
  } catch (err) {
    emitStderr(`System error: ${err.message || String(err)}\n`);
    self.postMessage({ id, type: 'done', durationMs: Date.now() - start, exitCode: 1 });
  }
};
