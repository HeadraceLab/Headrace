"""The differential grid of the test-file check's lookups (queue rows TP-1 and test-file-salvage, 2026-12-05): every
state of every place the lookups look into, enumerated from the file system (not from a function of Headrace), through
every entry point of the engine, the bytes paths included; the answers of a checkout recorded as data, so that a test
can compare the tree's answers with main's (tests/test_coverage_lookup_grid_against_main.py).

    python -I tests/conformance/lookup_grid.py --src <checkout>/src --scratch <dir> --out <file.json> [--workers 2]

writes {"recorded_on": <commit>, "answers": [every distinct answer once], "cells": {key: the index of its answer}},
gzipped when the file's name ends in .gz; tests/conformance/lookup_grid_main.json.gz is the record of main (read()). It never runs as root (every mode cell would list) and
makes modes, links, a FIFO and a socket (POSIX only).

The dimensions (the fourth look of test-file-lookups named the last three):
- DIRECTORY STATES, of a directory the lookups look into or one on its way: a directory or a link to one, each with the
  four combinations of the owner's r and x; a link that leads nowhere; a link loop; a regular file; absent. Targets:
  the source's own directory in each of the eleven families (Python, JavaScript, TypeScript, Go, Java, Kotlin, Rust,
  PHP, C#, Swift, C++, R's R/), a parent of Python's, the test directory of the index (tests/), R's test directories
  (tests/testthat, tests, inst/tinytest) and a parent of two of them, a C++ header's directory and its parent.
- ENTRY STATES, of the candidate test file itself (the test of b): absent, a regular file, mode 0, a link to a file, a
  link into a directory at mode 0 and at 0o644, a link to nowhere, a loop, a FIFO, a socket, a directory, a link to a
  directory, the name in another case, a name .gitignore names, a file in a directory .gitignore names; beside a Python source, in the index's tests/, in R's
  tests/testthat and beside a C++ header.
- SETTINGS: no key, a list (the language's default names) and append, each at the default severity and at error level;
  and no key and a list at error level with a baseline written before the state (the findings it knows).
- ENTRIES: the API's check_file, check_bytes (both files), check_new_code; the command line's check of a file in JSON,
  text and SARIF, with the baseline, and of the project; the commit hook with the files staged; report (the lines of
  the report it writes); the MCP tools check_file, check_new_code, pre_flight_check, enforcement_check, check_project and
  safe_write (whether it wrote, read back); EnforcementLayer.safe_write of new code.
An answer is what a person or an agent reads of the cell: the exit code or go_ahead / passed / written, and the
findings of type path and test_presence (file, type, level, words), the project's directory written <root>."""
import argparse
import contextlib
import io
import json
import os
import shutil
import socket
import subprocess
import sys

import pytest

# the tool makes links and takes modes (POSIX only): the mark the tree's Windows scan asks of such a module
pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="symbolic links and modes (POSIX)")
PY = "def run():\n    return 1\n"
R = "f <- function(x) {\n  x + 1\n}\n"
CPP = "int a() {\n  return 1;\n}\n"
CODE = {
    "python": PY, "r": R, "cpp": CPP,
    "javascript": "function run() {\n  return 1;\n}\nmodule.exports = { run };\n",
    "typescript": "export function run(): number {\n  return 1;\n}\n",
    "go": "package pkg\n\nfunc Run() int {\n\treturn 1\n}\n",
    "java": "package pkg;\n\npublic class A {\n    public int run() {\n        return 1;\n    }\n}\n",
    "kotlin": "package pkg\n\nfun run(): Int {\n    return 1\n}\n",
    "rust": "pub fn run() -> i32 {\n    1\n}\n",
    "php": "<?php\n\nclass A\n{\n    public function run()\n    {\n        return 1;\n    }\n}\n",
    "csharp": "namespace Pkg\n{\n    public class A\n    {\n        public int Run()\n        {\n            return 1;\n        }\n    }\n}\n",
    "swift": "func run() -> Int {\n    return 1\n}\n",
}
STATES = (
    ["dir " + mode for mode in ("rx", "r", "x", "none")] + ["link to dir " + mode for mode in ("rx", "r", "x", "none")]
    + ["link to nowhere", "link loop", "regular file", "absent"])
