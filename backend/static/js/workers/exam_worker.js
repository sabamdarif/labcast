// SPDX-License-Identifier: MIT
// SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
// Compile and run exam code using offline engines inside the runner sandbox.

const send = self.postMessage.bind(self);
const encoder = new TextEncoder();
const decoder = new TextDecoder();
const outputLimit = 64 * 1024;
const vendor = "vendor/compilers/";
const diagnostics = [];
let stdout = "";
let stderr = "";
let assets;

function asset(name) {
  const bytes = assets[name];
  if (!bytes) throw new Error("Missing local runtime asset: " + name);
  return bytes;
}

function script(name, source = asset(name)) {
  return URL.createObjectURL(new Blob([source], {type: "text/javascript"}));
}

function output(text, fd) {
  if (fd === 1) stdout = (stdout + text).slice(0, outputLimit);
  if (fd === 2) stderr = (stderr + text).slice(0, outputLimit);
}

function consoleResult() {
  return {stdout, stderr};
}

function finish(status, message) {
  send({type: "done", result: {status, message, ...consoleResult()}});
}

function diagnostic(severity, message, line = null, column = null) {
  diagnostics.push({severity, message, line, column});
}

function runtimeError(error) {
  const message = String(error?.message || error);
  return {status: "runtime", message: message.slice(0, outputLimit), ...consoleResult()};
}

async function clang(job) {
  const path = vendor + "clang/";
  importScripts(script(path + "clang_runner.js"));
  const api = new self.ClangAPI({
    readBuffer: async (name) => asset(path + name),
    compileStreaming: async (name) => WebAssembly.compile(asset(path + name)),
    hostWrite: output,
  });
  await api.ready;
  send({type: "phase", phase: "compile"});
  const input = job.language === "c" ? "student.c" : "student.cpp";
  let source = job.source;
  const config = job.config;
  if (config) source += '\n#line 1 "exam-harness"\n' + self.ExamHarness.harness(job.language, config);
  api.clangCommonArgs.push(job.language === "c" ? "-std=c11" : "-std=c++17");
  api.clangCommonArgs.push("-fno-color-diagnostics", "-Werror=incompatible-pointer-types");
  try {
    await api.compile({input, contents: encoder.encode(source).buffer, obj: "student.o",
      lang: job.language === "c" ? "c" : "c++"});
    await api.link("student.o", "student.wasm");
  } catch (error) {
    diagnostic("error", String(stderr || error.message).trim());
  }
  const previous = diagnostics.splice(0);
  stderr = decoder.decode(Uint8Array.from(stderr, (char) => char.charCodeAt(0)));
  for (const line of stderr.split("\n")) {
    const located = /^([^:]+):(\d+):(\d+): (error|fatal error|warning|note): (.+)$/.exec(line);
    if (located && located[1] === input) {
      diagnostic(located[4].includes("error") ? "error" : located[4], located[5],
        Number(located[2]), Number(located[3]));
    } else if (located) {
      diagnostic(located[4].includes("error") ? "error" : located[4],
        "Exam entry point: " + located[5]);
    }
  }
  if (!diagnostics.some(({severity}) => severity === "error")) diagnostics.push(...previous);
  stderr = "";
  if (diagnostics.some(({severity}) => severity === "error") || job.compileOnly) return null;
  const compiled = await WebAssembly.compile(api.memfs.getFileContents("student.wasm"));
  return async (index) => {
    // A new memory filesystem prevents cases from sharing writable files.
    const oldFS = api.memfs;
    api.memfs = new oldFS.constructor({
      compileStreaming: async (name) => WebAssembly.compile(asset(path + name)),
      hostWrite: output, memfsFilename: "memfs",
    });
    await api.memfs.ready;
    const stdin = encoder.encode(job.stdin || "");
    let binary = "";
    for (const byte of stdin) binary += String.fromCharCode(byte);
    api.memfs.setStdinStr(binary);

    const decodeOutput = (value) => decoder.decode(Uint8Array.from(value, (char) => char.charCodeAt(0)));
    send({type: "phase", phase: "run"});
    let bytes;
    try {
      await api.run(compiled, "student.wasm", ...(config ? [String(index)] : []));
      if (config) {
        const result = api.memfs.getFileContents("labcast-result");
        if (result.length <= 512 * 1024) bytes = result.slice();
      }
    } finally {
      stdout = decodeOutput(stdout);
      stderr = decodeOutput(stderr);
      api.memfs = oldFS;
    }
    if (!config) return [];
    try {
      return self.ExamHarness.decode(bytes, config.outputs);
    } catch (error) {
      error.contract = true;
      throw error;
    }
  };
}

