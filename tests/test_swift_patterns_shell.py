"""Forbidden patterns for Swift: shell commands (section 2, split out of tests/test_swift_patterns.py, whose
docstring describes the rules)."""
import pytest

from headrace import Headrace

from test_swift_patterns import PRESET, SHELL, FOUNDATION, GLIBC, SQLITE, _message, _calls, _names, _member


# ---------- 2. Shell commands ----------

def test_a_process_whose_shell_and_flag_are_set_in_two_statements(tmp_path):
    code = _member('    let p = Process()\n    p.executableURL = URL(fileURLWithPath: "/bin/sh")\n'
                   '    p.arguments = ["-c", cmd]\n    try p.run()\n')
    assert _calls(code) == [(3, _message("shell command"), SHELL)]


@pytest.mark.parametrize("body", [
    '    let task = Process()\n    task.launchPath = "/bin/bash"\n    task.arguments = ["-c", cmd]\n',
    '    var task: Process = Process()\n    task.launchPath = "/bin/zsh"\n    task.arguments = ["-l", "-c", cmd]\n',
    '    let task = Process()\n    task.arguments = ["-c", cmd]\n    task.launchPath = "/bin/sh"\n',
    '    let task = Process(); task.launchPath = "/bin/sh"; task.arguments = ["-c", cmd]\n',
    '    let task = Process()\n    task.executableURL = URL(fileURLWithPath: "/usr/bin/env")\n'
    '    task.arguments = ["bash", "-c", cmd]\n',
    '    let task = Process()\n    if verbose {\n        task.launchPath = "/bin/sh"\n    }\n'
    '    task.arguments = [\n        "-c",\n        cmd,\n    ]\n',
    '    self.task = Process()\n    self.task.launchPath = "/bin/sh"\n    self.task.arguments = ["-c", cmd]\n',
    # C-2: optional chaining on an optional Process
    '    task = Process()\n    task?.launchPath = "/bin/sh"\n    task?.arguments = ["-c", cmd]\n',
    '    var p: Process? = Process()\n    p?.launchPath = "/bin/sh"\n    p?.arguments = ["-c", cmd]\n',
    '    self.task = Process()\n    self.task?.launchPath = "/bin/sh"\n    self.task!.arguments = ["-c", cmd]\n',
    # C-4: the value on the line after =, Process.init(), URL(filePath:)
    '    let p = Process()\n    p.launchPath = "/bin/sh"\n    p.arguments =\n        ["-c", cmd]\n',
    '    let p = Process.init()\n    p.launchPath = "/bin/sh"\n    p.arguments = ["-c", cmd]\n',
    '    let p = Process()\n    p.executableURL = URL(filePath: "/bin/zsh")\n    p.arguments = ["-c", cmd]\n',
])
def test_shell_processes_are_reported(body):
    assert _names(_member(body)) == [_message("shell command")]


@pytest.mark.parametrize("body", [
    # The program is no shell, or no literal
    '    let p = Process()\n    p.executableURL = URL(fileURLWithPath: "/usr/bin/leaks")\n    p.arguments = ["-c", x]\n',
    '    let p = Process()\n    p.executableURL = someVariable\n    p.arguments = ["-c", cmd]\n',
    '    let p = Process()\n    p.launchPath = path\n    p.arguments = ["-c", cmd]\n',
    # No -c
    '    let p = Process()\n    p.launchPath = "/bin/sh"\n    p.arguments = [script]\n',
    '    let p = Process()\n    p.launchPath = "/bin/sh"\n    p.arguments = args\n',
    # env without a shell first
    '    let p = Process()\n    p.launchPath = "/usr/bin/env"\n    p.arguments = ["swift", "-c", cmd]\n',
    # Another variable
    '    let p = Process()\n    let q = Process()\n    q.launchPath = "/bin/sh"\n    p.arguments = ["-c", cmd]\n',
])
def test_processes_without_a_shell_and_flag_are_not_reported(body):
    assert _calls(_member(body)) == []


def test_the_forward_scan_stops_at_the_end_of_the_member():
    """Mutant: a scan to the end of the file joins two members"""
    code = (FOUNDATION + "func a() {\n    let p = Process()\n    p.launchPath = \"/bin/sh\"\n}\n"
            "func b() {\n    p.arguments = [\"-c\", cmd]\n}\n")
    assert _calls(code) == []


