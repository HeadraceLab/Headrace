"""forbidden_patterns.ignore_names (follow-up item 24): a list of exact names or globs (fnmatch syntax, case
sensitive) matched against the name of each dangerous call. In most languages that is the name a finding reports (the
name quoted in its message: os.system, Runtime.exec); C++ and Swift findings report their kind (shell command) and
carry the called name as written in the source (std::system, ::popen, Glibc.system), which a pattern matches as
written or by its unqualified last segment (system matches std::system); the kind alone matches nothing. It is
applied once, in the shared reporting path of ForbiddenPatternChecker.check, to the dangerous calls of every
language; custom patterns are not affected. The rules file loader keeps the non-empty strings of a list and warns
about anything else, and headrace rules check reports that warning and knows the key."""
import sys

import pytest

from headrace import Headrace
from headrace.checkers.patterns import ForbiddenPatternChecker
from headrace.cli import main
from headrace.config import ConfigManager
from _timing import fastest

import _changelog

# One source per language family, with the names its dangerous calls report and the names ignore_names matches
SAMPLES = {
    "python": ("import os\nos.system(cmd)\neval(x)\n", "x.py", ["os.system", "eval"]),
    "javascript": ("eval(x);\nnew Function(y);\n", "a.js", ["eval", "new Function"]),
    "typescript": ("eval(x);\nnew Function(y);\n", "a.ts", ["eval", "new Function"]),
    "go": ('package m\nimport "os/exec"\nfunc f(s string) { exec.Command("sh", "-c", s) }\n', "a.go",
           ["exec.Command with a shell"]),
    "java": ("class A { void f(String c) throws Exception { Runtime.getRuntime().exec(c); } }\n", "A.java",
             ["Runtime.exec"]),
    "kotlin": ("fun f(c: String) { Runtime.getRuntime().exec(c) }\n", "A.kt", ["Runtime.exec"]),
    "rust": ("fn f(c: &str) { unsafe { libc::system(c) }; }\n", "a.rs", ["libc::system"]),
    "php": ("<?php\neval($x);\nshell_exec($c);\n", "a.php", ["eval", "shell_exec"]),
    "csharp": ("using System.Diagnostics;\nclass A { void F(string c) { Process.Start(\"cmd.exe\", \"/c \" + c); } }\n",
               "A.cs", ["Process.Start with a shell"]),
    "swift": ("import Foundation\nfunc f(c: String) { system(c) }\n", "a.swift", ["shell command"], ["system"]),
    "cpp": ("void f(const char* c) {\n  system(c);\n  gets(b);\n}\n", "a.cc", ["shell command", "unbounded write"],
            ["system", "gets"]),
}


def _names(language, ignore_names=None, custom=None):
    code, path = SAMPLES[language][:2]
    config = {"dangerous_calls": True}
    if ignore_names is not None:
        config["ignore_names"] = ignore_names
    if custom is not None:
        config["custom"] = custom
    return [v.message[len("forbidden pattern '"):].split("'")[0]
            for v in ForbiddenPatternChecker(config).check(code, language, file_path=path)]


@pytest.mark.parametrize("language", list(SAMPLES))
def test_the_samples_report_their_names(language):
    assert _names(language) == SAMPLES[language][2]


@pytest.mark.parametrize("language", list(SAMPLES))
def test_an_ignored_name_drops_its_finding(language):
    """Mutant: ignore_names not read (every finding stays)"""
    names = SAMPLES[language][2]
    assert _names(language, [_ignorable(language)[0]]) == names[1:]


@pytest.mark.parametrize("language", list(SAMPLES))
def test_a_name_that_matches_nothing_keeps_every_finding(language):
    """Mutant: any ignore_names drops every finding"""
    assert _names(language, ["nothing", "other.*", names_upper(language)]) == SAMPLES[language][2]


def names_upper(language):
    """The first name in upper case: matching is case sensitive"""
    return _ignorable(language)[0].upper()


def _ignorable(language):
    """The names ignore_names matches: the called names for C++ and Swift, the reported names otherwise"""
    return SAMPLES[language][3] if len(SAMPLES[language]) > 3 else SAMPLES[language][2]


