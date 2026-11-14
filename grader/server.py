# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Md Arif <111168803+sabamdarif@users.noreply.github.com>
"""Private grading gateway for the Linux test sandbox and production runner."""

import base64
import hmac
import json
import os
import re
import selectors
import subprocess
import tempfile
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

KEY = os.environ["GRADER_KEY"]
IMAGE = os.environ.get("GRADER_IMAGE", "labcast-runner")
LOCAL = os.environ.get("GRADER_LOCAL") == "1"
SLOTS = threading.BoundedSemaphore(int(os.environ.get("GRADER_CONCURRENCY", "16")))
IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z_0-9]{0,99}")
TYPES = {
    "int": "int", "float": "double", "str": "String", "bool": "boolean",
    "list[int]": "int[]", "list[str]": "String[]", "list[list[int]]": "int[][]",
}
CPP_TYPES = {
    "int": "int", "float": "double", "str": "string", "bool": "bool",
    "list[int]": "vector<int>", "list[str]": "vector<string>",
    "list[list[int]]": "vector<vector<int>>",
}
C_TYPES = {"int": "int", "float": "double", "str": "char *", "bool": "bool"}


def run_case(command, payload, name):
    with tempfile.TemporaryFile() as inputs, selectors.DefaultSelector() as streams:
        inputs.write(payload)
        inputs.seek(0)
        with subprocess.Popen(
            command, stdin=inputs, stdout=subprocess.PIPE, stderr=subprocess.PIPE
        ) as process:
            streams.register(process.stdout, selectors.EVENT_READ, bytearray())
            streams.register(process.stderr, selectors.EVENT_READ, bytearray())
            outputs = [key.data for key in streams.get_map().values()]
            deadline = time.monotonic() + 8
            failure = ""
            while streams.get_map() and not failure:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    failure = "Time limit exceeded"
                    break
                for key, _ in streams.select(remaining):
                    chunk = os.read(key.fd, 8192)
                    if not chunk:
                        streams.unregister(key.fd)
                    else:
                        key.data.extend(chunk)
                        if len(key.data) > 16384:
                            failure = "Output limit exceeded"
                            break
            if not failure:
                try:
                    process.wait(timeout=max(0.01, deadline - time.monotonic()))
                except subprocess.TimeoutExpired:
                    failure = "Time limit exceeded"
            if failure:
                process.kill()
                if not LOCAL:
                    subprocess.run(
                        ["docker", "rm", "-f", name], capture_output=True, timeout=5, check=False,
                    )
                return 1, "", failure
            return process.returncode, *(data.decode(errors="replace") for data in outputs)


def identifier(value):
    if not isinstance(value, str) or not IDENTIFIER.fullmatch(value):
        raise ValueError("Invalid function or parameter name")
    return value


def parsed(value, kind):
    if kind == "str":
        return value
    return json.loads(value) if isinstance(value, str) else value


def literal(value, language):
    if isinstance(value, list):
        return "{" + ", ".join(literal(item, language) for item in value) + "}"
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, bool):
        return "true" if value else "false"
    if type(value) in (int, float):
        result = json.dumps(value, allow_nan=False)
        return result
    raise ValueError("Invalid argument")