function javaModules() {
  const dir = vendor + "java21/";
  const sources = (name) => decoder.decode(asset(dir + name));
  const runner = script("", sources("runner/runner.js"));
  const wasi = script("", sources("runner/wasi-host.mjs"));
  const host = script("", sources("runner/runner-host.mjs")
    .replace("'./runner.js'", JSON.stringify(runner))
    .replace("'./wasi-host.mjs'", JSON.stringify(wasi)));
  return Promise.all([
    import(script(dir + "compiler/javac-host.mjs")),
    import(script(dir + "compiler/javac.wasm-runtime.js")),
    import(host),
  ]);
}

async function java(job) {
  const path = vendor + "java21/";
  const [{createJavac}, runtime, {createRunner}] = await javaModules();
  const compiler = await createJavac({
    wasm: asset(path + "compiler/javac.wasm"), sdk: asset(path + "compiler/java-base-sdk.bin"), runtime,
  });
  send({type: "phase", phase: "compile"});
  const config = job.config;
  const packageName = /(?:^|\n)\s*package\s+([\w.]+)\s*;/.exec(job.source)?.[1];
  if (packageName && config) {
    diagnostic("error", "Use the default Java package for tested questions.");
    return null;
  }
  const publicClass = /\bpublic\s+(?:(?:final|abstract|sealed)\s+)?(?:class|record|enum)\s+(\w+)/.exec(job.source)?.[1];
  const name = config ? self.ExamContract.className(config) : publicClass || "Main";
  const studentPath = (packageName ? packageName.replaceAll(".", "/") + "/" : "") + name + ".java";
  const files = [{path: studentPath, text: job.source}];
  if (config) files.push({path: "LabCastHarness.java", text: self.ExamHarness.harness("java", config)});
  const compiled = compiler.compile(files);
  for (const note of compiled.diagnostics) {
    const student = note.file?.endsWith(studentPath);
    diagnostic(note.kind === "error" ? "error" : note.kind?.includes("warning") ? "warning" : "note",
      student ? note.message : "Exam entry point: " + note.message,
      student ? note.line : null, student ? note.column : null);
  }
  if (!compiled.success) {
    if (!diagnostics.some(({severity}) => severity === "error")) diagnostic("error", "Java compilation failed.");
    return null;
  }
  if (job.compileOnly) return null;
  const runner = await createRunner({
    fetchAsset: async (name) => asset(path + "runner/" + name), freshInstance: true,
  });
  return async (index) => {
    send({type: "phase", phase: "run"});
    const result = await runner.run({
      classes: compiled.classes,
      mainClass: config ? "LabCastHarness" : (packageName ? packageName + "." : "") + name,
      stdin: job.stdin || "", args: config ? [String(index)] : [], outputLimit,
    });
    stdout = result.stdout;
    stderr = result.stderr;
    if (result.exitCode || result.error) throw new Error(result.error || "Java exited with code " + result.exitCode);
    if (!config) return [];
    try {
      return self.ExamHarness.decode(result.files["labcast-result"], config.outputs);
    } catch (error) {
      error.contract = true;
      throw error;
    }
  };
}

