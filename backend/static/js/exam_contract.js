// SPDX-License-Identifier: MIT
// SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
// Native type spellings, generated starters, and typed value comparisons.

(() => {
  const types = {
    python: {int: "int", float: "float", bool: "bool", text: "str"},
    c: {int: "int32_t", float: "double", bool: "bool", text: "const char *"},
    cpp: {int: "int32_t", float: "double", bool: "bool", text: "std::string"},
    java: {int: "int", float: "double", bool: "boolean", text: "String"},
  };

  function type(language, kind) {
    const scalar = types[language][kind?.replace(/\[\]$/, "")] || types[language].int;
    if (!kind?.endsWith("[]")) return scalar;
    return {
      python: "list[" + scalar + "]", c: "const " + scalar + " *",
      cpp: "std::vector<" + scalar + ">", java: scalar + "[]",
    }[language];
  }

  function validScalar(value, kind) {
    if (kind === "int") return Number.isInteger(value) && value >= -2147483648 && value <= 2147483647;
    if (kind === "float") return Number.isFinite(value);
    if (kind === "bool") return typeof value === "boolean";
    return kind === "text" && typeof value === "string" && !value.includes("\0") && !/[\uD800-\uDFFF]/u.test(value) && new TextEncoder().encode(value).length <= 8192;
  }

  function valid(value, kind) {
    return kind.endsWith("[]") ? Array.isArray(value) && value.length <= 256
      && value.every((item) => validScalar(item, kind.slice(0, -2))) : validScalar(value, kind);
  }

  function parseCell(raw, kind) {
    try {
      const value = kind === "text" ? raw : JSON.parse(raw);
      if (kind === "int" && !/^-?(?:0|[1-9][0-9]*)$/.test(raw.trim())) return {valid: false};
      return {valid: valid(value, kind), value};
    } catch (_) {
      return {valid: false};
    }
  }

  function equal(actual, expected, kind) {
    if (!valid(actual, kind)) return false;
    if (kind.endsWith("[]")) return actual.length === expected.length
      && actual.every((item, index) => equal(item, expected[index], kind.slice(0, -2)));
    if (kind !== "float") return actual === expected;
    return Math.abs(actual - expected) <= Math.max(1e-9, 1e-9 * Math.max(Math.abs(actual), Math.abs(expected)));
  }

  const name = (value, fallback) => /^[A-Za-z][A-Za-z0-9_]*$/.test(value) ? value : fallback;
  const className = (config) => name(config.class_name, "Solution");
  const callName = (config) => name(config.call_name, "solve");
  const fieldName = (row, index) => name(row.name, "value" + (index + 1));
  function params(language, rows) {
    return rows.map((row, index) => {
      const id = fieldName(row, index);
      const native = type(language, row.type);
      if (language === "python") return id + ": " + native;
      if (language === "c" && row.type.endsWith("[]")) return native + id + ", size_t " + id + "_len";
      return native + " " + id;
    }).join(", ") || (language === "c" ? "void" : "");
  }

  function returnType(language, outputs) {
    if (outputs.length <= 1) return type(language, outputs[0]?.type);
    if (language === "python") return "tuple[" + outputs.map((row) => type(language, row.type)).join(", ") + "]";
    return "LabCastResult";
  }

  function placeholder(language, kind) {
    if (kind.endsWith("[]")) return language === "python" ? "[]" : language === "java" ? "new " + type(language, kind).replace("[]", "[0]") : "{}";
    if (kind === "text") return '""';
    if (kind === "bool") return language === "python" ? "False" : "false";
    return "0";
  }

  const plain = {
    python: "# Write your program here.\n",
    c: "#include <stdio.h>\n\nint main(void) {\n    return 0;\n}\n",
    cpp: "#include <iostream>\n\nint main() {\n    return 0;\n}\n",
    java: "public class Main {\n    public static void main(String[] args) {\n    }\n}\n",
  };
  const nativeHeaders = {
    c: "#include <stdbool.h>\n#include <stddef.h>\n#include <stdint.h>\n",
    cpp: "#include <cstdint>\n#include <string>\n#include <vector>\n",
  };

  function starter(language, config) {
    if (!config?.style) return plain[language];
    const cls = className(config);
    const fn = callName(config);
    const fields = config.outputs;
    const method = config.style === "method";
    const onlyClass = config.style === "class";
    const result = returnType(language, fields);
    if (language === "python") {
      const lines = [];
      if (config.style !== "function") {
        lines.push("class " + cls + ":");
        const args = params(language, config.constructor);
        lines.push("    def __init__(self" + (args ? ", " + args : "") + "):");
        if (onlyClass && fields.length) fields.forEach((row, index) => lines.push(
          "        self." + fieldName(row, index) + ": " + type(language, row.type)
          + " = " + placeholder(language, row.type),
        ));
        else lines.push("        pass");
        if (method) lines.push("");
      }
      if (!onlyClass) {
        const indent = method ? "    " : "";
        const args = params(language, config.arguments);
        lines.push(indent + "def " + fn + "(" + (method ? "self" + (args ? ", " : "") : "") + args + ") -> " + result + ":");
        lines.push(indent + "    raise NotImplementedError");
      }
      return lines.join("\n") + "\n";
    }
    const java = language === "java";
    const lines = nativeHeaders[language] ? [nativeHeaders[language]] : [];
    if (!onlyClass && fields.length > 1) {
      lines.push(java ? "class LabCastResult {" : language === "c" ? "typedef struct {" : "struct LabCastResult {");
      fields.forEach((row, index) => lines.push("    " + type(language, row.type) + " " + fieldName(row, index) + ";"));
      lines.push(java ? "}" : language === "c" ? "} LabCastResult;" : "};", "");
    }
    if (config.style !== "function") {
      lines.push((java ? "public " : "") + "class " + cls + " {");
      if (!java) lines.push("public:");
      if (onlyClass) fields.forEach((row, index) => lines.push(
        "    " + (java ? "public " : "") + type(language, row.type) + " " + fieldName(row, index) + ";",
      ));
      lines.push("    " + (java ? "public " : "") + cls + "(" + params(language, config.constructor) + ") {");
      if (onlyClass) fields.forEach((row, index) => lines.push(
        "        " + (java ? "this." : "this->") + fieldName(row, index)
        + " = " + placeholder(language, row.type) + ";",
      ));
      lines.push("    }");
    }
    if (!onlyClass) {
      const indent = method ? "    " : "";
      lines.push(indent + (java ? "public " : "") + result + " " + fn + "(" + params(language, config.arguments) + ") {");
      const value = fields.length > 1
        ? java ? "new LabCastResult()" : language === "c" ? "(LabCastResult){0}" : "{}"
        : placeholder(language, fields[0]?.type || "int");
      lines.push(indent + "    return " + value + ";", indent + "}");
    }
    if (config.style !== "function") lines.push(java ? "}" : "};");
    return lines.join("\n") + "\n";
  }

  globalThis.ExamContract = {type, params, valid, equal, parseCell, starter, className, callName, fieldName};
})();