def test_the_forward_scan_reads_at_most_4096_characters():
    """RB-5: blank lines and comments are no statements, so the scan is bounded by characters too (mutant: no
    character bound, the assignment after a long comment block is found)"""
    near = _member('    let p = Process()\n    p.launchPath = "/bin/sh"\n' + "    // note\n" * 300
                   + '    p.arguments = ["-c", cmd]\n')
    far = _member('    let p = Process()\n    p.launchPath = "/bin/sh"\n' + "    // note\n" * 400
                  + '    p.arguments = ["-c", cmd]\n')
    assert _names(near) == [_message("shell command")]
    assert _calls(far) == []


def test_the_forward_scan_reads_at_most_64_statements():
    """Mutant: an unbounded scan finds the assignment after 64 other statements"""
    near = _member('    let p = Process()\n    p.launchPath = "/bin/sh"\n' + "    x += 1\n" * 61
                   + '    p.arguments = ["-c", cmd]\n')
    far = _member('    let p = Process()\n    p.launchPath = "/bin/sh"\n' + "    x += 1\n" * 63
                  + '    p.arguments = ["-c", cmd]\n')
    assert _names(near) == [_message("shell command")]
    assert _calls(far) == []


@pytest.mark.parametrize("code, line", [
    (FOUNDATION + 'let p = Process.launchedProcess(launchPath: "/bin/sh", arguments: ["-c", cmd])\n', 2),
    (FOUNDATION + 'let p = Process.launchedProcess(\n    launchPath: "/bin/bash", // the shell\n'
                  '    arguments: [\n        "-c", /* flag */ cmd\n    ])\n', 2),
    (FOUNDATION + 'try Process.run(URL(fileURLWithPath: "/bin/sh"), arguments: ["-c", cmd])\n', 2),
    (FOUNDATION + 'try Process.run(URL(fileURLWithPath: "/bin/zsh"), arguments: ["-c", cmd]) { _ in }\n', 2),
    (FOUNDATION + 'try Process.run(URL(fileURLWithPath: "/bin/sh"), arguments: ["-c", cmd], '
                  'terminationHandler: nil)\n', 2),
    (FOUNDATION + 'try Process.run(URL(filePath: "/bin/sh"), arguments: ["-c", cmd])\n', 2),
])
def test_one_statement_shell_forms_are_reported(code, line):
    assert _calls(code) == [(line, _message("shell command"), SHELL)]


@pytest.mark.parametrize("code", [
    FOUNDATION + 'let p = Process.launchedProcess(launchPath: "/usr/bin/git", arguments: ["-c", "a=b"])\n',
    FOUNDATION + 'try Process.run(URL(fileURLWithPath: "/bin/sh"), arguments: [script, "-c"])\n',
    FOUNDATION + 'try Process.run(url, arguments: ["-c", cmd])\n',
])
def test_one_statement_forms_without_a_shell_are_not_reported(code):
    assert _calls(code) == []


@pytest.mark.parametrize("code", [
    GLIBC + "let status = system(command)\n",
    FOUNDATION + 'let f = popen("ls", "r")\n',
    "import Darwin\nsystem(\"ls\")\n",
    "import Musl\n_ = system(cmd)\n",
    "import Android\n_ = popen(cmd, \"r\")\n",
    "import Bionic\n_ = system(cmd)\n",
    "import WASILibc\n_ = system(cmd)\n",
    "#if canImport(Glibc)\nimport Glibc\n#endif\nsystem(cmd)\n",
    # C-5: qualified by a binding module
    GLIBC + "let s = Glibc.system(cmd)\n",
    "import Darwin\n_ = Darwin.popen(cmd, \"r\")\n",
    FOUNDATION + "_ = Foundation.system(cmd)\n",
])
def test_bare_system_and_popen_are_reported(code):
    assert _names(code) == [_message("shell command")]