ENTRY_STATES = ["entry " + kind for kind in (
    "absent", "regular", "mode 0", "link to file", "link into mode-0 dir", "link into 0o644 dir", "link to nowhere",
    "link loop", "fifo", "socket", "directory", "link to directory", "other case", "gitignored",
    "in gitignored directory")]
MODES = {"rx": 0o755, "r": 0o644, "x": 0o311, "none": 0o000}
R_DESCRIPTION = {"DESCRIPTION": "Package: p\nVersion: 1\n"}


def _other(text: str) -> str:
    return text.replace("class A", "class B").replace("run", "other").replace("Run", "Other").replace("f <-", "g <-") \
        .replace("a()", "b()")


def _family(language: str, a: str, test: str, b: str, new: str, extra=None) -> tuple:
    return (language, os.path.dirname(a), {a: CODE[language], test: "", b: _other(CODE[language]), **(extra or {})},
            a, b, new)


# target: (language, the directory put into the state, files, the file with a test (a), the one without (b), new code)
TARGETS = {
    "own": _family("python", "pkg/a.py", "pkg/test_a.py", "pkg/b.py", "pkg/n.py"),
    "javascript own": _family("javascript", "pkg/a.js", "pkg/a.test.js", "pkg/b.js", "pkg/n.js"),
    "typescript own": _family("typescript", "pkg/a.ts", "pkg/a.test.ts", "pkg/b.ts", "pkg/n.ts"),
    "go own": _family("go", "pkg/a.go", "pkg/a_test.go", "pkg/b.go", "pkg/n.go",
                      {"go.mod": "module example.com/m\n\ngo 1.21\n"}),
    "java own": _family("java", "pkg/A.java", "pkg/ATest.java", "pkg/B.java", "pkg/N.java"),
    "kotlin own": _family("kotlin", "pkg/A.kt", "pkg/ATest.kt", "pkg/B.kt", "pkg/N.kt"),
    "rust own": _family("rust", "pkg/a.rs", "pkg/a_test.rs", "pkg/b.rs", "pkg/n.rs"),
    "php own": _family("php", "pkg/A.php", "pkg/ATest.php", "pkg/B.php", "pkg/N.php"),
    "csharp own": _family("csharp", "pkg/A.cs", "pkg/ATests.cs", "pkg/B.cs", "pkg/N.cs"),
    "swift own": _family("swift", "pkg/A.swift", "pkg/ATests.swift", "pkg/B.swift", "pkg/N.swift"),
    "cpp own": _family("cpp", "src/a.cpp", "src/a_test.cpp", "src/b.cpp", "src/n.cpp"),
    "R own": ("r", "R", {**R_DESCRIPTION, "R/a.R": R, "R/b.R": _other(R), "tests/testthat/test-a.R": ""},
              "R/a.R", "R/b.R", "R/n.R"),
    "own parent": ("python", "top", {"top/pkg/a.py": PY, "top/pkg/test_a.py": "", "top/pkg/b.py": _other(PY)},
                   "top/pkg/a.py", "top/pkg/b.py", "top/pkg/n.py"),
    "index dir": ("python", "tests", {"src/a.py": PY, "tests/test_a.py": "", "src/b.py": _other(PY)},
                  "src/a.py", "src/b.py", "src/n.py"),
    "R tests/testthat": ("r", "tests/testthat", {**R_DESCRIPTION, "R/a.R": R, "R/b.R": _other(R),
                                                 "tests/testthat/test-a.R": ""}, "R/a.R", "R/b.R", "R/n.R"),
    "R tests": ("r", "tests", {**R_DESCRIPTION, "R/a.R": R, "R/b.R": _other(R), "tests/test-a.R": ""},
                "R/a.R", "R/b.R", "R/n.R"),
    "R tests as parent": ("r", "tests", {**R_DESCRIPTION, "R/a.R": R, "R/b.R": _other(R),
                                         "tests/testthat/test-a.R": ""}, "R/a.R", "R/b.R", "R/n.R"),
    "R inst/tinytest": ("r", "inst/tinytest", {**R_DESCRIPTION, "R/a.R": R, "R/b.R": _other(R),
                                               "inst/tinytest/test-a.R": ""}, "R/a.R", "R/b.R", "R/n.R"),
    "R inst as parent": ("r", "inst", {**R_DESCRIPTION, "R/a.R": R, "R/b.R": _other(R),
                                       "inst/tinytest/test-a.R": ""}, "R/a.R", "R/b.R", "R/n.R"),
    "header": ("cpp", "include", {"src/a.cpp": CPP, "include/a.h": "int a();\n", "include/a_test.cpp": "",
                                  "src/b.cpp": _other(CPP), "include/b.h": "int b();\n"},
               "src/a.cpp", "src/b.cpp", "src/n.cpp"),
    "header parent": ("cpp", "lib", {"lib/src/a.cpp": CPP, "lib/include/a.h": "int a();\n",
                                     "lib/include/a_test.cpp": "", "lib/src/b.cpp": _other(CPP),
                                     "lib/include/b.h": "int b();\n"}, "lib/src/a.cpp", "lib/src/b.cpp",
                      "lib/src/n.cpp"),
}
# entry target: (the directory target whose project it uses, the candidate test file of b)
ENTRY_TARGETS = {"entry beside": ("own", "pkg/test_b.py"), "entry in index": ("index dir", "tests/test_b.py"),
                 "entry in R tests/testthat": ("R tests/testthat", "tests/testthat/test-b.R"),
                 "entry beside header": ("header", "include/b_test.cpp")}
