// SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
// Client-side code runner Web Worker for student Python, C, and Java programs.
// Executes in an isolated thread off the UI loop with stdout/stderr streaming.

/* global importScripts, __BRYTHON__ */

let brythonLoaded = false;

function loadBrython() {
  if (brythonLoaded) return;
  try {
    importScripts('/static/vendor/runners/brython.min.js');
    if (typeof self.brython === 'function') {
      self.brython({ debug: 1, indexedDB: false });
    }
    brythonLoaded = true;
  } catch (err) {
    throw new Error('Failed to load Python in-browser runtime: ' + err.message);
  }
}

// ---------------------------------------------------------------------------
// Python Runner (via Brython)
// ---------------------------------------------------------------------------
function runPython(code, emitStdout, emitStderr) {
  loadBrython();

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
    const scriptId = 'py_' + Math.random().toString(36).substring(2);
    self.__BRYTHON__.runPythonSource(code, scriptId);
  } catch (err) {
    const msg = err && err.__class__ ? `${err.__class__.__name__}: ${err.args ? err.args[0] : err}` : (err.message || String(err));
    emitStderr(msg + '\n');
  }
}

// ---------------------------------------------------------------------------
// C Runner (In-browser lightweight C interpreter)
// ---------------------------------------------------------------------------
function runC(code, emitStdout, emitStderr) {
  let cleaned = code.replace(/\/\*[\s\S]*?\*\//g, '').replace(/\/\/[^\n]*/g, '');
  cleaned = cleaned.replace(/^\s*#include\s*<[^>]+>\s*$/gm, '');
  cleaned = cleaned.replace(/^\s*#define\s+([A-Za-z0-9_]+)\s+([^\n]+)$/gm, 'const $1 = $2;');

  // Match main function: int main(...) or void main(...)
  cleaned = cleaned.replace(/\b(?:int|void)\s+main\s*\([^)]*\)\s*\{/, 'function __main__() {');

  // Match other functions: return_type func_name(args) { ... }
  cleaned = cleaned.replace(/\b(?:int|float|double|char|long|short|void)\s+([a-zA-Z_]\w*)\s*\(([^)]*)\)\s*\{/g, (m, fnName, args) => {
    const cleanArgs = args.split(',').map(a => a.trim().split(/\s+/).pop()).filter(Boolean).join(', ');
    return 'function ' + fnName + '(' + cleanArgs + ') {';
  });

  // Convert variable declarations: int x = 5; or int a, b;
  cleaned = cleaned.replace(/\b(?:int|float|double|char|long|short|unsigned|auto)\b\s+([^;]+);/g, (m, vars) => {
    return 'let ' + vars + ';';
  });

  // Printf format parser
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
// C++ Runner (In-browser lightweight C++ interpreter)
// ---------------------------------------------------------------------------
function runCpp(code, emitStdout, emitStderr) {
  let cleaned = code.replace(/\/\*[\s\S]*?\*\//g, '').replace(/\/\/[^\n]*/g, '');
  cleaned = cleaned.replace(/^\s*#include\s*<[^>]+>\s*$/gm, '');
  cleaned = cleaned.replace(/^\s*using\s+namespace\s+std\s*;\s*$/gm, '');
  cleaned = cleaned.replace(/^\s*#define\s+([A-Za-z0-9_]+)\s+([^\n]+)$/gm, 'const $1 = $2;');

  // Match cout << ... << endl;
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

  // Match main function: int main(...) or void main(...)
  cleaned = cleaned.replace(/\b(?:int|void)\s+main\s*\([^)]*\)\s*\{/, 'function __main__() {');

  // Match other functions: return_type func_name(args) { ... }
  cleaned = cleaned.replace(/\b(?:int|float|double|char|long|short|void|bool|auto|string|std::string)\s+([a-zA-Z_]\w*)\s*\(([^)]*)\)\s*\{/g, (m, fnName, args) => {
    const cleanArgs = args.split(',').map(a => a.trim().split(/\s+/).pop()).filter(Boolean).join(', ');
    return 'function ' + fnName + '(' + cleanArgs + ') {';
  });

  // Convert variable declarations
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
// Java Runner (In-browser lightweight Java interpreter)
// ---------------------------------------------------------------------------
function runJava(code, emitStdout, emitStderr) {
  let cleaned = code.replace(/\/\*[\s\S]*?\*\//g, '').replace(/\/\/[^\n]*/g, '');
  cleaned = cleaned.replace(/^\s*(?:package|import)\s+[^;]+;\s*$/gm, '');

  // Strip public class Name { ... } wrapper
  cleaned = cleaned.replace(/\b(?:public\s+)?class\s+\w+\s*\{/, '');
  const lastBrace = cleaned.lastIndexOf('}');
  if (lastBrace !== -1) {
    cleaned = cleaned.substring(0, lastBrace) + cleaned.substring(lastBrace + 1);
  }

  // Match main method: public static void main(String[] args)
  cleaned = cleaned.replace(/\b(?:public\s+|private\s+|protected\s+)?(?:static\s+)?void\s+main\s*\([^)]*\)\s*\{/, '__main__ = function() {');

  // Match other methods: public static int add(int a, int b) { ... }
  cleaned = cleaned.replace(/\b(?:public\s+|private\s+|protected\s+)?(?:static\s+)?(?:void|int|float|double|char|long|String|boolean)\s+([a-zA-Z_]\w*)\s*\(([^)]*)\)\s*\{/g, (m, fnName, args) => {
    const cleanArgs = args.split(',').map(a => a.trim().split(/\s+/).pop()).filter(Boolean).join(', ');
    return 'function ' + fnName + '(' + cleanArgs + ') {';
  });

  // Convert variable declarations: int x = 5; or String s = "abc";
  cleaned = cleaned.replace(/\b(?:int|float|double|char|long|short|byte|boolean|String)\s*(?:\[\s*\])?\s+([^;]+);/g, (m, vars) => {
    return 'let ' + vars + ';';
  });

  // System.out.println / print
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
  const { id, language, code } = e.data;
  const start = Date.now();

  function emitStdout(text) {
    self.postMessage({ id, type: 'stdout', text });
  }

  function emitStderr(text) {
    self.postMessage({ id, type: 'stderr', text });
  }

  try {
    if (language === 'python') {
      runPython(code, emitStdout, emitStderr);
    } else if (language === 'c') {
      runC(code, emitStdout, emitStderr);
    } else if (language === 'cpp') {
      runCpp(code, emitStdout, emitStderr);
    } else if (language === 'java') {
      runJava(code, emitStdout, emitStderr);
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