@pytest.mark.parametrize("code", [
    "import SwiftUI\nText(\"a\").font(.system(size: 12))\n",
    GLIBC + "let f = Font.system(size: 12)\n",
    GLIBC + "mySystem(cmd)\n",
    GLIBC + "func system(_ command: String) -> Int32 { 0 }\n",
    GLIBC + "let s = Shell.system(cmd)\n",
    GLIBC + "let s = MyGlibc.system(cmd)\n",
    # C-3: enum cases are declarations, a case list continued on the next line too
    GLIBC + "enum AppFont { case system(size: Double); case custom(String) }\n",
    GLIBC + "indirect enum E { case popen(E) }\n",
    GLIBC + "enum F { case a, system(Int) }\n",
    GLIBC + "enum F {\n    case a(Int, String),\n        system(Int)\n}\n",
    GLIBC + "enum F {\n    case a,\n         b,\n         dlopen(String)\n}\n",
    # R2B-10 (X12, C-3): a macro declaration named system is no call
    GLIBC + '@freestanding(expression) public macro system(_ x: String) -> Int = #externalMacro(module: "M", type: "T")\n',
    # R2B-10 (X8, C-5): a qualifier that is not the module providing the function (sqlite3 from SQLite3 only)
    SQLITE + GLIBC + 'let r = Glibc.sqlite3_exec(db, "SELECT " + s, nil, nil, nil)\n',
    SQLITE + GLIBC + "let s = SQLite3.system(cmd)\n",
    "let status = system(command)\n",
    "import UIKit\nlet status = system(command)\n",
    GLIBC + "let s = #selector(system(_:))\n",
    GLIBC + "// system(cmd)\nlet t = \"system(cmd)\"\n",
])
def test_other_systems_are_not_reported(code):
    """Mutants: a match after . or an identifier, no import binding, declarations taken for calls"""
    assert _calls(code) == []


def test_sqlite3_qualified_by_its_own_module_is_reported():
    """R2B-10 (X8, C-5): SQLite3.sqlite3_exec( counts as sqlite3_exec(, the positive side of the qualifier rule"""
    assert [message for _, message, _ in _calls(SQLITE + 'let r = SQLite3.sqlite3_exec(db, "SELECT " + s, nil, nil, nil)\n')] \
        != []


def test_case_patterns_and_case_constructions_stay_reported():
    """C-3's Known limitations (Addendum 6): if case let system(s) and an unqualified case construction inside the
    enum are read as calls"""
    assert _names(GLIBC + "if case let system(s) = x {}\n") == [_message("shell command")]
    assert _names(GLIBC + "enum F {\n    case system(Int)\n    static var d: F { system(12) }\n}\n") == [
        _message("shell command")]


def test_a_call_is_bound_by_the_modules_the_files_module_and_its_imports_re_export(tmp_path):
    """RR-9 (Addendum 6): a file whose own module re-exports Glibc (swift-nio's System.swift: @_exported import
    Glibc) binds dlopen without importing it, and so does a file of another module importing that module; without
    scan results the file's own imports bind (mutant: the file's imports only)"""
    root = tmp_path / "proj"
    files = {"Package.swift": 'let package = Package(name: "nio", targets: [.target(name: "Posix"), '
                              '.target(name: "Client", dependencies: ["Posix"]), .target(name: "Other")])',
             ".headrace/rules.yaml": PRESET,
             "Sources/Posix/System.swift": "@_exported import Glibc\n",
             "Sources/Posix/Takeover.swift": 'import Atomics\nlet h = dlsym(dlopen(nil, RTLD_NOW), "hook")\n',
             "Sources/Client/Use.swift": "import Posix\nlet h = dlopen(nil, 0)\n",
             "Sources/Other/Use.swift": "import Atomics\nlet h = dlopen(nil, 0)\n"}
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    guard = Headrace(str(root), language="swift")

    def found(rel):
        return [(v.line, v.message) for v in guard.check_file(rel).violations if v.type == "pattern"]
    assert found("Sources/Posix/Takeover.swift") == [(2, _message("dlopen")), (2, _message("dlopen"))]
    assert found("Sources/Client/Use.swift") == [(2, _message("dlopen"))]
    assert found("Sources/Other/Use.swift") == []
    assert _calls(files["Sources/Posix/Takeover.swift"]) == []


def test_a_process_without_a_binding_import_is_not_reported():
    code = 'func run() {\n    let p = Process()\n    p.launchPath = "/bin/sh"\n    p.arguments = ["-c", cmd]\n}\n'
    assert _calls(code) == []
    for module in ("AppKit", "UIKit", "Cocoa"):
        assert _names(f"import {module}\n" + code) == [_message("shell command")], module
