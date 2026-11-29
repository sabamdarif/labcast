# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""The version 2 exam contract and its draft and publication checks."""

import json
import keyword
import math
import re
from typing import Any

VERSION = 2
MAX_CASES = 20
MAX_FIELDS = 12
MAX_STARTER = 64 * 1024
MAX_TEXT = 8 * 1024
SCALARS = ["int", "float", "bool", "text"]
SEQUENCES = [f"{kind}[]" for kind in SCALARS]
TYPE_NAMES = {"int": "Integer", "float": "Decimal", "bool": "Boolean", "text": "Text"}
TYPE_NAMES.update({f"{key}[]": f"List of {label.lower()} values"
                   for key, label in tuple(TYPE_NAMES.items())})
COMMON = {"inputs": SCALARS + SEQUENCES, "outputs": SCALARS + SEQUENCES}
CAPABILITIES: dict[str, Any] = {
    "version": VERSION,
    "types": TYPE_NAMES,
    "named_multiple_returns": ["c", "cpp", "java"],
    "limits": {"cases": MAX_CASES, "fields": MAX_FIELDS, "starter": MAX_STARTER},
    "languages": {
        "python": {"label": "Python", "styles": ["function", "class", "method"], **COMMON},
        "c": {"label": "C", "styles": ["function"], "inputs": SCALARS + SEQUENCES[:3],
              "outputs": SCALARS},
        "cpp": {"label": "C++", "styles": ["function", "class", "method"], **COMMON},
        "java": {"label": "Java", "styles": ["class", "method"], **COMMON},
    },
}
IDENTIFIER = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,63}\Z")
C_WORDS = set("""
    alignas alignof auto bool break case char const constexpr continue default do double else enum
    extern false float for goto if inline int long nullptr register restrict return short signed
    sizeof static static_assert struct switch thread_local true typedef typeof union unsigned void
    volatile while
""".split())
CPP_WORDS = C_WORDS | set("""
    and and_eq asm bitand bitor catch char8_t char16_t char32_t class compl concept const_cast
    consteval constinit co_await co_return co_yield decltype delete dynamic_cast explicit export
    friend mutable namespace new noexcept not not_eq operator or or_eq private protected public
    reinterpret_cast requires static_cast template this throw try typeid typename using virtual
    wchar_t xor xor_eq
""".split())
JAVA_WORDS = set("""
    abstract assert boolean break byte case catch char class const continue default do double else
    enum exports extends false final finally float for goto if implements import instanceof int
    interface long module native new null open opens package permits private protected public record
    requires return sealed short static strictfp super switch synchronized this throw throws to
    transient transitive true try uses var void volatile while with yield
""".split())
KEYWORDS = {"python": set(keyword.kwlist) | set(keyword.softkwlist),
            "c": C_WORDS, "cpp": CPP_WORDS, "java": JAVA_WORDS}
GENERATED = {"main", "LabCastResult", "LabCastHarness", "LabCastStudent", "self",
             "printf", "strlen", "snprintf", "size_t", "int32_t", "std", "System",
             "String", "Object", "Double", "RuntimeException", "Exception", "Throwable",
             "getClass", "hashCode", "toString", "wait", "notify", "notifyAll", "clone",
             "finalize", "equals"}


CAPABILITIES["reserved"] = {
    language: sorted(words | GENERATED) for language, words in KEYWORDS.items()
}


def empty_definition():
    return {"version": VERSION, "mode": "", "languages": {}}


def bounded_string(value, limit):
    return (
        isinstance(value, str) and len(value) <= limit and "\0" not in value
        and not any(0xD800 <= ord(char) <= 0xDFFF for char in value)
    )


def draft_language(value):
    """Accept incomplete fields while bounding persisted draft structure."""
    if not isinstance(value, dict) or set(value) != {
        "style", "class_name", "call_name", "constructor", "arguments", "outputs",
        "cases", "starter",
    }:
        return False
    if not all(bounded_string(value[k], 64) for k in ("style", "class_name", "call_name")):
        return False
    if value["starter"] is not None and not bounded_string(value["starter"], MAX_STARTER):
        return False
    for group in ("constructor", "arguments", "outputs"):
        rows = value[group]
        if not isinstance(rows, list) or len(rows) > MAX_FIELDS:
            return False
        if not all(
            isinstance(row, dict) and set(row) == {"id", "name", "type"}
            and isinstance(row["id"], str) and re.fullmatch(r"[A-Za-z0-9-]{1,64}", row["id"])
            and bounded_string(row["name"], 64)
            and bounded_string(row["type"], 24)
            for row in rows
        ):
            return False
    return (
        isinstance(value["cases"], list) and len(value["cases"]) <= MAX_CASES
        and all(
            isinstance(case, dict) and len(case) <= MAX_FIELDS * 3
            and all(re.fullmatch(r"[A-Za-z0-9-]{1,64}", key) and bounded_string(cell, MAX_TEXT)
                    for key, cell in case.items())
            for case in value["cases"]
        )
    )