def program(data, case):
    source = data["code"]
    language = data["language"]
    name = data.get("function_name") or "main"
    if name == "main":
        return source, case.get("input_data", "")
    name = identifier(name)
    params = data["parameters"]
    values = [parsed(case["input_params"][p["name"]], p["type"]) for p in params]
    if language == "python":
        suffix = (
            "\nimport json as _labcast_json\n"
            + ("_labcast_target = Solution()\n"
               if re.search(r"^class Solution\b", source, re.MULTILINE)
               else "_labcast_target = None\n")
            + f"_labcast_value = getattr(_labcast_target, {name!r}, globals().get({name!r}))"
            + f"(*{values!r})\n"
            + "if _labcast_value is not None: print(_labcast_json.dumps(_labcast_value))\n"
        )
        return source + suffix, ""

    args = []
    declarations = []
    for i, (param, value) in enumerate(zip(params, values, strict=True)):
        kind = param["type"]
        value_text = literal(value, language)
        if language == "java":
            argument = f"new {TYPES[kind]}{value_text}" if isinstance(value, list) else value_text
        elif language == "cpp":
            declarations.append(f"{CPP_TYPES[kind]} arg{i} = {value_text};")
            argument = f"arg{i}"
        elif isinstance(value, list):
            if kind == "list[list[int]]":
                rows = []
                for j, row in enumerate(value):
                    declarations.append(f"int row{i}_{j}[] = {literal(row, language)};")
                    rows.append(f"row{i}_{j}")
                declarations.append(f"int *arg{i}[] = {{{', '.join(rows)}}};")
            else:
                elm = "int" if kind == "list[int]" else "char *"
                declarations.append(f"{elm} arg{i}[] = {value_text};")
            argument = f"arg{i}, {len(value)}"
        else:
            if kind not in C_TYPES:
                raise ValueError("Unsupported C type")
            argument = value_text
        args.append(argument)

    args_text = ", ".join(args)
    returns = data["return_type"]
    if language == "java":
        calls = f"new Solution().{name}({args_text})"
        if returns == "void":
            body = calls + ";"
        elif returns == "list[list[int]]":
            body = f"System.out.println(java.util.Arrays.deepToString({calls}));"
        elif returns == "list[str]":
            body = (
                f'System.out.println(java.util.Arrays.stream({calls})'
                '.map(Main::quote).collect(java.util.stream.Collectors.joining(",", "[", "]")));'
            )
        elif returns.startswith("list["):
            body = f"System.out.println(java.util.Arrays.toString({calls}));"
        else:
            body = f"System.out.println({calls});"
        source = re.sub(r"\bpublic\s+class\s+Solution\b", "class Solution", source)
        helper = (
            'static String quote(String s){return "\\\"" + '
            's.replace("\\\\","\\\\\\\\").replace("\\\"","\\\\\\\"")'
            '.replace("\\n","\\\\n").replace("\\r","\\\\r").replace("\\t","\\\\t") + "\\\"";}'
        )
        return source + f"\nclass Main {{{helper} public static void main(String[] args) {{{body}}}}}", ""

    if language == "cpp":
        call = f"{name}({args_text})"
        if re.search(r"\bclass\s+Solution\b", source):
            call = "Solution()." + call
        body = f"{call};" if returns == "void" else f"labcast_print({call});"
        prefix = """#include <iostream>
#include <iomanip>
#include <string>
#include <vector>
using namespace std;
template<class T> void labcast_print(const T& x) { cout << boolalpha << x; }
void labcast_print(const string& x) { cout << quoted(x); }
template<class T> void labcast_print(const vector<T>& v) {
  cout << '[';
  bool first = true;
  for (const auto& x : v) {
    if (!first) cout << ',';
    first = false;
    labcast_print(x);
  }
  cout << ']';
}
"""
        return prefix + source + "\nint main() {" + "".join(declarations) + body + "}", ""

    call = f"{name}({args_text})"
    fmt = {"int": "%d", "float": "%.17g", "str": "%s"}
    if returns == "bool":
        body = f'puts({call} ? "true" : "false");'
    elif returns == "void":
        body = f"{call};"
    elif returns in fmt:
        body = f'printf("{fmt[returns]}", {call});'
    else:
        raise ValueError("C functions may return a scalar or print an array")
    return "#include <stdio.h>\n#include <stdbool.h>\n" + source + (
        "\nint main(void) {" + "".join(declarations) + body + "}"
    ), ""


def local_sandbox():
    command = [
        "bwrap", "--unshare-all", "--unshare-user", "--disable-userns", "--die-with-parent",
        "--new-session", "--clearenv", "--setenv", "PATH", "/usr/bin:/bin",
        "--setenv", "HOME", "/work", "--ro-bind", "/usr", "/usr",
        "--dev", "/dev", "--proc", "/proc", "--size", "67108864",
        "--tmpfs", "/work", "--size", "16777216", "--tmpfs", "/tmp",
        "--ro-bind", os.path.join(os.path.dirname(os.path.abspath(__file__)), "entrypoint.sh"),
        "/entrypoint.sh",
    ]
    for directory in ("/bin", "/lib", "/lib64"):
        if os.path.exists(directory):
            command.extend(["--ro-bind", directory, directory])
    for directory in ("/etc/java-17-openjdk", "/etc/java-21-openjdk", "/etc/java-25-openjdk"):
        if os.path.isdir(directory):
            command.extend(["--ro-bind", directory, directory])
    return command


