"""forbidden_patterns in the rules file: the built-in list of dangerous calls (dangerous_calls, Python through the
syntax tree, JS/TS through regexes on the masked source) and the project's own patterns (custom, regexes matched line
by line on the masked source). Violations have the type pattern, carry a line number, and take their level from
forbidden_patterns.severity (default warning) or from the item's own severity; they count towards the risk score like
any other violation, and the pre-write check (check_new_code, safe_write) applies them too."""
import json
import logging
import sys

import pytest

from headrace import Headrace, cli
from headrace.cli_commands import RULES_TOP_LEVEL_KEYS, lint_rules
from headrace.tools.enforcement_tools import SafeWriteTool
from headrace.tools.explain_tools import ExplainViolationTool

NO_TESTS = "test_presence:\n  enabled: false\n"
PRESET = "forbidden_patterns:\n  dangerous_calls: true\n" + NO_TESTS


def _guard(tmp_path, rules=PRESET, language="python"):
    root = tmp_path / "proj"
    root.mkdir(parents=True)
    (root / ("pyproject.toml" if language == "python" else "package.json")).write_text(
        "" if language == "python" else "{}\n", encoding="utf-8")
    if rules is not None:
        (root / ".headrace").mkdir()
        (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    return Headrace(str(root), language=language)


def _patterns(result):
    return [v for v in result.violations if v.type == "pattern"]


def _found(guard, rel, code):
    return [(v.line, v.message) for v in _patterns(guard.check_new_code(rel, code))]


def _dangerous(name):
    return f"forbidden pattern '{name}': dangerous call"


# ---------- Python: the built-in dangerous calls ----------

@pytest.mark.parametrize("code, line, name", [
    ("x = eval(s)\n", 1, "eval"),
    ("exec(code)\n", 1, "exec"),
    ("c = compile(src, 'f', 'exec')\n", 1, "compile"),
    ("import os\nos.system('ls')\n", 2, "os.system"),
    ("import os\nos.popen('ls')\n", 2, "os.popen"),
    ("import subprocess\nsubprocess.run('ls', shell=True)\n", 2, "subprocess.run with shell=True"),
    ("import subprocess\n\nsubprocess.Popen(cmd, shell=True)\n", 3, "subprocess.Popen with shell=True"),
    ("import subprocess\nsubprocess.check_output(cmd, text=True, shell=True)\n", 2,
     "subprocess.check_output with shell=True"),
    ("import pickle\npickle.load(f)\n", 2, "pickle.load"),
    ("import pickle\npickle.loads(b)\n", 2, "pickle.loads"),
    ("import marshal\nmarshal.load(f)\n", 2, "marshal.load"),
    ("import marshal\nmarshal.loads(b)\n", 2, "marshal.loads"),
    ("import yaml\nyaml.load(s)\n", 2, "yaml.load without Loader"),
    ("import yaml\nyaml.load(stream=s)\n", 2, "yaml.load without Loader"),
    # Imported under another name, or imported from the module
    ("import os as o\no.system('x')\n", 2, "os.system"),
    ("from os import system\nsystem('x')\n", 2, "os.system"),
    ("from os import popen as p\np('x')\n", 2, "os.popen"),
    ("from subprocess import call as c\nc('x', shell=True)\n", 2, "subprocess.call with shell=True"),
    ("import subprocess as sp\nsp.run('ls', shell=True)\n", 2, "subprocess.run with shell=True"),
    ("from pickle import loads\nloads(b)\n", 2, "pickle.loads"),
    ("import builtins\nbuiltins.eval(s)\n", 2, "eval"),
    # Inside a function, and inside an f-string expression (a real call)
    ("def f(s):\n    return eval(s)\n", 2, "eval"),
    ("x = f'{eval(s)}'\n", 1, "eval"),
])
def test_python_dangerous_calls_are_reported_with_their_line(tmp_path, code, line, name):
    guard = _guard(tmp_path)
    assert _found(guard, "a.py", code) == [(line, _dangerous(name))]


@pytest.mark.parametrize("code", [
    "import subprocess\nsubprocess.run(['ls'])\n",
    "import subprocess\nsubprocess.run('ls', shell=False)\n",
    "import subprocess\nsubprocess.run(['ls'], check=True)\n",
    "import yaml\nyaml.load(s, Loader=yaml.SafeLoader)\n",
    "import yaml\nyaml.load(s, yaml.SafeLoader)\n",
    "import yaml\nyaml.safe_load(s)\n",
    "import re\nre.compile('x')\n",
    "import json\njson.loads(s)\n",
    "obj.eval(x)\n",
    "obj.exec(x)\n",
    "system('x')\n",                      # not the one from os
    "import mylib\nmylib.system('x')\n",
    "# eval(x) and os.system('ls')\n",
    "s = 'eval(x)'\n",
    "doc = '''\nos.system('ls')\n'''\n",
    "x = 1\n",
])
def test_python_safe_code_is_not_reported(tmp_path, code):
    guard = _guard(tmp_path)
    assert _found(guard, "a.py", code) == []


@pytest.mark.parametrize("code", [
    "def compile(rules):\n    return rules\ncompile(x)\n",
    "class eval:\n    pass\neval(s)\n",
    "compile = make_compiler()\ncompile(x)\n",
    "def run(exec):\n    return exec(cmd)\n",
    "from mylib import eval\neval(s)\n",
])
def test_python_names_the_module_binds_itself_are_not_the_built_ins(tmp_path, code):
    guard = _guard(tmp_path)
    assert _found(guard, "a.py", code) == []


def test_python_dangerous_call_suggestions_are_specific(tmp_path):
    guard = _guard(tmp_path)
    code = "import os, subprocess, yaml, pickle\nos.system('ls')\nyaml.load(s)\npickle.loads(b)\neval(s)\n"
    suggestions = {v.message: v.suggestion for v in _patterns(guard.check_new_code("a.py", code))}
    assert suggestions[_dangerous("os.system")] == "use subprocess.run with a list of arguments"
    assert suggestions[_dangerous("yaml.load without Loader")] == "use yaml.safe_load, or pass Loader=yaml.SafeLoader"
    assert all(text and not text.endswith(".") and text == text.strip() for text in suggestions.values()), suggestions
    assert len(set(suggestions.values())) == len(suggestions)


def test_dangerous_calls_are_off_by_default(tmp_path):
    for rules in (None, NO_TESTS, "forbidden_patterns:\n  dangerous_calls: false\n"):
        guard = _guard(tmp_path / str(len(rules or "")), rules=rules)
        assert _found(guard, "a.py", "import os\neval(s)\nos.system('ls')\n") == []


# ---------- JS/TS: the built-in dangerous calls on the masked source ----------

@pytest.mark.parametrize("code, line, name", [
    ("eval(code);\n", 1, "eval"),
    ("const v = window.eval(code);\n", 1, "eval"),
    ("const f = new Function('a', 'return a');\n", 1, "new Function"),
    ("const cp = require('child_process');\ncp.exec(cmd);\n", 2, "child_process.exec"),
    ("const cp = require(\"node:child_process\");\n\ncp.execSync(cmd);\n", 3, "child_process.execSync"),
    ("const { execSync } = require('child_process');\nexecSync(cmd);\n", 2, "child_process.execSync"),
    ("const { exec: run } = require('child_process');\nrun(cmd);\n", 2, "child_process.exec"),
    ("import { exec } from 'node:child_process';\nexec(cmd);\n", 2, "child_process.exec"),
    ("import { execSync as sh } from 'child_process';\nsh(cmd);\n", 2, "child_process.execSync"),
    ("import * as cp from 'child_process';\ncp.execSync('ls');\n", 2, "child_process.execSync"),
    ("import cp from 'child_process';\ncp.exec('ls');\n", 2, "child_process.exec"),
    ("require('child_process').exec(cmd);\n", 1, "child_process.exec"),
    ("setTimeout(\"alert(1)\", 10);\n", 1, "setTimeout with a string"),
    ("setInterval('tick()', 5);\n", 1, "setInterval with a string"),
    ("window.setTimeout(`run()`, 1);\n", 1, "setTimeout with a string"),
])
@pytest.mark.parametrize("rel", ["a.js", "a.ts"])
def test_js_dangerous_calls_are_reported_with_their_line(tmp_path, code, line, name, rel):
    guard = _guard(tmp_path, language="javascript")
    assert _found(guard, rel, code) == [(line, _dangerous(name))]


@pytest.mark.parametrize("code", [
    "setTimeout(() => run(), 10);\n",
    "setTimeout(run, 10);\n",
    "// eval(x); new Function('x');\n",
    "/* setTimeout('x', 1) */\n",
    "const s = 'eval(x)';\n",
    "const t = `cp.exec(cmd)`;\n",
    "obj.eval(x);\n",
    "myeval(x);\n",
    "pattern.exec(text);\n",
    "exec(cmd);\n",                       # not the one from child_process
    "const cp = require('child_process');\ncp.spawn('ls', ['-l']);\n",
    "const cp = require('child_process');\ncp.execFile('ls', ['-l']);\n",
    "const s = \"import { exec } from 'child_process'\";\nexec(cmd);\n",
    "const x = 1;\n",
])
def test_js_safe_code_is_not_reported(tmp_path, code):
    guard = _guard(tmp_path, language="javascript")
    assert _found(guard, "a.js", code) == []


def test_js_suggestions_name_a_safer_form(tmp_path):
    guard = _guard(tmp_path, language="javascript")
    code = "const cp = require('child_process');\ncp.exec(cmd);\nsetTimeout('x()', 1);\n"
    suggestions = {v.message: v.suggestion for v in _patterns(guard.check_new_code("a.js", code))}
    assert suggestions[_dangerous("child_process.exec")] == "use execFile or spawn with a list of arguments"
    assert suggestions[_dangerous("setTimeout with a string")] == "pass a function instead of a string"


# ---------- custom patterns ----------

CUSTOM = """forbidden_patterns:
  custom:
    - id: no-print
      languages: [python]
      regex: '\\bprint\\('
      message: use logging instead
    - id: no-todo-api
      regex: 'legacyApi\\.'
""" + NO_TESTS


def test_custom_pattern_reports_each_matching_line(tmp_path):
    guard = _guard(tmp_path, rules=CUSTOM)
    code = "x = 1\nprint(x)\n\nprint(x); print(y)\n"
    violations = _patterns(guard.check_new_code("a.py", code))
    assert [(v.line, v.message, v.suggestion, v.severity) for v in violations] == [
        (2, "forbidden pattern 'no-print': use logging instead", "remove or replace it", "warning"),
        (4, "forbidden pattern 'no-print': use logging instead", "remove or replace it", "warning"),
    ]


def test_custom_pattern_without_message_names_the_id(tmp_path):
    guard = _guard(tmp_path, rules=CUSTOM)
    assert _found(guard, "a.js", "legacyApi.call();\n") == [(1, "forbidden pattern 'no-todo-api'")]


def test_custom_pattern_languages_default_to_all_and_can_be_limited(tmp_path):
    guard = _guard(tmp_path, rules=CUSTOM)
    assert _found(guard, "a.js", "print(x);\n") == []
    assert _found(guard, "a.py", "legacyApi.call()\n") == [(1, "forbidden pattern 'no-todo-api'")]
    assert _found(guard, "a.ts", "legacyApi.call();\n") == [(1, "forbidden pattern 'no-todo-api'")]


@pytest.mark.parametrize("rel, code", [
    ("a.py", "# print(x)\n"),
    ("a.py", "s = 'print(x)'\n"),
    ("a.py", "s = \"\"\"\nprint(x)\n\"\"\"\n"),
    ("a.py", "s = f'print({x})'\n"),
    ("a.js", "// legacyApi.call()\n"),
    ("a.js", "const s = 'legacyApi.call()';\n"),
])
def test_custom_patterns_skip_comments_and_strings(tmp_path, rel, code):
    rules = CUSTOM.replace("      languages: [python]\n", "")
    guard = _guard(tmp_path, rules=rules)
    assert [item["id"] for item in guard.config["forbidden_patterns"]["custom"]] == ["no-print", "no-todo-api"]
    assert _found(guard, rel, code) == []
    # The same pattern outside comments and strings is found
    assert _found(guard, rel, "print(x)\nlegacyApi.call()\n") == [
        (1, "forbidden pattern 'no-print': use logging instead"), (2, "forbidden pattern 'no-todo-api'")]


def test_custom_pattern_for_typescript_only(tmp_path):
    rules = ("forbidden_patterns:\n  custom:\n    - id: no-any\n      languages: typescript\n"
             "      regex: ':\\s*any\\b'\n" + NO_TESTS)
    guard = _guard(tmp_path, rules=rules, language="typescript")
    assert _found(guard, "a.ts", "let v: any = 1;\n") == [(1, "forbidden pattern 'no-any'")]
    assert _found(guard, "a.js", "let v = { k: any };\n") == []


def _warnings(caplog):
    return [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]


@pytest.mark.parametrize("item, reason", [
    ("    - id: bad\n      regex: '('\n", "forbidden_patterns.custom item 'bad': regex cannot be compiled"),
    ("    - id: empty\n      regex: 'x*'\n", "forbidden_patterns.custom item 'empty': regex matches an empty line"),
    ("    - id: none\n", "forbidden_patterns.custom item 'none' is missing regex"),
    ("    - regex: 'print'\n", "forbidden_patterns.custom item 2 is missing id"),
    ("    - just a string\n", "forbidden_patterns.custom item 2 should be a mapping"),
])
def test_invalid_custom_item_is_a_refusal(tmp_path, caplog, item, reason):
    """A pattern dropped forbids less than was written: a refusal of the rules file (design K1, line A1) at the item"""
    rules = ("forbidden_patterns:\n  custom:\n    - id: keep\n      regex: 'keepme'\n" + item + NO_TESTS)
    with caplog.at_level("WARNING", logger="headrace"):
        guard = _guard(tmp_path, rules=rules)
    assert "forbidden_patterns" not in guard.config
    assert any("would loosen the gate" in message and "(forbidden_patterns.custom[2]" in message
               for message in _warnings(caplog)), _warnings(caplog)


@pytest.mark.parametrize("key, value, kept", [
    ("languages", "[cobol]", None),
    ("languages", "[python, cobol]", ["python"]),
    ("languages", "42", None),
    ("message", "[1, 2]", None),
    ("severity", "fatal", None),
])
def test_invalid_optional_key_of_an_item_reverts_to_its_default(tmp_path, caplog, key, value, kept):
    """A wrong message reverts to its default; a wrong languages or severity could loosen the gate: a refusal
    (design K1, line A1)"""
    rules = (f"forbidden_patterns:\n  custom:\n    - id: p\n      regex: 'zzz'\n      {key}: {value}\n" + NO_TESTS)
    with caplog.at_level("WARNING", logger="headrace"):
        guard = _guard(tmp_path, rules=rules)
        violations = _patterns(guard.check_new_code("a.py", "zzz = 1\n"))
    if key != "message":
        assert any("would loosen the gate" in m and f"(forbidden_patterns.custom[1].{key} at line 5" in m
                   for m in _warnings(caplog)), _warnings(caplog)
        return
    item = guard.config["forbidden_patterns"]["custom"][0]
    assert item.get(key) == kept
    assert [(v.message, v.severity) for v in violations] == [("forbidden pattern 'p'", "warning")]
    assert any(f"forbidden_patterns.custom item 'p': {key}" in m for m in _warnings(caplog)), _warnings(caplog)


@pytest.mark.parametrize("rules, fragment", [
    ("forbidden_patterns: [eval]\n", "forbidden_patterns section should be a mapping"),
    ("forbidden_patterns:\n  dangerous_calls: yes please\n", "forbidden_patterns.dangerous_calls should be true or false"),
    ("forbidden_patterns:\n  dangerous_calls: true\n  severity: fatal\n", "forbidden_patterns.severity should be"),
    ("forbidden_patterns:\n  custom: no-print\n", "forbidden_patterns.custom should be a list"),
])
def test_invalid_section_values_are_a_refusal(tmp_path, caplog, rules, fragment):
    """Each could check less than was written: a refusal (design K1, line A1); the built-in rules apply (no pattern)"""
    with caplog.at_level("WARNING", logger="headrace"):
        guard = _guard(tmp_path, rules=rules + NO_TESTS)
        violations = _patterns(guard.check_new_code("a.py", "eval(s)\n"))
    place = fragment.split(" ")[0]
    assert any("would loosen the gate" in message and f"({place} at line " in message
               for message in _warnings(caplog)), _warnings(caplog)
    assert violations == []


def test_null_section_counts_as_not_written(tmp_path, caplog):
    with caplog.at_level("WARNING", logger="headrace"):
        guard = _guard(tmp_path, rules="forbidden_patterns:\n" + NO_TESTS)
        assert _found(guard, "a.py", "eval(s)\n") == []
    assert not any("forbidden_patterns" in message for message in _warnings(caplog))


# ---------- severity and the verdict ----------

def test_section_severity_applies_and_items_override_it(tmp_path):
    rules = ("forbidden_patterns:\n  dangerous_calls: true\n  severity: error\n  custom:\n"
             "    - id: soft\n      regex: 'softly'\n      severity: info\n"
             "    - id: hard\n      regex: 'hardly'\n" + NO_TESTS)
    guard = _guard(tmp_path, rules=rules)
    # Inside a function, so the names raise no module-level constant naming notice
    result = guard.check_new_code("a.py", "eval(s)\ndef f():\n    softly = 1\n    hardly = 2\n")
    assert [(v.line, v.severity) for v in _patterns(result)] == [(1, "error"), (3, "info"), (4, "error")]
    assert result.go_ahead is False
    assert result.risk_score == 30 + 5 + 30


def test_risk_score_follows_the_severity_rule(tmp_path):
    guard = _guard(tmp_path)
    result = guard.check_new_code("a.py", "eval(s)\n")
    assert [v.severity for v in result.violations] == ["warning"]
    assert result.risk_score == 10 and result.go_ahead is True


def test_check_file_reports_patterns_too(tmp_path):
    guard = _guard(tmp_path)
    (guard.project_path / "a.py").write_text("import os\nos.system('ls')\n", encoding="utf-8")
    assert [(v.line, v.message) for v in _patterns(guard.check_file("a.py"))] == [(2, _dangerous("os.system"))]


def test_safe_write_blocks_on_an_error_level_pattern(tmp_path):
    rules = "forbidden_patterns:\n  dangerous_calls: true\n  severity: error\n" + NO_TESTS
    guard = _guard(tmp_path, rules=rules)
    blocked = SafeWriteTool().execute_tool(guard, {"file_path": "a.py", "content": "eval(s)\n"})
    assert blocked["action"] == "blocked"
    assert not (guard.project_path / "a.py").exists()
    written = SafeWriteTool().execute_tool(guard, {"file_path": "b.py", "content": "x = 1\n"})
    assert written["action"] == "written"


def test_unsupported_language_lists_the_check_as_skipped(tmp_path, fake_language):
    guard = _guard(tmp_path, rules=PRESET, language=fake_language)
    result = guard.check_new_code("src/main.zig", "fn main() void {}\n")
    assert f"forbidden patterns (not checked for {fake_language})" in result.skipped_checks
    assert guard.skipped_checks("src/main.zig", "fn main() void {}\n") == result.skipped_checks
    plain = _guard(tmp_path / "plain", rules=NO_TESTS, language=fake_language)
    assert not any("forbidden" in note
                   for note in plain.check_new_code("src/main.zig", "fn main() void {}\n").skipped_checks)


def test_python_parse_error_still_fails_without_pattern_violations(tmp_path):
    guard = _guard(tmp_path)
    result = guard.check_new_code("a.py", "eval(s\n")
    assert [v.type for v in result.violations] == ["parse_error"]


# ---------- explain_violation and rules check ----------

def test_explain_violation_knows_the_pattern_type(tmp_path):
    guard = _guard(tmp_path)
    result = ExplainViolationTool().execute(guard, {"violation_type": "pattern", "message": "m"})
    assert not result["explanation"].startswith("unknown violation type")
    assert len(result["fixes"]) >= 2


def test_rules_check_knows_the_section_and_reports_invalid_items(tmp_path):
    assert "forbidden_patterns" in RULES_TOP_LEVEL_KEYS
    rules = "forbidden_patterns:\n  dangerous_calls: true\n  custom:\n    - id: bad\n      regex: '('\n"
    guard = _guard(tmp_path, rules=rules)
    findings = lint_rules(guard.project_path)
    messages = [(f["level"], f["message"]) for f in findings]
    assert not any("unknown top-level key 'forbidden_patterns'" in m for _, m in messages), messages
    assert any(level == "error" and "(forbidden_patterns.custom[1].regex at line 5 is '(', which cannot be compiled"
               in m for level, m in messages), messages  # a refusal (design K1, line A1)


def test_cli_check_json_lists_pattern_violations(tmp_path, monkeypatch, capsys):
    guard = _guard(tmp_path)
    (guard.project_path / "a.py").write_text("eval(s)\n", encoding="utf-8")
    monkeypatch.chdir(guard.project_path)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", "a.py", "--format", "json"])
    cli.main()
    data = json.loads(capsys.readouterr().out)
    assert [(v["type"], v["line"]) for v in data["violations"]] == [("pattern", 1)]
