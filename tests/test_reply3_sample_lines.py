"""Step D4 of rules per language (the designer's third reply, notes: the sample lines are final; rows R3-06 and
R3-01): the three sample lines of for-0.3.4-from-the-build.md, printed by check exactly (R3-17's naming rule applied:
go and python are written by their names alone), and the values part of a one-file line kept as main prints it,
class 20 methods for every file."""
import sys

import yaml

from _size_limits import CLASS, FILE, FUNCTION, limit

# The project's values where the rules write none: Python's built-in ones, the primary family's (design A, which
# changes the sample lines by the range, the per-family values and the js line of its own built-in values)
PY_FILE, PY_FUNCTION, PY_CLASS = (limit("python", key) for key in (FILE, FUNCTION, CLASS))

GO = "package gen\n\nfunc Make() int {\n\treturn 1\n}\n"
FILES = {"pyproject.toml": "[project]\nname = 'p'\n", "src/core.py": "def f():\n    return 1\n",
         "svc/go.mod": "module ex/svc\n", "svc/gen/gen.go": GO, "svc/api/api.go": GO.replace("gen", "api"),
         "web/app.js": "function f() { return 1; }\n"}
SHARED = {"size": {"overrides": [{"pattern": "svc/gen/**", "max_function_lines": 100, "reason": "generated"}]},
          "languages": {"go": {"size": {"max_file_lines": 400, "max_function_lines": 80}},
                        "js": {"naming": {"files": "kebab-case"}}}}


def _check(root, rules, capsys, monkeypatch, *args):
    from headrace.cli import main
    for rel, text in FILES.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    (root / ".headrace").mkdir(exist_ok=True)
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules, sort_keys=False), encoding="utf-8")
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", *args, "--no-baseline", "--language", "python,go,javascript"])
    try:
        main()
    except SystemExit:
        pass
    # the Analysis line of step 5b follows the Thresholds lines where a file is read without tree-sitter (tests/test_core_analysis_mode.py)
    return [line for line in capsys.readouterr().out.splitlines() if not line.startswith("Analysis:")]


def test_a_go_file_under_an_override_its_family_with_limits_of_its_own(tmp_path, capsys, monkeypatch):
    rules = {**SHARED, "languages": {"go": {"size": {"max_file_lines": 400}}}}
    assert _check(tmp_path, rules, capsys, monkeypatch, "svc/gen/gen.go")[-1] == (
        "Thresholds: file 400 lines, function 100 lines, class 20 methods, range 10 % (file: .headrace/rules.yaml: "
        "languages.go; function: size.overrides 'svc/gen/**'; range: built-in defaults)")


def test_a_directory_with_go(tmp_path, capsys, monkeypatch):
    assert _check(tmp_path, SHARED, capsys, monkeypatch, ".")[-3:] == [
        f"Thresholds: file {PY_FILE} lines, function {PY_FUNCTION} lines, class {PY_CLASS} methods, range 10 %, 1 size "
        "override (.headrace/rules.yaml)",
        f"Thresholds of js = JavaScript + TypeScript: file {limit('js')} lines, function {limit('js', FUNCTION)} "
        "lines, range 10 % (file, function, range: built-in defaults)",
        "Thresholds of go: file 400 lines, function 80 lines, range 10 % (file, function: .headrace/rules.yaml: "
        "languages.go; range: built-in defaults)"]


def test_a_directory_with_python_as_well_the_first_line_unchanged(tmp_path, capsys, monkeypatch):
    rules = {"size": {**SHARED["size"], "max_function_lines": 50},
             "languages": {**SHARED["languages"], "python": {"size": {"max_file_lines": 300}}}}
    lines = _check(tmp_path, rules, capsys, monkeypatch, ".")
    assert lines[-4] == (f"Thresholds: file {PY_FILE} lines, function 50 lines, class {PY_CLASS} methods, range 10 %, 1 "
                         "size override (.headrace/rules.yaml)")
    assert lines[-3] == (f"Thresholds of python: file 300 lines, function 50 lines, class {PY_CLASS} methods, range 10 % "
                         "(file: .headrace/rules.yaml: languages.python; function: .headrace/rules.yaml; class, range: "
                         "built-in defaults)")
