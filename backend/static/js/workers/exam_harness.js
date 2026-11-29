// SPDX-License-Identifier: MIT
// SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
// Compile native entry points and marshal typed results through a virtual file.

(() => {
  const {type, params, className, callName, fieldName} = self.ExamContract;
  const text = new TextEncoder();

  function literal(language, kind, value) {
    if (kind.endsWith("[]")) {
      const native = type(language, kind);
      const children = value.map((item) => literal(language, kind.slice(0, -2), item)).join(", ");
      if (language === "c") {
        const scalar = type(language, kind.slice(0, -2));
        return ["(" + scalar + "[]){" + (children || "0") + "}", String(value.length)];
      }
      return (language === "java" ? "new " : "") + native + "{" + children + "}";
    }
    if (kind === "text") {
      const bytes = Array.from(text.encode(value));
      if (language === "java") {
        const base64 = btoa(String.fromCharCode(...bytes));
        return 'new java.lang.String(java.util.Base64.getDecoder().decode("' + base64
          + '"), java.nio.charset.StandardCharsets.UTF_8)';
      }
      const escaped = '"' + bytes.map((byte) => "\\" + byte.toString(8).padStart(3, "0")).join("") + '"';
      return language === "cpp" ? "std::string(" + escaped + ", " + bytes.length + ")" : escaped;
    }
    if (kind === "float") return Number(value).toExponential(17);
    return String(value);
  }

  function nativeValue(language, kind, expression, index) {
    if (language === "java") {
      // Type arguments let javac check the value before overload resolution can widen it.
      const expected = {int: "Integer", float: "Double", bool: "Boolean", text: "String"};
      const native = kind.endsWith("[]") ? type(language, kind) : expected[kind];
      return "labcast_write(LabCastHarness.<" + native + ">labcast_value(" + expression + "));";
    }
    if (!kind.endsWith("[]")) return "labcast_write(" + expression + ");";
    const temporary = "labcast_list_" + index;
    return "{ auto " + temporary + " = " + expression + "; std::fprintf(labcast_file, \"%zu\\n\", "
      + temporary + ".size()); if (" + temporary + ".size() <= 256) for (auto labcast_item : "
      + temporary + ") labcast_write(static_cast<" + type(language, kind.slice(0, -2)) + ">(labcast_item)); }";
  }

  const commonC = `
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include <stdbool.h>
#include <stdint.h>
static FILE *labcast_file;
static void labcast_int(int32_t value) { fprintf(labcast_file, "%d\\n", (int)value); }
static void labcast_float(double value) { fprintf(labcast_file, "%.17g\\n", value); }
static void labcast_bool(bool value) { fprintf(labcast_file, "%s\\n", value ? "true" : "false"); }
static void labcast_text(const char *value) {
  if (!value) { fputs("-1\\n", labcast_file); return; }
  size_t size = 0;
  while (size <= 8192 && value[size]) size++;
  fprintf(labcast_file, "%zu\\n", size);
  if (size <= 8192) fwrite(value, 1, size, labcast_file);
}
`;
  const cpp = `
#include <cstdio>
#include <string>
#include <type_traits>
static void labcast_write(int32_t value) { labcast_int(value); }
static void labcast_write(double value) { labcast_float(value); }
static void labcast_write(bool value) { labcast_bool(value); }
static void labcast_write(const std::string &value) {
  std::fprintf(labcast_file, "%zu\\n", value.size());
  if (value.size() <= 8192) std::fwrite(value.data(), 1, value.size(), labcast_file);
}
`;
  const java = `
class LabCastHarness {
  static java.io.PrintStream labcast_file;
  static <T> T labcast_value(T value) { return value; }
  static void labcast_write(int value) { labcast_file.println(value); }
  static void labcast_write(double value) { labcast_file.println(value); }
  static void labcast_write(boolean value) { labcast_file.println(value); }
  static void labcast_write(String value) {
    if (value == null) { labcast_file.println(-1); return; }
    byte[] bytes = value.getBytes(java.nio.charset.StandardCharsets.UTF_8);
    labcast_file.println(bytes.length);
    if (bytes.length <= 8192) labcast_file.write(bytes, 0, bytes.length);
  }
`;
  const javaArrays = ["int", "double", "boolean", "String"].map((kind) => `
  static void labcast_write(${kind}[] values) {
    if (values == null) { labcast_file.println(-1); return; }
    labcast_file.println(values.length);
    if (values.length <= 256) for (${kind} value : values) labcast_write(value);
  }`).join("\n");

  function harness(language, config) {
    const isJava = language === "java";
    const isC = language === "c";
    const isClass = config.style !== "function";
    const onlyClass = config.style === "class";
    const cls = className(config);
    const fn = callName(config);
    const outputs = config.outputs;
    const compileDefaults = (row) => row.type.endsWith("[]") ? [] :
      ({text: "", bool: false, float: 0, int: 0})[row.type];
    const cases = config.cases?.length ? config.cases : [Object.fromEntries(
      [...config.constructor, ...config.arguments].map((row) => [row.id, compileDefaults(row)]),
    )];
    const callArgs = (rows, cells) => rows.flatMap(
      (row) => literal(language, row.type, cells[row.id]),
    ).join(", ");
    const branches = cases.map((cells, index) => {
      const lines = [isJava ? "static void labcast_case_" + index + "() throws Exception {" :
        "case " + index + ": {"];
      if (isClass) {
        const ctor = callArgs(config.constructor, cells);
        lines.push(cls + " labcast_instance " + (isJava ? "= new " + cls + "(" + ctor + ")" :
          "{" + ctor + "}") + ";");
      }
      let prefix = "labcast_instance.";
      let singleResult = "labcast_result";
      if (!onlyClass) {
        const call = (isClass ? prefix : "") + fn + "(" + callArgs(config.arguments, cells) + ")";
        const result = outputs.length === 1 ? type(language, outputs[0].type) : "LabCastResult";
        if (language === "cpp") {
          lines.push("static_assert(std::is_same<decltype(" + call + "), " + result
            + ">::value, \"Return the configured result type\");");
        }
        if (isJava && outputs.length === 1) singleResult = call;
        else lines.push(result + " labcast_result = " + call + ";");
        prefix = outputs.length === 1 ? "" : "labcast_result.";
      }
      outputs.forEach((row, idx) => {
        const expression = prefix ? prefix + fieldName(row, idx) : singleResult;
        if (language === "cpp" && prefix) {
          lines.push("static_assert(std::is_same<decltype(" + expression + "), "
            + type(language, row.type) + ">::value, \"Use the configured field type\");");
        }
        if (isC && prefix) {
          const expected = row.type === "text" ? "const char *: 1, char *" : type(language, row.type);
          lines.push("_Static_assert(_Generic((" + expression + "), " + expected
            + ": 1, default: 0), \"Use the configured field type\");");
        }
        lines.push(isC ? "labcast_" + row.type + "(" + expression + ");" :
          nativeValue(language, row.type, expression, idx));
      });
      if (!isJava) lines.push("break;");
      lines.push("}");
      return lines.join("\n");
    }).join("\n");
    const dispatch = cases.map((_, index) => "case " + index + ": labcast_case_" + index + "(); break;");
    if (isJava) return java + javaArrays + "\n" + branches + `
  public static void main(String[] args) throws Exception {
    try (java.io.PrintStream stream = new java.io.PrintStream("labcast-result", "UTF-8")) {
      labcast_file = stream;
      switch (Integer.parseInt(args[0])) {
` + dispatch.join("\n") + "\n      }\n    }\n  }\n}\n";
    const declaredReturn = outputs.length === 1 ? type(language, outputs[0].type) : "LabCastResult";
    const declaration = isC ? declaredReturn + " " + fn + "(" + params(language, config.arguments) + ");\n" : cpp;
    return commonC + declaration + `
int main(int argc, char **argv) {
  if (argc != 2) return 2;
  labcast_file = fopen("labcast-result", "w");
  if (!labcast_file) return 3;
  switch (atoi(argv[1])) {
` + branches + "\n  }\n  return fclose(labcast_file);\n}\n";
  }

  function decode(bytes, outputs) {
    if (!bytes?.length || bytes.length > 512 * 1024) throw new Error("The entry point did not return the expected values.");
    const utf8 = new TextDecoder("utf-8", {fatal: true, ignoreBOM: true});
    let offset = 0;
    function line() {
      const next = bytes.indexOf(10, offset);
      if (next < 0 || next - offset > 100) throw new Error("Invalid result.");
      const value = utf8.decode(bytes.subarray(offset, next)).replace(/\r$/, "");
      offset = next + 1;
      return value;
    }
    function read(kind) {
      const value = line();
      if (kind.endsWith("[]")) {
        const count = Number(value);
        if (!Number.isInteger(count) || count < 0 || count > 256) throw new Error("Invalid list result.");
        return Array.from({length: count}, () => read(kind.slice(0, -2)));
      }
      if (kind === "text") {
        const size = Number(value);
        if (!Number.isInteger(size) || size < 0 || size > 8192 || offset + size > bytes.length) {
          throw new Error("Invalid text result.");
        }
        const decoded = utf8.decode(bytes.subarray(offset, offset + size));
        offset += size;
        return decoded;
      }
      return JSON.parse(value);
    }
    const result = outputs.map((row) => read(row.type));
    if (offset !== bytes.length) throw new Error("Unexpected extra result data.");
    return result;
  }

  self.ExamHarness = {harness, decode};
})();