@pytest.mark.parametrize("language, pattern, kept", [
    ("python", "os.*", ["eval"]),
    ("python", "*", []),
    ("javascript", "new *", ["eval"]),
    ("go", "exec.Command*", []),
    ("cpp", "g?ts", ["shell command"]),
    ("cpp", "[sg]*", []),
    ("php", "*_exec", ["eval"]),
    ("rust", "libc::*", []),
])
def test_globs_match_the_reported_name(language, pattern, kept):
    assert _names(language, [pattern]) == kept


def test_a_glob_matches_the_whole_name_or_its_last_segment():
    """system matches os.system by its last segment; os is a leading segment and matches nothing"""
    assert _names("python", ["system"]) == ["eval"]
    assert _names("python", ["os"]) == ["os.system", "eval"]
    assert _names("python", ["sys"]) == ["os.system", "eval"]


CPP_CODE = ("void f(const char* c) {\n  std::system(c);\n  popen(c, \"r\");\n  :: dlopen(p, 0);\n  std :: popen(c, \"r\");\n"
            "  gets(b);\n}\n")


def _cpp_lines(ignore_names):
    return [v.line for v in ForbiddenPatternChecker({"dangerous_calls": True, "ignore_names": ignore_names}).check(
        CPP_CODE, "cpp", file_path="a.cc")]


@pytest.mark.parametrize("ignore_names, lines", [
    ([], [2, 3, 4, 5, 6]),
    (["system"], [3, 4, 5, 6]),
    (["std::system"], [3, 4, 5, 6]),
    (["popen"], [2, 4, 6]),
    (["std::popen"], [2, 3, 4, 6]),
    (["dlopen"], [2, 3, 5, 6]),
    (["::dlopen"], [2, 3, 5, 6]),
    (["std::*"], [3, 4, 6]),
    (["*open"], [2, 6]),
    (["shell command"], [2, 3, 4, 5, 6]),
    (["unbounded write", "dlopen*", "sql*"], [2, 3, 5, 6]),
    (["System", "td::system", "pop"], [2, 3, 4, 5, 6]),
])
def test_cpp_findings_are_ignored_by_the_called_name(ignore_names, lines):
    """The called name as written (std::system, popen, ::dlopen; spaces around :: left out) or its last segment
    matches; the kind (shell command) and part of a name match nothing. Mutants: the kind as the name (the C++ rows
    with a function name keep every line); the written name alone (system keeps std::system)"""
    assert _cpp_lines(ignore_names) == lines


SWIFT_CODE = "import Foundation\nfunc f(c: String) {\n  system(c)\n  Glibc.system(c)\n  dlopen(p, 0)\n}\n"


def _swift_lines(ignore_names):
    return [v.line for v in ForbiddenPatternChecker({"dangerous_calls": True, "ignore_names": ignore_names}).check(
        SWIFT_CODE, "swift", file_path="a.swift")]


@pytest.mark.parametrize("ignore_names, lines", [
    ([], [3, 4, 5]),
    (["system"], [5]),
    (["Glibc.system"], [3, 5]),
    (["dl*"], [3, 4]),
    (["shell command"], [3, 4, 5]),
    (["dlopen"], [3, 4]),
])
def test_swift_findings_are_ignored_by_the_called_name(ignore_names, lines):
    assert _swift_lines(ignore_names) == lines


PROCESS_CODE = ("import Foundation\nfunc f(c: String) {\n  let task = Process()\n  task.launchPath = \"/bin/sh\"\n"
                "  task.arguments = [\"-c\", c]\n  try Process.run(URL(fileURLWithPath: \"/bin/sh\"), arguments: "
                "[\"-c\", c])\n}\n")


@pytest.mark.parametrize("ignore_names, count", [([], 2), (["Process"], 1), (["Process.run"], 1), (["run"], 1),
                                                 (["Process*"], 0)])