async function python(job) {
  const path = vendor + "pyodide/";
  importScripts(script(path + "pyodide.js"), script(path + "pyodide.asm.js"));
  const prefix = "https://exam-runtime.invalid/";
  self.fetch = async (url) => {
    const key = String(url);
    if (!key.startsWith(prefix)) throw new Error("Network access is unavailable.");
    const name = key.slice(prefix.length);
    return new Response(asset(path + name), {headers: {
      "Content-Type": name.endsWith(".wasm") ? "application/wasm" : "application/octet-stream",
    }});
  };
  async function create() {
    const py = await self.loadPyodide({indexURL: prefix, jsglobals: Object.create(null)});
    let stdin = encoder.encode(job.stdin || "");
    let position = 0;
    py.setStdin({read(buffer) {
      const segment = stdin.subarray(position, position + buffer.length);
      buffer.set(segment);
      position += segment.length;
      return segment.length;
    }});
    for (const [handler, fd] of [["setStdout", 1], ["setStderr", 2]]) {
      const utf8 = new TextDecoder();
      py[handler]({write(bytes) {
        output(utf8.decode(bytes, {stream: true}), fd);
        return bytes.length;
      }});
    }
    py.globals.set("labcast_source", job.source);
    return py;
  }
  let initial = await create();
  send({type: "phase", phase: "compile"});
  let compiled;
  try {
    compiled = initial.runPython(`
import marshal
marshal.dumps(compile(labcast_source, "student.py", "exec"))
`).toJs();
  } catch (error) {
    const message = String(error.message);
    const location = /File "student.py", line (\d+)\n[^\n]*\n( *\^)?/.exec(message);
    diagnostic("error", message.split("\n").filter(Boolean).at(-1),
      location ? Number(location[1]) : null,
      location?.[2] ? Math.max(1, location[2].length - 4) : null);
    return null;
  }
  if (job.compileOnly && job.config) {
    initial.globals.set("labcast_contract", JSON.stringify(job.config));
    const error = initial.runPython(`
import ast
import json

def inspect_starter():
    spec = json.loads(labcast_contract)
    body = ast.parse(labcast_source).body
    if spec["style"] != "function":
        cls = next((node for node in body if isinstance(node, ast.ClassDef)
                    and node.name == spec["class_name"]), None)
        if cls is None:
            return "Define class " + spec["class_name"] + " in the starter."
        body = cls.body
    if spec["style"] != "class":
        fn = next((node for node in body if isinstance(node, ast.FunctionDef)
                   and node.name == spec["call_name"]), None)
        if fn is None:
            return "Define " + spec["call_name"] + " in the starter."

inspect_starter()
`);
    if (error) diagnostic("error", error);
  }
  if (job.compileOnly) return null;
  const config = job.config;
  return async (index) => {
    const py = initial || await create();
    initial = null;
    send({type: "phase", phase: "run"});
    py.globals.set("labcast_bytes", compiled);
    py.globals.set("labcast_contract", JSON.stringify(config ? {
      style: config.style, class_name: config.class_name, call_name: config.call_name,
      constructor: config.constructor, arguments: config.arguments, outputs: config.outputs,
      cells: config.cases[index],
    } : null));
    const answer = py.runPython(`
import json
import linecache
import marshal
import sys
import traceback

def labcast_format_error(error):
    linecache.cache["student.py"] = (
        len(labcast_source), None, labcast_source.splitlines(True), "student.py",
    )
    seen = set()
    stack = [error]
    while stack:
        current = stack.pop()
        if current is None or id(current) in seen:
            continue
        seen.add(id(current))
        tb = current.__traceback__
        while tb is not None and tb.tb_frame.f_code.co_filename != "student.py":
            tb = tb.tb_next
        current.__traceback__ = tb
        stack.extend((current.__cause__, current.__context__))
        if isinstance(getattr(current, "exceptions", None), tuple):
            stack.extend(current.exceptions)
    return "".join(traceback.format_exception(error)).rstrip()

def labcast_run():
  try:
    spec = json.loads(labcast_contract)
    student = {"__name__": "__main__"}
    exec(marshal.loads(bytes(labcast_bytes)), student)
    if spec is None:
        return "[]"
    def args(group):
        return [spec["cells"][row["id"]] for row in spec[group]]
    import inspect
    def contract_error(message):
        return json.dumps({"contract_error": str(message)})
    target = student
    if spec["style"] != "function":
        ctor = student.get(spec["class_name"])
        try:
            if not isinstance(ctor, type):
                raise TypeError("Define class " + spec["class_name"] + ".")
            inspect.signature(ctor).bind(*args("constructor"))
        except (TypeError, ValueError) as error:
            return contract_error(error)
        target = ctor(*args("constructor"))
    if spec["style"] == "class":
        try:
            values = [getattr(target, row["name"]) for row in spec["outputs"]]
        except AttributeError as error:
            return contract_error(error)
    else:
        fn = target.get(spec["call_name"]) if spec["style"] == "function" else getattr(target, spec["call_name"], None)
        try:
            if not callable(fn):
                raise TypeError("Define " + spec["call_name"] + " as a callable.")
            inspect.signature(fn).bind(*args("arguments"))
        except (TypeError, ValueError) as error:
            return contract_error(error)
        returned = fn(*args("arguments"))
        if len(spec["outputs"]) == 1:
            values = [returned]
        elif isinstance(returned, tuple):
            values = list(returned)
        else:
            return contract_error("Return a tuple containing each output.")
    def valid(value, kind):
        if kind.endswith("[]"):
            return type(value) is list and len(value) <= 256 and all(valid(v, kind[:-2]) for v in value)
        return {"int": type(value) is int and -(2**31) <= value < 2**31,
                "float": type(value) in (float, int), "bool": type(value) is bool,
                "text": type(value) is str and len(value.encode("utf-8", "replace")) <= 8192}[kind]
    if len(values) != len(spec["outputs"]) or not all(valid(v, row["type"]) for v, row in zip(values, spec["outputs"])):
        return contract_error("The returned values do not match the configured types.")
    try:
        result = json.dumps(values, allow_nan=False)
        if len(result) > 512 * 1024:
            return contract_error("The typed result exceeds the output limit.")
        return result
    except ValueError as error:
        return contract_error(error)
  except BaseException as error:
    return json.dumps({"runtime_error": labcast_format_error(error)})

try:
    labcast_answer = labcast_run()
finally:
    for stream in (sys.__stdout__, sys.__stderr__):
        if stream is not None and not stream.closed:
            stream.flush()

labcast_answer
`);
    const result = JSON.parse(answer);
    if (result?.contract_error) {
      const error = new Error(result.contract_error);
      error.contract = true;
      throw error;
    }
    if (result && "runtime_error" in result) {
      throw new Error(result.runtime_error);
    }
    return result;
  };
}