def runner_ready():
    if LOCAL:
        probe = (
            'for tool in python3 gcc g++ prlimit; do '
            'command -v "$tool" >/dev/null || exit 1; done'
        )
        subprocess.run(
            [*local_sandbox(), "/bin/sh", "-c", probe], timeout=5,
            capture_output=True, check=True,
        )
        return
    info = subprocess.run(
        ["docker", "info", "--format", "{{json .Runtimes}}"],
        capture_output=True, timeout=3, check=True,
    )
    subprocess.run(
        ["docker", "image", "inspect", IMAGE], capture_output=True, timeout=3, check=True,
    )
    if "runsc" not in json.loads(info.stdout):
        raise RuntimeError("Docker runner is unavailable")


def evaluate(data):
    cases = data["cases"]
    if not 1 <= len(cases) <= 20 or data["language"] not in {"python", "c", "cpp", "java"}:
        raise ValueError("Invalid grading request")
    results = []
    for case in cases:
        source, stdin = program(data, case)
        name = f"labcast-grade-{uuid.uuid4().hex}"
        command = [
            "docker", "run", "--rm", "-i", "--name", name, "--runtime=runsc", "--network=none",
            "--memory=384m", "--memory-swap=384m", "--cpus=1", "--pids-limit=96",
            "--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges",
            "--tmpfs=/work:rw,exec,size=64m,uid=65534,gid=65534",
            "--tmpfs=/tmp:rw,noexec,size=16m", "--user=65534:65534",
            IMAGE, data["language"],
        ]
        if LOCAL:
            command = [
                *local_sandbox(), "prlimit", "--as=2147483648", "--cpu=6",
                "--nproc=256", "--nofile=128", "--", "/bin/sh", "/entrypoint.sh", data["language"],
            ]
        payload = f"{base64.b64encode(source.encode()).decode()}\n{stdin}".encode()
        status, actual, error = run_case(command, payload, name)
        if status in {125, 126, 127}:
            raise RuntimeError("Sandbox could not start")
        actual = actual.replace("\r\n", "\n").strip()
        expected = case["expected_output"].replace("\r\n", "\n").strip()
        passed = status == 0 and actual == expected
        if not passed and status == 0 and data["function_name"] != "main":
            try:
                parsed_actual, parsed_expected = json.loads(actual), json.loads(expected)
                passed = type(parsed_actual) is type(parsed_expected) and (
                    parsed_actual == parsed_expected
                )
            except ValueError:
                pass
        row = {"passed": passed, "is_hidden": case["is_hidden"]}
        if not case["is_hidden"]:
            row.update(actual_output=actual[:8192], expected_output=case["expected_output"], error=error)
        results.append(row)
    return {"passed": all(r["passed"] for r in results), "results": results}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        auth = self.headers.get("Authorization", "")
        if self.path != "/ready" or not hmac.compare_digest(auth, "Bearer " + KEY):
            self.send_error(403)
            return
        try:
            runner_ready()
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
            self.send_error(503)
            return
        self.send_response(204)
        self.end_headers()

    def do_POST(self):
        auth = self.headers.get("Authorization", "")
        if self.path != "/grade" or not hmac.compare_digest(auth, "Bearer " + KEY):
            self.send_error(403)
            return
        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 0 < length <= 512 * 1024:
                raise ValueError
            data = json.loads(self.rfile.read(length))
        except ValueError:
            self.send_error(400)
            return
        if not SLOTS.acquire(blocking=False):
            self.send_error(503)
            return
        try:
            result = json.dumps(evaluate(data)).encode()
        except (TypeError, KeyError, ValueError):
            self.send_error(422)
        except (OSError, RuntimeError, subprocess.SubprocessError):
            self.send_error(503)
        else:
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(result)))
            self.end_headers()
            self.wfile.write(result)
        finally:
            SLOTS.release()


if __name__ == "__main__":
    if len(KEY) < 32:
        raise SystemExit("GRADER_KEY must be at least 32 characters")
    if "GRADER_BIND" not in os.environ:
        raise SystemExit("GRADER_BIND environment variable is required")
    bind = os.environ["GRADER_BIND"]
    if "GRADER_PORT" not in os.environ:
        raise SystemExit("GRADER_PORT environment variable is required")
    port = int(os.environ["GRADER_PORT"])
    if LOCAL:
        runner_ready()
    ThreadingHTTPServer((bind, port), Handler).serve_forever()