def test_a_swift_process_carries_process(ignore_names, count):
    """A Process held in a variable carries Process (not the variable's name); Process.run(...) carries itself"""
    assert len(ForbiddenPatternChecker({"dangerous_calls": True, "ignore_names": ignore_names}).check(
        PROCESS_CODE, "swift", file_path="a.swift")) == count


def test_swift_messages_keep_the_kind():
    found = ForbiddenPatternChecker({"dangerous_calls": True, "ignore_names": ["dlopen"]}).check(
        SWIFT_CODE, "swift", file_path="a.swift")
    assert [v.message for v in found] == ["forbidden pattern 'shell command': dangerous call"] * 2


def test_cpp_messages_keep_the_kind():
    found = ForbiddenPatternChecker({"dangerous_calls": True, "ignore_names": ["popen"]}).check(
        CPP_CODE, "cpp", file_path="a.cc")
    assert [v.message for v in found] == [f"forbidden pattern '{kind}': dangerous call" for kind in
                                          ("shell command", "dlopen", "unbounded write")]


@pytest.mark.parametrize("language, code, path, pattern, kept", [
    ("python", "import os, subprocess\nos.system(c)\nsubprocess.run(c, shell=True)\n", "x.py", "run",
     ["os.system"]),
    ("python", "import os\nos.system(c)\neval(x)\n", "x.py", "system", ["eval"]),
    ("javascript", "eval(x);\nnew Function(y);\nsetTimeout(\"go()\", 1);\n", "a.js", "Function",
     ["eval", "setTimeout with a string"]),
    ("typescript", "eval(x);\nsetTimeout(\"go()\", 1);\n", "a.ts", "setTimeout", ["eval"]),
    ("go", SAMPLES["go"][0], "a.go", "Command", []),
    ("java", SAMPLES["java"][0], "A.java", "exec", []),
    ("kotlin", SAMPLES["kotlin"][0], "A.kt", "exec", []),
    ("rust", SAMPLES["rust"][0], "a.rs", "system", []),
    ("php", SAMPLES["php"][0], "a.php", "shell_exec", ["eval"]),
    ("csharp", SAMPLES["csharp"][0], "A.cs", "Start", []),
    ("swift", SAMPLES["swift"][0], "a.swift", "system", []),
    ("cpp", "void f(const char* c) {\n  std::system(c);\n  gets(b);\n}\n", "a.cc", "system", ["unbounded write"]),
])
def test_every_language_matches_the_called_name_or_its_last_segment(language, code, path, pattern, kept):
    """One rule for every language: the called name as the finding shows it (its message's name without a leading
    new and without a trailing with ... description, or the called name C++ and Swift carry) or its last segment
    after :: or . (Command matches exec.Command with a shell). Mutant: the last segment dropped"""
    found = ForbiddenPatternChecker({"dangerous_calls": True, "ignore_names": [pattern]}).check(code, language,
                                                                                               file_path=path)
    assert [v.message[len("forbidden pattern '"):].split("'")[0] for v in found] == kept


@pytest.mark.parametrize("language, code, path, pattern", [
    ("python", "import os\nos.system(c)\n", "x.py", "os"),
    ("go", SAMPLES["go"][0], "a.go", "shell"),
    ("csharp", SAMPLES["csharp"][0], "A.cs", "Process"),
    ("javascript", "new Function(y);\n", "a.js", "new"),
])
def test_a_leading_segment_or_a_word_of_the_description_matches_nothing(language, code, path, pattern):
    assert len(ForbiddenPatternChecker({"dangerous_calls": True, "ignore_names": [pattern]}).check(
        code, language, file_path=path)) == 1


def test_custom_patterns_are_not_affected():
    """ignore_names applies to the dangerous calls only: a custom pattern whose id is an ignored name still reports"""
    custom = [{"id": "eval", "regex": r"\beval\("}]
    assert _names("python", ["eval"], custom) == ["os.system", "eval"]
    found = ForbiddenPatternChecker({"dangerous_calls": True, "ignore_names": ["eval"], "custom": custom}).check(
        "eval(x)\n", "python", file_path="x.py")
    assert [v.message for v in found] == ["forbidden pattern 'eval'"]
    # Even a custom pattern whose message reads like a dangerous call's (mutant: the filter after the custom patterns)
    look_alike = [{"id": "eval", "regex": r"\beval\(", "message": "dangerous call"}]
    found = ForbiddenPatternChecker({"dangerous_calls": True, "ignore_names": ["eval"], "custom": look_alike}).check(
        "eval(x)\n", "python", file_path="x.py")
    assert [v.message for v in found] == ["forbidden pattern 'eval': dangerous call"]