def typed_value(raw, kind):
    if kind == "text":
        if len(raw.encode("utf-8")) > MAX_TEXT:
            raise ValueError("Text is too long")
        return raw

    def scalar(value, scalar_kind):
        if scalar_kind == "int" and type(value) is int and -(2**31) <= value < 2**31:
            return value
        if scalar_kind == "float" and type(value) in (float, int) and math.isfinite(value):
            return float(value)
        if scalar_kind == "bool" and type(value) is bool:
            return value
        if (scalar_kind == "text" and bounded_string(value, MAX_TEXT)
                and len(value.encode("utf-8")) <= MAX_TEXT):
            return value
        raise ValueError("Invalid typed value")

    value = json.loads(raw)
    if kind.endswith("[]"):
        if not isinstance(value, list) or len(value) > 256:
            raise ValueError("Invalid list")
        return [scalar(cell, kind[:-2]) for cell in value]
    return scalar(value, kind)


def validate(question, languages):
    """Return ordered field errors and a runnable, typed student definition."""
    errors = []
    runnable = empty_definition()

    def issue(field, message, language=""):
        errors.append({"question": question.pk, "language": language,
                       "field": field, "message": message})

    if not question.title.strip():
        issue("title", "Enter a question name.")
    if not question.description_markdown.strip():
        issue("description_markdown", "Enter a problem description.")
    definition = question.definition or empty_definition()
    mode = definition["mode"]
    runnable["mode"] = mode
    if mode not in ("simple", "tested"):
        issue("mode", "Choose a question type.")
    if mode != "tested":
        return errors, runnable

    for lang in languages:
        options = CAPABILITIES["languages"][lang]
        config = definition["languages"].get(lang)
        if not config or config["style"] not in options["styles"]:
            issue("style", "Choose how this language will be tested.", lang)
            continue

        style = config["style"]

        def name_ok(name):
            return (
                IDENTIFIER.fullmatch(name) and name not in KEYWORDS[lang]
                and name not in GENERATED and not name.startswith("labcast")
            )

        if style != "function" and not name_ok(config["class_name"]):
            issue("class_name", "Enter a valid, non-reserved class name.", lang)
        if style != "class" and not name_ok(config["call_name"]):
            issue("call_name", "Enter a valid, non-reserved entry point name.", lang)
        if (
            lang in ("cpp", "java") and style == "method"
            and config["class_name"] == config["call_name"]
        ):
            issue("call_name", "Use a method name different from the class name.", lang)
        if config["starter"] is not None and not config["starter"].strip():
            issue("starter", "Enter starter code or regenerate it.", lang)

        if not config["cases"]:
            issue("cases", "Add at least one test case.", lang)
        named_outputs = style == "class" or (
            lang in CAPABILITIES["named_multiple_returns"] and len(config["outputs"]) > 1
        )
        output_rows = config["outputs"]
        if not named_outputs:
            output_rows = [
                {**row, "name": f"Return value {index}" if len(output_rows) > 1 else "Return value"}
                for index, row in enumerate(output_rows, start=1)
            ]
        fields = {}
        for group in ("constructor", "arguments", "outputs"):
            used = set()
            if (group, style) in (("constructor", "function"), ("arguments", "class")):
                continue
            if group == "outputs" and not config["cases"]:
                continue
            choices = options["outputs" if group == "outputs" else "inputs"]
            rows = output_rows if group == "outputs" else config[group]
            for idx, row in enumerate(rows):
                field = f"{group}.{idx}"
                name = row["name"]
                if (group != "outputs" or named_outputs) and (not name_ok(name) or name in used):
                    issue(f"{field}.name", "Enter a unique, non-reserved name.", lang)
                if row["type"] not in choices:
                    issue(f"{field}.type", "Choose a type supported by this language.", lang)
                if not row["id"] or row["id"] in fields:
                    issue(field, "Remove this duplicate field and add it again.", lang)
                used.add(name)
                if lang == "c" and row["type"].endswith("[]"):
                    if f"{name}_len" in [item["name"] for item in config[group]]:
                        issue(
                            f"{field}.name", f"{name}_len is reserved for the array length.", lang,
                        )
                fields[row["id"]] = (group, idx, row)
        if style == "class" and lang == "cpp" and config["class_name"] in used:
            issue("outputs", "Use field names different from the class name.", lang)
        if config["cases"] and not config["outputs"]:
            issue("outputs", "Add an expected output.", lang)

        cases = []
        for case_index, cells in enumerate(config["cases"]):
            values = {}
            for key, (group, idx, row) in fields.items():
                if row["type"] not in CAPABILITIES["types"]:
                    continue
                try:
                    values[key] = typed_value(cells[key], row["type"])
                except (KeyError, ValueError, OverflowError, RecursionError):
                    issue(f"cases.{case_index}.{group}.{idx}",
                          f"Enter a valid value for {row['name'] or 'this field'}.", lang)
            cases.append(values)
        runnable["languages"][lang] = {
            **config,
            "arguments": [] if style == "class" else config["arguments"],
            "constructor": [] if style == "function" else config["constructor"],
            "outputs": output_rows,
            "cases": cases,
        }
    return errors, runnable