APPEND = {"append": ["{stem}Qqq.never"]}
# setting: (patterns form, severity, whether a baseline is written before the state)
CONFIGS = {"no key, default": (None, None, False), "no key, error": (None, "error", False),
           "list, default": ("list", None, False), "list, error": ("list", "error", False),
           "append, default": (APPEND, None, False), "append, error": (APPEND, "error", False),
           "no key, error, baseline": (None, "error", True), "list, error, baseline": ("list", "error", True)}
WORDS = ("test file", "cannot access the path", "cannot tell", "test_presence")


def _rules(language: str, form, severity) -> dict:
    from headrace.checkers.coverage import TestCoverageChecker
    section = {}
    if severity:
        section["severity"] = severity
    if language == "r":
        section["enabled"] = True
    if form == "list":
        section["patterns"] = list(TestCoverageChecker.LANGUAGE_TEST_PATTERNS[language])
    elif form is not None:
        section["patterns"] = form
    return {"language": language, "test_presence": section}


def _git(root: str, *args) -> None:
    env = {**os.environ, "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull}
    subprocess.run(["git", "-C", root, *args], env=env, check=True, capture_output=True)


def _put_directory(root: str, outside: str, target: str, state: str) -> None:
    """The target directory (made with its files) into the state"""
    path = os.path.join(root, target)
    if state.startswith("link to dir"):
        shutil.move(path, outside)
        os.symlink(outside, path)
    elif state in ("link to nowhere", "link loop", "regular file", "absent"):
        shutil.rmtree(path)
        if state == "link to nowhere":
            os.symlink("nowhere-at-all", path)
        elif state == "link loop":
            os.symlink(os.path.basename(path), path)
        elif state == "regular file":
            open(path, "w").close()
    if state.startswith(("dir ", "link to dir ")):
        os.chmod(outside if state.startswith("link") else path, MODES[state.rsplit(" ", 1)[-1]])


def _socket(path: str) -> None:
    old = os.getcwd()
    os.chdir(os.path.dirname(path))
    try:
        with socket.socket(socket.AF_UNIX) as made:
            made.bind(os.path.basename(path))
    finally:
        os.chdir(old)


def _put_entry(root: str, outside: str, candidate: str, state: str) -> None:
    """The candidate test file into the state (an entry of a readable directory)"""
    path, kind = os.path.join(root, candidate), state[len("entry "):]
    os.makedirs(outside, exist_ok=True)
    if kind in ("regular", "mode 0", "gitignored", "in gitignored directory"):
        open(path, "w").close()
        if kind == "in gitignored directory":  # .gitignore names the candidate's directory, not the file
            with open(os.path.join(root, ".gitignore"), "a") as handle:
                handle.write("/" + os.path.dirname(candidate) + "/\n")
        elif kind == "mode 0":
            os.chmod(path, 0)
        elif kind == "gitignored":  # R's names are asked with either suffix, and a case-insensitive file system
            # answers test-b.r for test-b.R by stat (left-behind defect 2): .gitignore names both spellings
            names = [candidate] + ([candidate[:-1] + "r"] if candidate.endswith(".R") else [])
            with open(os.path.join(root, ".gitignore"), "a") as handle:
                handle.write("".join(f"/{name}\n" for name in names))
    elif kind == "other case":
        open(os.path.join(os.path.dirname(path), os.path.basename(path).upper()), "w").close()
    elif kind == "link to file":
        open(os.path.join(outside, "t"), "w").close()
        os.symlink(os.path.join(outside, "t"), path)
    elif kind.startswith("link into"):
        locked = os.path.join(outside, "locked")
        os.makedirs(locked)
        open(os.path.join(locked, "t"), "w").close()
        os.symlink(os.path.join(locked, "t"), path)
        os.chmod(locked, 0 if "mode-0" in kind else 0o644)
    elif kind in ("link to nowhere", "link loop"):
        os.symlink("nowhere-at-all" if kind == "link to nowhere" else os.path.basename(path), path)
    elif kind == "fifo":
        os.mkfifo(path)
    elif kind == "socket":
        _socket(path)
    elif kind == "directory":
        os.mkdir(path)
    elif kind == "link to directory":
        os.makedirs(os.path.join(outside, "d"))
        os.symlink(os.path.join(outside, "d"), path)


class _Normal:
    """The project's directory written <root>, the scratch directory around it <scratch>"""

    def __init__(self, root: str):
        scratch = os.path.dirname(root)
        self.roots = [(path, "<root>") for path in sorted({root, os.path.realpath(root)}, key=len, reverse=True)] + [
            (path, "<scratch>") for path in sorted({scratch, os.path.realpath(scratch)}, key=len, reverse=True)]

    def __call__(self, text: str) -> str:
        for path, name in self.roots:
            text = text.replace(path, name)
        return text


def _findings(value, normal, found=None) -> list:
    """(file, type, level, words) of every finding of type path or test_presence in an answer (a dict, a list; a SARIF
    result by its ruleId)"""
    found = [] if found is None else found
    if isinstance(value, dict):
        if value.get("type") in ("path", "test_presence") and "message" in value:
            found.append([normal(str(value.get("file", ""))), value["type"], value.get("severity"),
                          normal(str(value["message"]))])
        elif value.get("ruleId") in ("path", "test_presence") and isinstance(value.get("message"), dict):
            found.append(["", value["ruleId"], value.get("level"), normal(str(value["message"].get("text")))])
        for item in value.values():
            _findings(item, normal, found)
    elif isinstance(value, list):
        for item in value:
            _findings(item, normal, found)
    return found


def _result(result, normal) -> dict:
    return {"go_ahead": result.go_ahead, "findings": sorted(
        [normal(v.file), v.type, v.severity, normal(v.message)] for v in result.violations
        if v.type in ("path", "test_presence"))}


def _cli(root: str, normal, files, *argv) -> dict:
    from headrace import cli
    out, err = io.StringIO(), io.StringIO()
    old, cwd = sys.argv, os.getcwd()
    os.chdir(root)
    sys.argv = ["headrace", *argv]
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main()
    except SystemExit as stop:
        code = stop.code
    finally:
        sys.argv = old
        os.chdir(cwd)
    text = out.getvalue()
    try:
        findings = sorted(_findings(json.loads(text), normal))
    except ValueError:
        findings = sorted(normal(line.strip()) for line in text.splitlines()
                          if any(word in line for word in WORDS + tuple(files)))
    errors = [normal(line.strip()) for line in err.getvalue().splitlines() if line.startswith("error:")]
    return {"exit": code, "findings": findings, **({"errors": errors} if errors else {})}


def _report(root: str, scratch: str, normal, files, language: str) -> dict:
    """report: its exit and the lines of the report it writes that name a finding of the check or the files"""
    written = os.path.join(scratch, "report.md")
    with contextlib.suppress(OSError):
        os.remove(written)
    answer = _cli(root, normal, files, "report", ".", "-l", language, "-o", written)
    with contextlib.suppress(OSError), open(written, encoding="utf-8") as handle:
        answer["findings"] = sorted(normal(line.strip()) for line in handle
                                    if any(word in line for word in WORDS + tuple(files)))
    return answer


def _written(answer: dict, path: str, text: str) -> dict:
    """safe_write's answer with whether the file holds the text afterwards"""
    try:
        with open(path, encoding="utf-8") as handle:
            answer["written"] = handle.read() == text
    except OSError:
        answer["written"] = False
    return answer


def _guarded(call):
    try:
        return call()
    except Exception as error:  # noqa: BLE001 (an internal error is an answer of the cell)
        return {"raised": type(error).__name__}


def _mcp(normal, tool, guard, arguments) -> dict:
    answer = tool.execute(guard, arguments)
    keep = {key: answer.get(key) for key in ("go_ahead", "passed", "blocked", "written") if key in answer}
    if "error" in answer:
        keep["error"] = normal(str(answer["error"]))
    keep["findings"] = sorted(_findings(answer, normal))
    return keep


def _enforced(root: str, normal, rel: str, text: str) -> dict:
    """EnforcementLayer.safe_write of new code: whether it wrote, and its findings"""
    from headrace.enforcement import EnforcementLayer
    answer = EnforcementLayer(root).safe_write(rel, text)
    return _written({"findings": sorted(_findings(answer, normal))}, os.path.join(root, rel), text)


def _make(scratch: str, target: str, config: str) -> tuple:
    """The project of a cell, its files staged and, for a setting with a baseline, its baseline written: (its root,
    the directory beside it a link leads to)"""
    import yaml
    language, _, files, a, b, _ = TARGETS[target]
    form, severity, baseline = CONFIGS[config]
    root, outside = os.path.join(scratch, "p"), os.path.join(scratch, "outside")
    for path in (root, outside):
        _remove(path, path, "")
    for rel, text in files.items():
        os.makedirs(os.path.dirname(os.path.join(root, rel)) or root, exist_ok=True)
        with open(os.path.join(root, rel), "w") as handle:
            handle.write(text)
    os.makedirs(os.path.join(root, ".headrace"))
    with open(os.path.join(root, ".headrace", "rules.yaml"), "w") as handle:
        handle.write(yaml.safe_dump(_rules(language, form, severity)))
    _git(root, "init", "-q")
    _git(root, "add", a, b)
    if baseline:
        _cli(root, _Normal(root), (a, b), "baseline", ".", "--force")
    return root, outside


def _remove(root: str, outside: str, directory: str) -> None:
    for path in (os.path.join(root, directory), root, outside):
        if os.path.lexists(path) and not os.path.islink(path):
            with contextlib.suppress(OSError):
                os.chmod(path, 0o755)
    for path in (root, outside):
        if os.path.islink(path):
            os.remove(path)
        elif os.path.lexists(path):
            for current, dirs, names in os.walk(path):
                for name in dirs + names:
                    with contextlib.suppress(OSError):
                        if not os.path.islink(os.path.join(current, name)):
                            os.chmod(os.path.join(current, name), 0o755)
            shutil.rmtree(path, ignore_errors=True)


def _ask(scratch: str, root: str, target: str) -> dict:
    """Every entry point's answer for the project in its state"""
    from headrace import Headrace
    from headrace.tools import get_all_tools
    language, _, _, a, b, new = TARGETS[target]
    code = CODE[language]
    normal = _Normal(root)
    tools = {tool.get_tool_name(): tool for tool in get_all_tools()}
    fresh = lambda: Headrace(root, language=language, baseline=False)  # noqa: E731
    mcp = lambda name, arguments: _mcp(normal, tools[name], fresh(), arguments)  # noqa: E731
    cli = lambda *argv: _cli(root, normal, (a, b), *argv)  # noqa: E731
    answers = {}
    for rel in (a, b):
        answers[f"API check_file {rel}"] = _guarded(lambda: _result(fresh().check_file(rel), normal))
        answers[f"API check_bytes {rel}"] = _guarded(lambda: _result(fresh().check_bytes(rel, code.encode()), normal))
        answers[f"MCP check_file {rel}"] = _guarded(lambda: mcp("check_file", {"file_path": rel}))
        answers[f"check {rel}"] = _guarded(lambda: cli("check", rel, "--no-baseline", "-l", language, "--format",
                                                       "json"))
    answers[f"check {b} text"] = _guarded(lambda: cli("check", b, "--no-baseline", "-l", language))
    answers[f"check {b} sarif"] = _guarded(lambda: cli("check", b, "--no-baseline", "-l", language, "--format",
                                                       "sarif"))
    answers[f"check {b} with the baseline"] = _guarded(lambda: cli("check", b, "-l", language, "--format", "json"))
    answers[f"API check_new_code {new}"] = _guarded(lambda: _result(fresh().check_new_code(new, code), normal))
    for name, key in (("check_new_code", "code"), ("pre_flight_check", "code"), ("enforcement_check", "content")):
        answers[f"MCP {name} {new}"] = _guarded(lambda: mcp(name, {"file_path": new, key: code}))
    answers["check ."] = _guarded(lambda: cli("check", ".", "--no-baseline", "-l", language, "--format", "json"))
    answers["hook"] = _guarded(lambda: cli("pre-commit", "--staged"))
    answers["report"] = _guarded(lambda: _report(root, scratch, normal, (a, b), language))
    answers["MCP check_project ."] = _guarded(lambda: mcp("check_project", {"path": "."}))
    for rel, text in ((b, code + "\n"), (new, code)):
        answers[f"MCP safe_write {rel}"] = _guarded(lambda: _written(mcp("safe_write", {"file_path": rel,
                                                                                         "content": text}),
                                                                     os.path.join(root, rel), text))
    answers[f"EnforcementLayer.safe_write {new}"] = _guarded(lambda: _enforced(root, normal, new, code + "\n\n"))
    return answers


def run_cell(scratch: str, target: str, state: str, config: str) -> dict:
    project, candidate = ENTRY_TARGETS.get(target, (target, None))
    root, outside = _make(scratch, project, config)
    directory = TARGETS[project][1]
    if candidate is None:
        _put_directory(root, outside, directory, state)
    else:
        _put_entry(root, outside, candidate, state)
    try:
        return _ask(scratch, root, project)
    finally:
        _remove(root, outside, directory)


def cell_keys():
    return [(target, state, config) for target in [*TARGETS, *ENTRY_TARGETS]
            for state in (ENTRY_STATES if target in ENTRY_TARGETS else STATES) for config in CONFIGS]


# The core, which runs in every environment (the lead's ruling of 2026-12-05): round 4's cells (Python's own directory
# and its parent, R's test directories and their parents, a header's directory and its parent, at no key at both
# severities and a list and append at error level), the patterns at both severities and through a baseline on
# Python's own directory, and the candidate's states beside a Python source and in R's tests/testthat
CORE_TARGETS = ("own", "own parent", "R tests/testthat", "R tests", "R tests as parent", "R inst/tinytest",
                "R inst as parent", "header", "header parent")
CORE_CONFIGS = ("no key, default", "no key, error", "list, error", "append, error")
CORE_ENTRY_TARGETS = ("entry beside", "entry in R tests/testthat")


def in_core(target: str, config: str) -> bool:
    return target in CORE_ENTRY_TARGETS or target == "own" or (target in CORE_TARGETS and config in CORE_CONFIGS)


def run(src: str, scratch: str, targets, core: bool = False) -> dict:
    sys.path.insert(0, src)
    os.makedirs(scratch, exist_ok=True)
    found = {}
    for target, state, config in cell_keys():
        if target in targets and (not core or in_core(target, config)):
            for entry, answer in run_cell(scratch, target, state, config).items():
                found[" | ".join((target, state, config, entry))] = answer
    return found


def compact(commit: str, cells: dict) -> dict:
    """The record: every distinct answer once, each cell the index of its answer"""
    answers, index, keyed = [], {}, {}
    for key in sorted(cells):
        text = json.dumps(cells[key], sort_keys=True)
        if text not in index:
            index[text] = len(answers)
            answers.append(cells[key])
        keyed[key] = index[text]
    return {"recorded_on": commit, "answers": answers, "cells": keyed}


def read(path, cases_apart: bool = False) -> dict:
    """{key: answer} of a record file (gzipped when its name ends in .gz). The record of main is made on macOS, where
    the probe by name finds a test file written in another case; with cases_apart (a file system that tells cases
    apart, cases_told_apart()) such a file is not found, so a cell of the state "entry other case" answers as the same
    cell with the file absent"""
    import gzip
    opener = gzip.open if str(path).endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8") as handle:
        found = expand(json.load(handle))
    if cases_apart:
        for key in found:
            target, state, config, entry = key.split(" | ")
            if state == "entry other case":
                found[key] = found[" | ".join((target, "entry absent", config, entry))]
    return found


def cases_told_apart(directory: str) -> bool:
    """Whether the file system of directory tells two names that differ in case apart (made there and removed)"""
    lower = os.path.join(directory, "case-probe")
    open(lower, "w").close()
    try:
        return not os.path.exists(os.path.join(directory, "CASE-PROBE"))
    finally:
        os.remove(lower)


def recorded_on(path) -> str:
    import gzip
    opener = gzip.open if str(path).endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8") as handle:
        return json.load(handle)["recorded_on"]


def expand(record: dict) -> dict:
    """{key: answer} of a record"""
    return {key: record["answers"][index] for key, index in record["cells"].items()}


def _main_workers(args) -> int:
    names = [name for name in [*TARGETS, *ENTRY_TARGETS] if not args.core or name in CORE_TARGETS + CORE_ENTRY_TARGETS]
    groups = [names[index::args.workers] for index in range(args.workers)]
    workers = []
    for index, group in enumerate(groups):
        part = f"{args.out}.{index}"
        workers.append((part, subprocess.Popen(
            [sys.executable, "-I", os.path.abspath(__file__), "--src", args.src, "--scratch",
             os.path.join(args.scratch, str(index)), "--out", part, *(["--core"] if args.core else []),
             "--targets", *group])))
    cells = {}
    for part, worker in workers:
        if worker.wait() != 0:
            raise SystemExit(f"lookup_grid: a worker failed ({part})")
        with open(part) as handle:
            cells.update(json.load(handle))
        os.remove(part)
    commit = args.commit or subprocess.run(["git", "-C", os.path.dirname(os.path.abspath(args.src)), "rev-parse",
                                            "--short=8", "HEAD"], capture_output=True, text=True).stdout.strip()
    import gzip
    text = json.dumps(compact(commit, cells), indent=0, sort_keys=True) + "\n"
    if args.out.endswith(".gz"):
        with gzip.GzipFile(args.out, "wb", mtime=0) as handle:  # the same bytes for the same record
            handle.write(text.encode("utf-8"))
    else:
        with open(args.out, "w", encoding="utf-8") as handle:
            handle.write(text)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--src", required=True)
    parser.add_argument("--scratch", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--targets", nargs="*")
    parser.add_argument("--commit", default="", help="the commit the checkout of --src is (for the record)")
    parser.add_argument("--core", action="store_true", help="the core's cells only (in_core)")
    args = parser.parse_args()
    if getattr(os, "geteuid", lambda: 1)() == 0:
        print("lookup_grid: not as root (every directory lists and searches there)", file=sys.stderr)
        return 2
    if args.targets:
        cells = run(os.path.abspath(args.src), args.scratch, set(args.targets), args.core)
        with open(args.out, "w") as handle:
            json.dump(cells, handle, indent=0, sort_keys=True)
        return 0
    return _main_workers(args)


if __name__ == "__main__":
    sys.exit(main())