def _project(tmp_path, rules):
    root = tmp_path / "proj"
    (root / ".headrace").mkdir(parents=True)
    (root / "pyproject.toml").write_text("[project]\nname = 'p'\n", encoding="utf-8")
    (root / "app.py").write_text("x = 1\n", encoding="utf-8")
    (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    return root


NO_TESTS = "test_presence:\n  enabled: false\n"


def test_the_rules_file_key_reaches_every_entry_point(tmp_path):
    rules = "forbidden_patterns:\n  dangerous_calls: true\n  ignore_names: [os.system]\n" + NO_TESTS
    guard = Headrace(str(_project(tmp_path, rules)))
    found = [v.message for v in guard.check_new_code("src/x.py", "import os\nos.system(c)\neval(x)\n").violations
             if v.type == "pattern"]
    assert found == ["forbidden pattern 'eval': dangerous call"]


@pytest.mark.parametrize("value, kept, warning", [
    ("[os.system, 'eval*']", ["os.system", "eval*"], None),
    ("os.system", None, "forbidden_patterns.ignore_names should be a list of names or globs, ignored"),
    ("{a: 1}", None, "forbidden_patterns.ignore_names should be a list of names or globs, ignored"),
    ("[os.system, 1, '', '  ', null]", ["os.system"],
     "forbidden_patterns.ignore_names: items that are not non-empty strings ignored"),
    ("null", None, None),
    ("[]", [], None),
])
def test_the_loader_keeps_a_list_of_non_empty_strings(tmp_path, value, kept, warning):
    warnings = []
    section = ConfigManager._normalize_forbidden_patterns(
        {"dangerous_calls": True, "ignore_names": _yaml(value)}, warnings.append)
    assert section.get("ignore_names") == kept
    assert warnings == ([warning] if warning else [])


def _yaml(text):
    import yaml
    return yaml.safe_load(text)


def _lint(root, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["headrace", "rules", "check", str(root)])
    main()
    return [line for line in capsys.readouterr().out.splitlines() if line.strip()]


def test_rules_check_knows_the_key(tmp_path, monkeypatch, capsys):
    root = _project(tmp_path, "forbidden_patterns:\n  dangerous_calls: true\n  ignore_names: [os.system]\n")
    lines = _lint(root, monkeypatch, capsys)
    assert not [line for line in lines if "ignore_names" in line], lines


@pytest.mark.parametrize("value, message", [
    ("os.system", "forbidden_patterns.ignore_names should be a list of names or globs, ignored"),
    ("[os.system, '']", "forbidden_patterns.ignore_names: items that are not non-empty strings ignored"),
])
def test_rules_check_reports_a_wrong_value(tmp_path, monkeypatch, capsys, value, message):
    """The loader's warning, which rules check reports at the level of every value the loader drops"""
    root = _project(tmp_path, f"forbidden_patterns:\n  dangerous_calls: true\n  ignore_names: {value}\n")
    lines = _lint(root, monkeypatch, capsys)
    assert [line for line in lines if "ignore_names" in line] == [f"error: rules file .headrace/rules.yaml: {message}"], \
        lines


def test_many_ignore_names_stay_linear(monkeypatch):
    """Four times the names in at most eight times the time (fastest of five, the baseline at least 100 ms), each
    run with a checker of its own, so no run reads the memo of the names a finding was matched with (review round 1,
    tdd M8); and the matching calls grow with the names alone: four times the names, four times the calls. Mutant:
    matching quadratic in the names"""
    import headrace.checkers.patterns as patterns
    code = "import os\n" + "os.system(c)\neval(x)\n" * 200

    def config(count):
        return {"dangerous_calls": True, "ignore_names": [f"name_{i}*" for i in range(count)]}

    def cost(count):
        return fastest(lambda checker: checker.check(code, "python", file_path="x.py"),
                       setup=lambda: ForbiddenPatternChecker(config(count)))
    small = max(cost(500), 0.1)
    large = cost(2000)
    assert large <= 8 * small, (small, large)
    calls = []
    original = patterns.name_matches

    def counted(pattern, name):
        calls.append(pattern)
        return original(pattern, name)
    monkeypatch.setattr(patterns, "name_matches", counted)
    counts = []
    for count in (500, 2000):
        calls.clear()
        assert len(ForbiddenPatternChecker(config(count)).check(code, "python", file_path="x.py")) == 400
        counts.append(len(calls))
    assert 0 < counts[1] <= 4 * counts[0], counts


# ---------- Documentation (CONFIG section 11, CHANGELOG) ----------

def _read(relative):
    from pathlib import Path
    return (Path(__file__).resolve().parents[1] / relative).read_text(encoding="utf-8")


def _section_11():
    text = _read("CONFIG.md")
    return text[text.index("## 11. Forbidden patterns"):text.index("## 12. ")]


IGNORE_NAMES_ROW = ("| `ignore_names` | List of strings | Empty | Names or globs of dangerous calls to leave out, matched "
                    "against the name of each call |")
IGNORE_NAMES_PARAGRAPH = (
    "`ignore_names` lists exact names or globs (`*`, `?`, and `[...]`, matched as `naming.ignore` matches, case "
    "sensitive, against the whole name) of dangerous calls the project accepts, such as a library's own function of "
    "a dangerous name; in every language, a finding is left out when an item matches its called name as the finding "
    "shows it or the last segment of that name after `::` or `.`, so `system` matches `os.system`, `libc::system`, "
    "`std::system`, and `system`, and `Command` matches `exec.Command`. The called name is the name the message "
    "quotes, without a leading `new` and a trailing `with ...` description (`exec.Command` for `exec.Command with a "
    "shell`, `Function` for `new Function`; the quoted name itself matches too), and for C++ and Swift, whose "
    "messages name the kind, the name as written in the source, spaces left out (`std::system`, `popen`, "
    "`::dlopen`, `Glibc.system`, `Process.run`, and `Process` for a `Process` held in a variable); the kind "
    "(`shell command`) matches nothing. Custom patterns are not affected, and `exemptions` (section 10) still leave "
    "out whole files. A value that is not a list is ignored with the warning \"forbidden_patterns.ignore_names "
    "should be a list of names or globs, ignored\", and items that are not non-empty strings are dropped with the "
    "warning \"forbidden_patterns.ignore_names: items that are not non-empty strings ignored\".")


def test_config_documents_the_key():
    block = _section_11()
    assert IGNORE_NAMES_ROW in block
    assert IGNORE_NAMES_PARAGRAPH in block
    example = block[block.index("```yaml"):]
    example = example[:example.index("```", 3)]
    assert "  ignore_names:\n    - os.system\n    - 'subprocess.*'\n" in example


def test_the_documented_example_works():
    import yaml
    block = _section_11()
    start = block.index("```yaml\n", block.index(IGNORE_NAMES_PARAGRAPH)) + len("```yaml\n")
    config = yaml.safe_load(block[start:block.index("```", start)])["forbidden_patterns"]
    code = "import os, subprocess\nos.system(c)\nsubprocess.run(c, shell=True)\neval(x)\n"
    found = [v.message for v in ForbiddenPatternChecker(config).check(code, "python", file_path="x.py")]
    assert found == ["forbidden pattern 'eval': dangerous call"]


def test_the_changelog_names_the_key():
    unreleased = _changelog.since("internal 0.1.1")
    assert "`forbidden_patterns.ignore_names`" in unreleased
    assert ("matched in every language against the called name as the finding shows it or its last segment after "
            "`::` or `.`, so `system` matches `os.system` and `std::system` and `Command` matches `exec.Command`") \
        in unreleased