self.onmessage = async ({data}) => {
  const {job} = data;
  assets = data.assets;
  try {
    importScripts(script("js/exam_contract.js"), script("js/workers/exam_harness.js"));
    if (job.compileOnly && job.config) job.config = {...job.config, cases: [],
      arguments: job.config.style === "class" ? [] : job.config.arguments,
      constructor: job.config.style === "function" ? [] : job.config.constructor,
    };
    if (job.consoleCases?.length) job.stdin = job.consoleCases[0].stdin;
    const execute = await ({python, c: clang, cpp: clang, java})[job.language](job);
    send({type: "diagnostics", diagnostics});
    if (diagnostics.some(({severity}) => severity === "error")) {
      finish("compile", "Fix the compiler errors and run again.");
      return;
    }
    if (job.compileOnly) {
      finish("compiled");
      return;
    }
    if (job.consoleCases?.length) {
      let passed = true;
      for (const [index, test] of job.consoleCases.entries()) {
        stdout = "";
        stderr = "";
        job.stdin = test.stdin;
        send({type: "phase", phase: "setup"});
        let result;
        try {
          await execute(index);
          const normalize = (value) => value.replace(/\r\n/g, "\n").trim();
          const actual = normalize(stdout);
          const expected = normalize(test.expected);
          let matched = actual === expected;
          if (!matched) {
            try {
              matched = JSON.stringify(JSON.parse(actual)) === JSON.stringify(JSON.parse(expected));
            } catch {}
          }
          result = {status: matched ? "passed" : "failed"};
        } catch (error) {
          result = runtimeError(error);
        }
        if (result.status !== "passed") passed = false;
        send({type: "case", result: {index, ...consoleResult(), ...result}});
      }
      finish(passed ? "passed" : "failed");
      return;
    }
    if (!job.config) {
      stdout = "";
      stderr = "";
      try {
        await execute(0);
        finish("ran");
      } catch (error) {
        finish("runtime", runtimeError(error).message);
      }
      return;
    }
    let passed = true;
    for (const [index, cells] of job.config.cases.entries()) {
      send({type: "phase", phase: "setup"});
      stdout = "";
      stderr = "";
      let result;
      try {
        const actual = await execute(index);
        const expected = job.config.outputs.map(({id}) => cells[id]);
        const valid = actual.length === expected.length
          && job.config.outputs.every(({type}, i) => self.ExamContract.valid(actual[i], type));
        if (!valid) result = {status: "contract", message: "The result does not match the configured types."};
        else result = {status: job.config.outputs.every(({type}, i) =>
          self.ExamContract.equal(actual[i], expected[i], type)) ? "passed" : "failed", actual};
      } catch (error) {
        result = error.contract ? {status: "contract", message: error.message} : runtimeError(error);
      }
      if (result.status !== "passed") passed = false;
      send({type: "case", result: {index, ...consoleResult(), ...result}});
    }
    finish(passed ? "passed" : "failed");
  } catch (error) {
    finish("unavailable", String(error?.message || error).slice(0, 2000));
  }
};
