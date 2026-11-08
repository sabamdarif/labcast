// SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
// Canonical type maps, starter presets, and boilerplate generators for coding challenges.
// Shared by exam builder, student exam workspace, and live broadcast questioning.

(function (root, factory) {
  if (typeof module === "object" && module.exports) {
    module.exports = factory();
  } else {
    root.LabCastTypes = factory();
  }
})(typeof self !== "undefined" ? self : this, function () {
  const CANONICAL_TYPES = {
    void: { c: "void", cpp: "void", java: "void", python: "void" },
    int: { c: "int", cpp: "int", java: "int", python: "int" },
    str: { c: "char*", cpp: "string", java: "String", python: "str" },
    bool: { c: "bool", cpp: "bool", java: "boolean", python: "bool" },
    float: { c: "double", cpp: "double", java: "double", python: "float" },
    "list[int]": {
      c: "int*",
      cpp: "vector<int>",
      java: "int[]",
      python: "list[int]",
    },
    "list[str]": {
      c: "char**",
      cpp: "vector<string>",
      java: "String[]",
      python: "list[str]",
    },
    "list[list[int]]": {
      c: "int**",
      cpp: "vector<vector<int>>",
      java: "int[][]",
      python: "list[list[int]]",
    },
  };

  const FRIENDLY_TYPES = [
    { value: "int", label: "Number (int)" },
    { value: "float", label: "Decimal (float)" },
    { value: "str", label: "Text (string)" },
    { value: "bool", label: "True / False (bool)" },
    { value: "list[int]", label: "List of Numbers (array)" },
    { value: "list[str]", label: "List of Text" },
    { value: "list[list[int]]", label: "2D Matrix of Numbers" },
  ];

  const STARTER_PRESETS = {
    add_numbers: {
      title: "Add Two Numbers",
      fnName: "add",
      retType: "int",
      params: [
        { name: "a", type: "int" },
        { name: "b", type: "int" },
      ],
      description:
        "Write a function `add(a, b)` that returns the sum of two integers.\n\n### Example 1:\n**Input:** a = 5, b = 7\n**Output:** 12",
      testCases: [
        {
          input_params: { a: "5", b: "7" },
          input_data: "",
          expected_output: "12",
          is_hidden: false,
        },
        {
          input_params: { a: "-3", b: "8" },
          input_data: "",
          expected_output: "5",
          is_hidden: false,
        },
      ],
    },
    array_sum: {
      title: "Array Sum",
      fnName: "sumArray",
      retType: "int",
      params: [{ name: "nums", type: "list[int]" }],
      description:
        "Write a function `sumArray(nums)` that returns the sum of all elements in the array `nums`.\n\n### Example 1:\n**Input:** nums = [1, 2, 3, 4, 5]\n**Output:** 15",
      testCases: [
        {
          input_params: { nums: "[1, 2, 3, 4, 5]" },
          input_data: "",
          expected_output: "15",
          is_hidden: false,
        },
        {
          input_params: { nums: "[10, -2, 5]" },
          input_data: "",
          expected_output: "13",
          is_hidden: false,
        },
      ],
    },
    two_sum: {
      title: "Two Sum",
      fnName: "twoSum",
      retType: "list[int]",
      params: [
        { name: "nums", type: "list[int]" },
        { name: "target", type: "int" },
      ],
      description:
        "Given an array of integers `nums` and an integer `target`, return indices of the two numbers such that they add up to `target`.\n\n### Example 1:\n**Input:** nums = [2, 7, 11, 15], target = 9\n**Output:** [0, 1]",
      testCases: [
        {
          input_params: { nums: "[2, 7, 11, 15]", target: "9" },
          input_data: "",
          expected_output: "[0, 1]",
          is_hidden: false,
        },
        {
          input_params: { nums: "[3, 2, 4]", target: "6" },
          input_data: "",
          expected_output: "[1, 2]",
          is_hidden: false,
        },
      ],
    },
    palindrome: {
      title: "Valid Palindrome",
      fnName: "isPalindrome",
      retType: "bool",
      params: [{ name: "s", type: "str" }],
      description:
        'Given a string `s`, return `true` if it is a palindrome, or `false` otherwise.\n\n### Example 1:\n**Input:** s = "racecar"\n**Output:** true',
      testCases: [
        {
          input_params: { s: '"racecar"' },
          input_data: "",
          expected_output: "true",
          is_hidden: false,
        },
        {
          input_params: { s: '"hello"' },
          input_data: "",
          expected_output: "false",
          is_hidden: false,
        },
      ],
    },
  };

  function toCanonicalType(typeStr) {
    const t = (typeStr || "").trim();
    if (!t || t === "void" || t === "None") return "void";
    if (t === "int") return "int";
    if (
      t === "str" ||
      t === "string" ||
      t === "String" ||
      t === "char*" ||
      t === "char *"
    )
      return "str";
    if (t === "bool" || t === "boolean") return "bool";
    if (t === "float" || t === "double") return "float";
    if (
      t === "list[int]" ||
      t === "int*" ||
      t === "int *" ||
      t === "int[]" ||
      t === "vector<int>"
    )
      return "list[int]";
    if (
      t === "list[str]" ||
      t === "char**" ||
      t === "char **" ||
      t === "String[]" ||
      t === "vector<string>"
    )
      return "list[str]";
    if (
      t === "list[list[int]]" ||
      t === "int[][]" ||
      t === "int**" ||
      t === "vector<vector<int>>"
    )
      return "list[list[int]]";
    return t;
  }

  function fromCanonicalType(canonicalType, lang) {
    const c = toCanonicalType(canonicalType);
    if (CANONICAL_TYPES[c] && CANONICAL_TYPES[c][lang]) {
      return CANONICAL_TYPES[c][lang];
    }
    return canonicalType || "void";
  }

  function mapCppType(pyType) {
    const t = (pyType || "").trim();
    if (t === "int") return "int";
    if (t === "str") return "string";
    if (t === "bool") return "bool";
    if (t === "float") return "double";
    if (t === "list[int]") return "vector<int>";
    if (t === "list[str]") return "vector<string>";
    if (t === "list[list[int]]") return "vector<vector<int>>";
    if (t === "void" || !t) return "void";
    return t;
  }

  function mapJavaType(pyType) {
    const t = (pyType || "").trim();
    if (t === "int") return "int";
    if (t === "str") return "String";
    if (t === "bool") return "boolean";
    if (t === "float") return "double";
    if (t === "list[int]") return "int[]";
    if (t === "list[str]") return "String[]";
    if (t === "list[list[int]]") return "int[][]";
    if (t === "void" || !t) return "void";
    return t;
  }

  function mapCType(pyType) {
    const t = (pyType || "").trim();
    if (t === "int") return "int";
    if (t === "str") return "char*";
    if (t === "bool") return "bool";
    if (t === "float") return "double";
    if (t === "list[int]") return "int*";
    if (t === "list[str]") return "char**";
    if (t === "void" || !t) return "void";
    return t;
  }

  function isQuestionInConsoleMode(q) {
    if (!q) return false;
    if (q.question_mode === "console") return true;
    if (q.question_mode === "function") return false;
    const hasParams = Array.isArray(q.parameters) && q.parameters.length > 0;
    const isMainOrEmpty = !q.function_name || q.function_name === "main";
    const hasStdin = (q.test_cases || []).some(
      (tc) => (tc.input_data || "").trim().length > 0,
    );
    return isMainOrEmpty && !hasParams && hasStdin;
  }

  function normalizeArrayInput(rawVal) {
    const s = (rawVal || "").trim();
    if (!s) return s;
    if (s.startsWith("[") && s.endsWith("]")) return s;
    if (s.includes(",")) {
      const items = s
        .split(",")
        .map((x) => x.trim())
        .filter((x) => x.length > 0);
      const isAllNum = items.every((x) => !isNaN(Number(x)));
      if (isAllNum) {
        return `[${items.join(", ")}]`;
      }
      const quoted = items.map((x) => {
        if (
          (x.startsWith('"') && x.endsWith('"')) ||
          (x.startsWith("'") && x.endsWith("'"))
        ) {
          return JSON.stringify(x.slice(1, -1));
        }
        return JSON.stringify(x);
      });
      return `[${quoted.join(", ")}]`;
    }
    return s;
  }

  function normalizeExpectedOutput(rawVal) {
    const s = (rawVal || "").trim();
    if (s.toLowerCase() === "true") return "true";
    if (s.toLowerCase() === "false") return "false";
    return s;
  }

  function generateConsoleBoilerplate(lang) {
    if (lang === "python") {
      return "# Read input from standard input (stdin)\n# Example:\n# n = int(input().strip())\n# print(n)\n";
    }
    if (lang === "c") {
      return "#include <stdio.h>\n\nint main() {\n    // Read input using scanf or fgets\n    \n    return 0;\n}\n";
    }
    if (lang === "cpp") {
      return "#include <iostream>\nusing namespace std;\n\nint main() {\n    // Read input using cin\n    \n    return 0;\n}\n";
    }
    if (lang === "java") {
      return "import java.util.Scanner;\n\npublic class Main {\n    public static void main(String[] args) {\n        Scanner scanner = new Scanner(System.in);\n        // Read input using scanner\n        \n    }\n}\n";
    }
    return `// Write your ${lang} program here\n`;
  }

  function generateBoilerplate(
    lang,
    fnName,
    canonicalRetType,
    params,
    isConsole,
  ) {
    if (isConsole) {
      return generateConsoleBoilerplate(lang);
    }
    const fn = (fnName || "").trim() || "solve";
    const canonRet = toCanonicalType(canonicalRetType);
    const safeParams = Array.isArray(params) ? params : [];

    if (lang === "python") {
      const paramStr =
        safeParams.length > 0
          ? safeParams
              .map(
                (p, i) =>
                  `${(p.name || "").trim() || `arg${i + 1}`}: ${fromCanonicalType(p.type, "python")}`,
              )
              .join(", ")
          : "";
      const retStr =
        canonRet === "void" ? "None" : fromCanonicalType(canonRet, "python");
      const args = paramStr ? `self, ${paramStr}` : "self";
      return `class Solution:\n    def ${fn}(${args}) -> ${retStr}:\n        pass\n`;
    }

    if (lang === "cpp") {
      const cppRet = fromCanonicalType(canonRet, "cpp");
      const paramParts = safeParams.map((p, i) => {
        const cppT = fromCanonicalType(p.type, "cpp");
        const isComplex = cppT.includes("vector") || cppT === "string";
        const pName = (p.name || "").trim() || `arg${i + 1}`;
        return isComplex ? `const ${cppT}& ${pName}` : `${cppT} ${pName}`;
      });
      const paramStr = paramParts.join(", ");
      return `class Solution {\npublic:\n    ${cppRet} ${fn}(${paramStr}) {\n        \n    }\n};\n`;
    }

    if (lang === "java") {
      const javaRet = fromCanonicalType(canonRet, "java");
      const paramStr =
        safeParams.length > 0
          ? safeParams
              .map(
                (p, i) =>
                  `${fromCanonicalType(p.type, "java")} ${(p.name || "").trim() || `arg${i + 1}`}`,
              )
              .join(", ")
          : "";
      return `class Solution {\n    public ${javaRet} ${fn}(${paramStr}) {\n        \n    }\n}\n`;
    }

    if (lang === "c") {
      const cRet = fromCanonicalType(canonRet, "c");
      const paramParts = [];
      safeParams.forEach((p, i) => {
        const pName = (p.name || "").trim() || `arg${i + 1}`;
        const cType = fromCanonicalType(p.type, "c");
        const isArr =
          (p.type || "").includes("list") ||
          (p.type || "").includes("*") ||
          (p.type || "").includes("[]");
        if (isArr) {
          paramParts.push(`const ${cType} ${pName}`);
          paramParts.push(`int ${pName}_len`);
        } else {
          paramParts.push(`${cType} ${pName}`);
        }
      });
      const paramStr = paramParts.length > 0 ? paramParts.join(", ") : "void";
      return `${cRet} ${fn}(${paramStr}) {\n    \n}\n`;
    }

    return `// Write your ${lang} solution here\n`;
  }

  function getQuestionStarterCode(q, lang) {
    if (q.starter_code && q.starter_code[lang]) {
      return q.starter_code[lang];
    }
    const isConsole = isQuestionInConsoleMode(q);
    return generateBoilerplate(
      lang,
      q.function_name,
      q.return_type,
      q.parameters,
      isConsole,
    );
  }

  return {
    CANONICAL_TYPES,
    FRIENDLY_TYPES,
    STARTER_PRESETS,
    toCanonicalType,
    fromCanonicalType,
    mapCppType,
    mapJavaType,
    mapCType,
    isQuestionInConsoleMode,
    normalizeArrayInput,
    normalizeExpectedOutput,
    generateConsoleBoilerplate,
    generateBoilerplate,
    getQuestionStarterCode,
  };
});
