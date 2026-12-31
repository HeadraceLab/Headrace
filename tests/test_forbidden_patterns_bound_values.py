"""forbidden_patterns: a dangerous Python call is the call a name is BOUND to, not a fixed spelling (design K10, Line
A1, rows C09-4 and C09-9; the designer's answer 8 of 2026-12-19: "bind the name to the call, not just the spelling",
and the lead's addendum of 2026-12-22 to the ruling of the design, points 1 to 3).

What is held here, each finding with its twin that is none:
- a name holds a value when EVERY assignment of it in its scope gives that value, a None excepted (so `e = eval; e(s)`
  reports `eval`, and `e = eval; e = print; e(s)` does not); a name bound in any other way (a parameter, a definition, a
  call's result) holds nothing the check can name;
- a module named by a constant (`__import__("os")`, `importlib.import_module("os")`), an attribute named by a constant
  (`getattr(builtins, "eval")`, the constant folded from string literals), `from os import *`, and `.__call__` give the
  bound call; a name computed at run time and a value in a container do not (row N-206, a stated limit);
- `yaml.load` and `yaml.load_all` report a Loader PyYAML builds arbitrary objects with (read in PyYAML 6.0.3:
  `Loader`, `UnsafeLoader`, `CLoader`, `CUnsafeLoader`), pass the others it ships (`SafeLoader`, `CSafeLoader`,
  `BaseLoader`, `CBaseLoader`, `FullLoader`, `CFullLoader`), and a Loader the check cannot name gives no finding and a
  note in the result naming the call and its line as not judged; `yaml.unsafe_load` and `yaml.unsafe_load_all` report;
  a load with the full loader, written `yaml.load(s, Loader=yaml.FullLoader)` or `yaml.full_load(s)`, passes with a
  note that the PyYAML the project installs is not read;
- a finding through a binding names the bound call at the line of the call, so ignore_names written for the name
  matches it;
- a name is read in the order of the text, up to the call in the scope that holds it and at the end of the body in a
  scope around the function (the designer's letter 4 (c) of 2026-12-23), and a name another body binds under global
  or nonlocal by his three steps (his answer of 2026-12-23 to the sixth file; the table OTHER_BODY);
- where the check is off (the default) nothing moves: no finding and no note.
"""
import json
import sys

import pytest

import _changelog
from headrace import Headrace
from headrace.checkers.patterns import ForbiddenPatternChecker

ON = {"dangerous_calls": True}
OFF = {"dangerous_calls": False}
PRESET = "forbidden_patterns:\n  dangerous_calls: true\ntest_presence:\n  enabled: false\n"
NOT_JUDGED_RULE = "yaml Loader not named"
FULL_RULE = "yaml FullLoader on PyYAML's version"
FULL = "the Loader of yaml.load at line 2 is FullLoader, passed as PyYAML 5.4 and later build it"
FULL_NOTE = f"a.py: {FULL}; the PyYAML the project installs is not read, and before 5.4 it built instances"


def _full_note(call, line=2):
    """The note of a load with the full loader, for a call as it is bound and its line"""
    return FULL_NOTE.replace("yaml.load at line 2", f"{call} at line {line}")


def _found(code, config=ON):
    checker = ForbiddenPatternChecker(config)
    return [(v.line, v.message) for v in checker.check(code, "python", file_path="a.py")]


def _dangerous(name):
    return f"forbidden pattern '{name}': dangerous call"


# ---------- C09-4: a name that holds a dangerous callable ----------

BOUND = [
    # (code, line of the call, the bound call it names)
    ("e = eval\ne(s)\n", 2, "eval"),
    ("import os\nrun = os.system\nrun(cmd)\n", 3, "os.system"),
    ("from os import system as s\nrun = s\nrun(cmd)\n", 3, "os.system"),
    ("import builtins\ne = builtins.eval\ne(s)\n", 3, "eval"),
    ("e = None\ne = eval\ne(s)\n", 3, "eval"),  # a None excepted
    ("e = eval\nf = e\nf(s)\n", 3, "eval"),  # an alias of an alias
    ("a = b = eval\nb(s)\n", 2, "eval"),
    ("e: object = eval\ne(s)\n", 2, "eval"),
    ("def run(s):\n    e = eval\n    return e(s)\n", 3, "eval"),
    ("e = eval\ndef run(s):\n    return e(s)\n", 3, "eval"),  # a module binding seen from a function
    ("import pickle\nload = pickle.loads\nload(b)\n", 3, "pickle.loads"),
    ("import subprocess\nrun = subprocess.run\nrun(c, shell=True)\n", 3, "subprocess.run with shell=True"),
]


@pytest.mark.parametrize("code, line, name", BOUND)
def test_a_name_that_holds_a_dangerous_call_reports_the_bound_call_at_the_line_of_the_call(code, line, name):
    assert _found(code) == [(line, _dangerous(name))]


NOT_BOUND = [
    # the twins: the name holds something else, or not only the dangerous value, or nothing the check can name
    "e = print\ne(s)\n",
    "e = eval\ne = print\ne(s)\n",  # not every assignment gives the value
    "e = eval\ne = make()\ne(s)\n",
    "e = None\ne(s)\n",
    "e = eval\nfor e in handlers:\n    e(s)\n",  # bound otherwise too
    "e = eval\ndef e(s):\n    return s\ne(s)\n",
    "def run(e, s):\n    return e(s)\n",  # a parameter holds nothing the check can name
    "def setup():\n    e = eval\ndef run(s):\n    return e(s)\n",  # the binding of another function
    "import os\nrun = os.getcwd\nrun()\n",
    "e = f = None\ne(s)\n",
    "e = e\ne(s)\n",  # a cycle names nothing
    "a = b\nb = a\na(s)\n",
    "import subprocess\nrun = subprocess.run\nrun(c, shell=False)\n",
]


@pytest.mark.parametrize("code", NOT_BOUND)
def test_a_name_that_does_not_hold_the_dangerous_call_is_none(code):
    assert _found(code) == []


def test_the_twin_of_every_assignment_reports_and_one_other_assignment_silences():
    assert _found("e = eval\ne = eval\ne(s)\n") == [(3, _dangerous("eval"))]
    assert _found("e = eval\ne = print\ne(s)\n") == []


@pytest.mark.parametrize("code, line, name", [
    ('__import__("os").system(s)\n', 1, "os.system"),
    ('__import__("os.path").system(s)\n', 1, "os.system"),  # __import__ gives the top package
    ('import importlib\nimportlib.import_module("os").system(s)\n', 2, "os.system"),
    ('from importlib import import_module\nimport_module("pickle").loads(b)\n', 2, "pickle.loads"),
    ('import builtins\ngetattr(builtins, "eval")(s)\n', 2, "eval"),
    ('import builtins\ngetattr(builtins, "ev" + "al")(s)\n', 2, "eval"),  # a constant of string literals, folded
    ('import os\ngetattr(os, "sys" "tem")(s)\n', 2, "os.system"),
    ('getattr(__import__("os"), "system")(s)\n', 1, "os.system"),
    ("from os import *\nsystem(s)\n", 2, "os.system"),
    ("from pickle import *\nloads(b)\n", 2, "pickle.loads"),
    ("import os\nos.system.__call__(s)\n", 2, "os.system"),
    ("eval.__call__(s)\n", 1, "eval"),
])
def test_a_module_or_attribute_named_by_a_constant_star_imports_and_call_report_the_bound_call(code, line, name):
    assert _found(code) == [(line, _dangerous(name))]


@pytest.mark.parametrize("code", [
    "getattr(o, name)(s)\n",  # a name computed at run time (N-206)
    'import builtins\ngetattr(builtins, name)(s)\n',
    'import builtins\ngetattr(builtins, "print")(s)\n',
    "[eval][0](s)\n",  # a value in a container (N-206)
    "__import__(name).system(s)\n",
    '__import__("mylib").system(s)\n',
    '__import__("os", fromlist=["path"]).system(s)\n',  # with a fromlist: not followed
    'import importlib\nimportlib.import_module(".os", "pkg").system(s)\n',  # relative: not followed
    'def __import__(name):\n    return name\n__import__("os").system(s)\n',  # the project's own __import__
    'def getattr(o, n):\n    return print\ngetattr(builtins, "eval")(s)\n',
    "from os import *\nfrom mylib import *\nsystem(s)\n",  # the last star import is not one the check knows
    "from os import *\ndef system(s):\n    return s\nsystem(s)\n",
    "from json import *\nloads(b)\n",
    "import os\nos.getcwd.__call__()\n",
])
def test_the_twins_a_computed_name_a_container_or_another_binding_are_none(code):
    assert _found(code) == []


def test_star_import_keeps_the_built_in_it_does_not_name():
    """A star import from a module whose name with the call is no dangerous call leaves the built-in as it was"""
    assert _found("from os import *\neval(s)\n") == [(2, _dangerous("eval"))]


# ---------- C09-9: yaml.load and its Loader ----------

UNSAFE = ["yaml.Loader", "yaml.UnsafeLoader", "yaml.CLoader", "yaml.CUnsafeLoader", "yaml.loader.Loader",
          "yaml.loader.UnsafeLoader", "yaml.cyaml.CLoader", "yaml.cyaml.CUnsafeLoader"]
SAFE = ["yaml.SafeLoader", "yaml.CSafeLoader", "yaml.BaseLoader", "yaml.CBaseLoader", "yaml.FullLoader",
        "yaml.CFullLoader", "yaml.loader.SafeLoader", "yaml.cyaml.CSafeLoader"]


@pytest.mark.parametrize("loader", UNSAFE)
@pytest.mark.parametrize("form", ["yaml.load(s, Loader={})", "yaml.load(s, {})", "yaml.load_all(s, Loader={})"])
def test_a_loader_that_builds_arbitrary_objects_reports(loader, form):
    code = f"import yaml\nimport yaml.loader\nimport yaml.cyaml\n{form.format(loader)}\n"
    name = form.split("(", 1)[0]
    assert _found(code) == [(4, _dangerous(f"{name} with an unsafe Loader"))]


@pytest.mark.parametrize("loader", SAFE)
@pytest.mark.parametrize("form", ["yaml.load(s, Loader={})", "yaml.load(s, {})", "yaml.load_all(s, Loader={})"])
def test_a_loader_that_builds_no_arbitrary_object_is_none(loader, form):
    code = f"import yaml\nimport yaml.loader\nimport yaml.cyaml\n{form.format(loader)}\n"
    assert _found(code) == []


@pytest.mark.parametrize("code, line, name", [
    ("from yaml import Loader as L\nimport yaml\nyaml.load(s, Loader=L)\n", 3, "yaml.load with an unsafe Loader"),
    ("import yaml\nL = yaml.UnsafeLoader\nyaml.load(s, Loader=L)\n", 3, "yaml.load with an unsafe Loader"),
    ("import yaml as y\ny.load(s, Loader=y.Loader)\n", 2, "yaml.load with an unsafe Loader"),
    ("from yaml import load, CLoader\nload(s, CLoader)\n", 2, "yaml.load with an unsafe Loader"),
    ("import yaml\nyaml.unsafe_load(s)\n", 2, "yaml.unsafe_load"),
    ("import yaml\nyaml.unsafe_load_all(s)\n", 2, "yaml.unsafe_load_all"),
    ("from yaml import unsafe_load as u\nu(s)\n", 2, "yaml.unsafe_load"),
    ("import yaml\nyaml.load_all(s)\n", 2, "yaml.load_all without Loader"),
    ("import yaml\nyaml.load(s)\n", 2, "yaml.load without Loader"),
    ("import yaml\nyaml.load(\n    s,\n    Loader=yaml.Loader,\n)\n", 2, "yaml.load with an unsafe Loader"),
])
def test_the_yaml_forms_that_report_name_the_call(code, line, name):
    assert _found(code) == [(line, _dangerous(name))]


@pytest.mark.parametrize("code", [
    "from yaml import SafeLoader as L\nimport yaml\nyaml.load(s, Loader=L)\n",
    "import yaml\nL = yaml.CSafeLoader\nyaml.load(s, Loader=L)\n",
    "import yaml as y\ny.load(s, Loader=y.SafeLoader)\n",
    "import yaml\nyaml.safe_load(s)\nyaml.safe_load_all(s)\nyaml.full_load(s)\nyaml.full_load_all(s)\n",
    "import yaml\nyaml.unsafe_dump(s)\n",
    "import mylib\nmylib.unsafe_load(s)\nmylib.load(s, mylib.Loader)\n",
    "try:\n    from yaml import CSafeLoader as L\nexcept ImportError:\n    from yaml import SafeLoader as L\n"
    "import yaml\nyaml.load(s, Loader=L)\n",
])
def test_the_yaml_twins_are_none(code):
    assert _found(code) == []


NOT_NAMED = [
    # (code, line of the call): a Loader the check cannot name
    ("import yaml\nyaml.load(s, Loader=loader)\n", 2),
    ("import yaml\nyaml.load(s, **options)\n", 2),
    ("import yaml\nyaml.load(s, *rest)\n", 2),
    ("import yaml\nclass Mine(yaml.SafeLoader):\n    pass\nyaml.load(s, Loader=Mine)\n", 4),
    ("import yaml\nL = yaml.SafeLoader\nL = yaml.Loader\nyaml.load(s, Loader=L)\n", 4),  # not every assignment agrees
    ("import yaml\nyaml.load_all(s, Loader=pick())\n", 2),
    ("import yaml\nyaml.load(s, Loader=None)\n", 2),
]


@pytest.mark.parametrize("code, line", NOT_NAMED)
def test_a_loader_the_check_cannot_name_gives_no_finding(code, line):
    assert _found(code) == []


def _project(tmp_path, code, rules=PRESET):
    root = tmp_path / "p"
    (root / ".headrace").mkdir(parents=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    (root / "a.py").write_text(code, encoding="utf-8")
    return root


def _not_judged(line, name="yaml.load"):
    return f"a.py: the Loader of {name} at line {line} is not one the check can name, so the call is not judged"


@pytest.mark.parametrize("code, line", NOT_NAMED)
def test_a_loader_the_check_cannot_name_is_said_in_the_result_with_its_call_and_line(tmp_path, code, line):
    name = "yaml.load_all" if "load_all" in code else "yaml.load"
    result = Headrace(str(_project(tmp_path, code)), language="python").check_file("a.py")
    assert [v for v in result.violations if v.type == "pattern"] == []
    assert [(record.cause, record.rule, record.file, record.at, record.checks) for record in result.skips] == [
        ("step_not_run", NOT_JUDGED_RULE, "a.py", line, ("pattern",))]
    assert result.skipped_checks.count(_not_judged(line, name)) == 1


@pytest.mark.parametrize("code", [
    "import yaml\nyaml.load(s, Loader=yaml.SafeLoader)\n",
    "import yaml\nyaml.load(s, Loader=yaml.Loader)\n",
    "import yaml\nyaml.load(s)\n",
])
def test_a_loader_the_check_names_or_no_loader_says_nothing_of_judging(tmp_path, code):
    result = Headrace(str(_project(tmp_path, code)), language="python").check_file("a.py")
    assert result.skips == [] and not any("is not judged" in note for note in result.skipped_checks)


@pytest.mark.parametrize("code, rule, note", [
    ("import yaml\nyaml.load(s, Loader=loader)\n", NOT_JUDGED_RULE, _not_judged(2)),
    ("import yaml\nyaml.load(s, Loader=yaml.FullLoader)\n", FULL_RULE, FULL_NOTE),  # the fifth look's k10a1e-5
    ("import yaml\nyaml.full_load(s)\n", FULL_RULE, _full_note("yaml.full_load")),  # ... and its k10a1e-6
])
def test_the_note_is_one_answer_on_the_command_line_and_the_mcp_tool(tmp_path, monkeypatch, capsys, code, rule, note):
    from headrace.cli import main
    from headrace.tools import get_all_tools
    root = _project(tmp_path, code)
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", "a.py", "--format", "json"])
    main()
    cli = json.loads(capsys.readouterr().out)
    tool = next(tool for tool in get_all_tools() if tool.get_name() == "check_file")
    mcp = tool.execute_tool(Headrace(str(root), language="python"), {"file_path": "a.py"})
    for answer in (cli, mcp):
        assert [(record["rule"], record["at"]) for record in answer["skips"]] == [(rule, 2)], answer
        assert answer["skipped_checks"].count(note) == 1, answer


def test_ignore_names_for_yaml_load_leaves_out_the_finding_and_the_note(tmp_path):
    rules = PRESET.replace("dangerous_calls: true\n", "dangerous_calls: true\n  ignore_names: [yaml.load]\n")
    code = ("import yaml\nyaml.load(s, Loader=yaml.Loader)\nyaml.load(s, Loader=loader)\n"
            "yaml.load(s, Loader=yaml.FullLoader)\n")
    result = Headrace(str(_project(tmp_path, code, rules)), language="python").check_file("a.py")
    assert [v for v in result.violations if v.type == "pattern"] == [] and result.skips == []


# ---------- ignore_names written for the name keeps matching ----------

@pytest.mark.parametrize("code, ignored", [
    ("e = eval\ne(s)\n", "eval"),
    ("import os\nrun = os.system\nrun(c)\n", "system"),
    ('__import__("os").system(s)\n', "os.system"),
    ("import yaml\nyaml.load(s, Loader=yaml.Loader)\n", "yaml.load"),
    ("import yaml\nyaml.unsafe_load(s)\n", "unsafe_load"),
])
def test_ignore_names_written_for_the_bound_name_matches_the_finding(code, ignored):
    assert _found(code) != []
    assert _found(code, {"dangerous_calls": True, "ignore_names": [ignored]}) == []


# ---------- nothing moves where the check is off ----------

EVERY_NEW_FORM = ([code for code, _, _ in BOUND] + [
    '__import__("os").system(s)\n', 'import builtins\ngetattr(builtins, "ev" + "al")(s)\n',
    "from os import *\nsystem(s)\n", "import os\nos.system.__call__(s)\n",
    "import yaml\nyaml.load(s, Loader=yaml.Loader)\n", "import yaml\nyaml.unsafe_load(s)\n",
    "import yaml\nyaml.load_all(s)\n"] + [code for code, _ in NOT_NAMED])


@pytest.mark.parametrize("code", EVERY_NEW_FORM)
def test_where_the_check_is_off_no_new_form_gives_a_finding(code):
    assert _found(code, OFF) == []


@pytest.mark.parametrize("code", [code for code, _ in NOT_NAMED] + [
    "e = eval\ne(s)\n", "import yaml\nyaml.load(s, Loader=yaml.FullLoader)\n", "import yaml\nyaml.full_load(s)\n"])
def test_where_the_check_is_off_the_result_has_no_finding_and_no_note(tmp_path, code):
    result = Headrace(str(_project(tmp_path, code, "test_presence:\n  enabled: false\n")),
                      language="python").check_file("a.py")
    assert [v for v in result.violations if v.type == "pattern"] == []
    assert result.skips == [] and not any("is not judged" in note for note in result.skipped_checks)


# ---------- before the call: the call's own scope by the text, a scope around it as built ----------
# (the designer's objection of 2026-12-22, and the lead's ruling of 18:45: inputs (i) to (viii) of
# structure/out/design-k10-before-the-call-20261222.md)

def test_python_judges_the_bindings_of_the_call_s_own_scope_before_the_call():
    """The call's own scope is read in the order of the text: an assignment after the call does not count, and one
    before it does (both asserts were the other way round while Python read a scope without regard to order)"""
    assert _found("e = eval\ne(s)\ne = print\n") == [(2, _dangerous("eval"))]
    assert _found("e(s)\ne = eval\n") == []


OWN_SCOPE = [
    # (code, expected): the inputs of the note for the call's own scope, in a function
    ("def f(s):\n    e = eval\n    return e(s)\n", [(3, _dangerous("eval"))]),  # (i)
    ("def f(s):\n    e = eval\n    e(s)\n    e = print\n", [(3, _dangerous("eval"))]),  # (ii)
    ("def f(s):\n    e = print\n    e(s)\n    e = eval\n", []),  # (iii)
    ("def f(s, c):\n    e = eval\n    if c:\n        e = print\n    e(s)\n", []),  # (vi)
    # a name bound in the function only below the call is a local not yet bound: no scope around it is read
    ("import os\ndef f(c):\n    os.system(c)\n    import os\n", []),
    ("e = eval\ndef f(s):\n    e(s)\n    e = print\n", []),
    # every form of binding counts by its place
    # a loop target, then an assignment after it: the assignment answers (reading R; the third look's k10a1c-1)
    ("def f(s):\n    for e in [print]:\n        pass\n    e = eval\n    e(s)\n", [(5, _dangerous("eval"))]),
    ("def f(s):\n    e = eval\n    with open(s) as e:\n        e(s)\n", []),
    ("def f(c):\n    import os\n    os.system(c)\n", [(3, _dangerous("os.system"))]),
    ("def f(c):\n    from os import system\n    system(c)\n    def system(c):\n        return c\n",
     [(3, _dangerous("os.system"))]),
    # at module level a name bound only below the call is the built-in
    ("eval(s)\ndef eval(s):\n    return s\n", [(1, _dangerous("eval"))]),
    ("eval(s)\neval = print\n", [(1, _dangerous("eval"))]),
    # in a class body, the module's
    ("e = eval\nclass A:\n    y = e(s)\n    e = print\n", [(3, _dangerous("eval"))]),
    ("e = print\nclass A:\n    y = e(s)\n    e = eval\n", []),
]


@pytest.mark.parametrize("code, expected", OWN_SCOPE)
def test_the_call_s_own_scope_is_read_by_the_bindings_above_the_call(code, expected):
    assert _found(code) == expected


ENCLOSING = [
    # (code, expected): a name bound in a scope around the function that holds the call is read as that scope
    # stands when its own body has been built, wherever the function stands in it (the designer's letter 4 (c) of
    # 2026-12-23; (iv) starts against main, which followed no assignment)
    ("e = eval\ndef f(s):\n    return e(s)\n", [(3, _dangerous("eval"))]),  # (iv)
    ("def f(s):\n    return e(s)\ne = eval\n", [(2, _dangerous("eval"))]),  # (v)
    ("e = eval\ndef f(s):\n    return e(s)\ne = print\n", []),  # (vii)
    ("def run(s):\n    return eval(s)\n\ndef eval(s):\n    return s\n", []),  # (viii)
    ("def outer():\n    def inner(s):\n        return e(s)\n    e = eval\n    return inner\n",
     [(3, _dangerous("eval"))]),
]


@pytest.mark.parametrize("code, expected", ENCLOSING)
def test_a_name_bound_around_the_function_is_read_as_that_scope_is_built(code, expected):
    assert _found(code) == expected


# ---------- the independent look of 2026-12-22 (k10a1-1, k10a1-x1, k10a1-2, k10a1-3, k10a1-4, k10a1-6) ----------

@pytest.mark.parametrize("code, expected", [
    # k10a1-1: an eager comprehension runs where it stands: a name it does not bind is read at its place
    ("e = eval\nr = [e(s) for s in xs]\ne = print\n", [(2, _dangerous("eval"))]),
    ("e = eval\nr = {e(s) for s in xs}\ne = print\n", [(2, _dangerous("eval"))]),
    ("e = eval\nr = {k: e(s) for k, s in xs}\ne = print\n", [(2, _dangerous("eval"))]),
    ("def f(xs):\n    r = [e(s) for s in xs]\n    e = eval\n", []),
    ("def f(t):\n    e = eval\n    r = [e(s) for s in e(t)]\n    e = print\n",
     [(3, _dangerous("eval")), (3, _dangerous("eval"))]),
    ("e = print\nr = [e(s) for s in xs]\ne = eval\n", []),
    # its own variables are its own
    ("e = eval\nr = [e(s) for e in [print]]\n", []),
    # a generator expression runs later, as a function does: the scope around it is read as built, at its end.
    # (ROW 23 of the list, a generator read at both times, was BUILT on the designer's answer E3 (c) of 2026-12-25
    # and TAKEN BACK the same day: the look k10a1m found a true finding of the previous release lost where both
    # times call the built-in, `list(eval(s) for s in xs)` above `from builtins import eval`, and by the lead's
    # decision made before the look the row is not mended again. Rows of the table hold the look's inputs.)
    ("e = eval\ng = (e(s) for s in xs)\ne = print\n", []),
    ("g = (e(s) for s in xs)\ne = eval\n", [(1, _dangerous("eval"))]),
    ("e = eval\ndef f(xs):\n    return (e(s) for s in xs)\n", [(3, _dangerous("eval"))]),
    # ... also where the statement itself consumes the generator: the false finding of the tuple assignment stands
    # again, the two forms below an import stay missed, and a generator made above the import is reported
    ("import os\nfrom json import loads as run\nrun, rows = os.system, list(run(c) for c in cs)\n",
     [(3, _dangerous("os.system"))]),
    ("from os import system\nsystem = any(system(c) for c in cs)\n", []),
    ("from os import system\nsystem, *rest = (system(c) for c in cs)\n", []),
    ("g = (system(c) for c in cs)\nfrom os import system\nlist(g)\n", [(1, _dangerous("os.system"))]),
    # ... the first iterable of a generator is no part of it: it runs where the generator is made
    ("e = eval\ng = (s for s in e(t))\ne = print\n", [(2, _dangerous("eval"))]),
])
def test_an_eager_comprehension_reads_the_scope_around_it_at_its_place(code, expected):
    assert _found(code) == expected


@pytest.mark.parametrize("code, expected", [
    # k10a1-x1: a class body runs when its class statement runs: the module above the class statement counts
    ("e = eval\nclass A:\n    y = e(s)\ne = print\n", [(3, _dangerous("eval"))]),
    ("class A:\n    y = e(s)\ne = eval\n", []),
    ("e = print\nclass A:\n    y = e(s)\ne = eval\n", []),
    # a name the class binds only below the call: the module at the class statement
    ("e = eval\nclass A:\n    y = e(s)\n    e = print\ne = print\n", [(3, _dangerous("eval"))]),
    # a method is a function: the scopes around it are read as built, at the end of their bodies
    ("class A:\n    def m(self, s):\n        return e(s)\ne = eval\n", [(3, _dangerous("eval"))]),
    # a class in a function reads the function at the class statement
    ("def f(s):\n    e = eval\n    class A:\n        y = e(s)\n    e = print\n", [(4, _dangerous("eval"))]),
])
def test_a_class_body_reads_the_scope_around_it_at_the_class_statement(code, expected):
    assert _found(code) == expected


@pytest.mark.parametrize("code, expected", [
    # k10a1-4: forms that reported on main and stop: a call above its own scope's import of the name
    ("system(c)\nfrom os import system\n", []),
    ("def system(c):\n    return c\nsystem(c)\nfrom os import system\n", []),
    ("import os\ndef f(c):\n    os.system(c)\n    import os\n", []),
    # k10a1-6: a star import counts from where it stands
    ("system(s)\nfrom os import *\n", []),
    ("def f(s):\n    return system(s)\nfrom os import *\n", [(2, _dangerous("os.system"))]),
])
def test_a_binding_below_the_call_in_its_own_scope_does_not_count(code, expected):
    assert _found(code) == expected


@pytest.mark.parametrize("code, expected", [
    # The check's k10a1g-x1: os.system(c) above import os keeps main's finding where nothing binds os above the call
    # (a name not yet bound is read as the call spells it) ...
    ("os.system(c)\nimport os\n", [(1, _dangerous("os.system"))]),
    ("class Box:\n    os.system(c)\n    import os\n", [(2, _dangerous("os.system"))]),
    # ... and stops where a binding stands above the call, which answers there (main reported os.system, its import
    # counting without order; the row S5 of the table OTHER_BODY measures it): an assignment, a None, a def;
    ("os = make()\nos.system(c)\nimport os\n", []),
    ("os = None\nos.system(c)\nimport os\n", []),
    ("def os():\n    pass\nos.system(c)\nimport os\n", []),
    # in a class body, the module's binding above the class statement
    ("os = make()\nclass Box:\n    os.system(c)\n    import os\n", []),
    # Met with it: where the binding below the call is no import of that module, the name not yet bound is read as
    # the call spells it all the same, so the call is reported where main, which read the binding below, reported
    # nothing (Python finds no such name at that call)
    ("os.system(c)\nos = wrap()\n", [(1, _dangerous("os.system"))]),
    ("os.system(c)\nimport fakeos as os\n", [(1, _dangerous("os.system"))]),
])
def test_a_call_above_the_import_of_its_name_is_read_by_what_stands_above_it(code, expected):
    assert _found(code) == expected


def _counted(code):
    """The lines of the binder's module run while the check reads code: the work itself, loops within a read
    included (k10a1b-6: counting the reads of an expression alone would not see a scan put back into each read)"""
    import sys
    from headrace.checkers.dangerous_calls import python
    source = python.__file__
    lines = [0]

    def trace(frame, event, arg):
        if frame.f_code.co_filename != source:
            return None
        if event == "line":
            lines[0] += 1
        return trace
    previous = sys.gettrace()
    sys.settrace(trace)
    try:
        found = _found(code)
    finally:
        sys.settrace(previous)
    return found, lines[0]


@pytest.mark.parametrize("line", ["x = x\n", "x = x.strip()\n", "x = x.__call__\n"])
def test_the_work_is_linear_in_the_rebindings_of_one_name(line):
    """k10a1-2: a long run of rebindings of one name is read once each, in the order of the text (the lines run at 2n
    are about twice those at n)"""
    def code(n):
        return "x = eval\n" + line * n + "x(s)\ndef f(s):\n    return x(s)\n"
    found_n, work_n = _counted(code(400))
    found_2n, work_2n = _counted(code(800))
    assert [message for _, message in found_n] == [message for _, message in found_2n]
    assert work_2n <= 2.2 * work_n, (work_n, work_2n)


def test_the_work_is_linear_in_the_nonlocal_names_of_one_body():
    """Ledger row N-304 (the check's k10a1f-x3): a body that declares n names nonlocal and binds each is walked once
    for each function that receives its bindings, not once for each name (the lines run at 2n are about twice those
    at n; walked once for each name, they are about four times)"""
    def code(n):
        names = [f"v{i}" for i in range(n)]
        return ("def outer(s):\n" + "".join(f"    {name} = 0\n" for name in names)
                + "    def inner():\n        nonlocal " + ", ".join(names) + "\n"
                + "".join(f"        {name} = 1\n" for name in names) + "    return eval(s)\n")
    found_n, work_n = _counted(code(200))
    found_2n, work_2n = _counted(code(400))
    assert [message for _, message in found_n] == [message for _, message in found_2n] == [_dangerous("eval")]
    assert work_2n <= 2.2 * work_n, (work_n, work_2n)


def test_a_long_chain_of_aliases_is_read_without_a_bound_of_links():
    code = "a0 = eval\n" + "".join(f"a{i} = a{i - 1}\n" for i in range(1, 300)) + "a10(s)\na299(s)\n"
    assert _found(code) == [(301, _dangerous("eval")), (302, _dangerous("eval"))]


def test_a_long_method_chain_is_read_without_recursion():
    """k10a1-3: an expression of n attributes and calls is read in a loop: under a recursion limit far below n the
    check still gives its answer, and an error-level finding never comes of it. The chain is 400 links, about 800
    levels of the syntax tree, and is not to be made longer: the parser of Python 3.11 bounds the depth of the tree
    it builds by the interpreter's recursion limit, and under the default limit it refuses a chain of 1,500 links"""
    import inspect
    import sys
    code = "q = base" + ".where(c)" * 400 + "\nq(s)\n__import__('os').system(s)\n"
    tree = __import__("ast").parse(code)
    checker = ForbiddenPatternChecker(ON)
    limit = sys.getrecursionlimit()
    sys.setrecursionlimit(len(inspect.stack()) + 150)
    try:
        found = [(v.line, v.message) for v in checker.check(code, "python", tree=tree, file_path="a.py")]
    finally:
        sys.setrecursionlimit(limit)
    assert found == [(3, _dangerous("os.system"))]


# ---------- the second look of 2026-12-22 (k10a1b-3, -4, -5, -8) ----------

def test_a_bare_annotation_binds_nothing():
    """k10a1b-4: `runner: Callable[[str], int]` gives the name no value: it neither answers nor silences the
    assignment that follows (announced: a finding that appears on typed code)"""
    code = "import os\ndef f(cmd):\n    runner: Callable[[str], int]\n    runner = os.system\n    runner(cmd)\n"
    assert _found(code) == [(5, _dangerous("os.system"))]
    assert _found("e = eval\ne: Callable\ne(s)\n") == [(3, _dangerous("eval"))]
    # at module level a bare annotation binds nothing: the built-in answers (the third look's k10a1c-13)
    assert _found("eval: Callable\neval(s)\n") == [(2, _dangerous("eval"))]


def test_a_loop_body_is_read_in_the_order_of_the_text_not_the_run():
    """k10a1b-3: a call that a later pass of a loop reaches with the name rebound below it is not reported (a stated
    limit, CONFIG.md); the twin with the binding above the call in the loop body is reported"""
    loop = ("import os\ndef run_all(cmds):\n    runner = None\n    for c in cmds:\n        if runner:\n"
            "            runner(c)\n        runner = os.system\n")
    assert _found(loop) == []
    assert _found(loop.replace("    runner = None\n", "")) == []
    above = "import os\ndef run_all(cmds):\n    for c in cmds:\n        runner = os.system\n        runner(c)\n"
    assert _found(above) == [(5, _dangerous("os.system"))]


@pytest.mark.parametrize("code, expected", [
    # The look k10a1k-1 and -x1 (one cause; the lead's rule of 2026-12-25): what a statement binds takes effect when
    # its value has been made, so it never answers a read that lies inside that statement. A comprehension runs in
    # place and reads the scope around it; where it ENDS the statement, the statement's own binding stood at the
    # very place the comprehension read at, and counted. Under global the built-in answers on the first call
    ("def run(xs):\n    global exec\n    exec = [exec(s) for s in xs]\n", [(3, _dangerous("exec"))]),
    ("class Box:\n    global exec\n    exec = [exec(s) for s in xs]\n", [(3, _dangerous("exec"))]),
    # ... an import above answers inside the comprehension, whatever statement the comprehension ends: an
    # assignment, an annotated and an augmented one, `a or [...]`, a set, a dict and a nested comprehension, an
    # assignment expression whose value it is, a loop's iterable (the target is bound after it), a class statement
    ("from os import system\nsystem = [system(c) for c in cs]\n", [(2, _dangerous("os.system"))]),
    ("from os import system\nsystem: list = [system(c) for c in cs]\n", [(2, _dangerous("os.system"))]),
    ("from os import system\nsystem += [system(c) for c in cs]\n", [(2, _dangerous("os.system"))]),
    ("from os import system\nsystem = cs or [system(c) for c in cs]\n", [(2, _dangerous("os.system"))]),
    ("from os import system\nsystem = {system(c) for c in cs}\n", [(2, _dangerous("os.system"))]),
    ("from os import system\nsystem = {c: system(c) for c in cs}\n", [(2, _dangerous("os.system"))]),
    ("from os import system\nsystem = [[system(c) for c in row] for row in rows]\n",
     [(2, _dangerous("os.system"))]),
    ("from os import system\ny = (system := [system(c) for c in cs])\n", [(2, _dangerous("os.system"))]),
    ("from os import system\nfor system in [system(c) for c in cs]:\n    pass\n", [(2, _dangerous("os.system"))]),
    ("from os import system as Box\nclass Box:\n    r = [Box(c) for c in cs]\n", [(3, _dangerous("os.system"))]),
    ("def run(cs):\n    from os import system\n    system = [system(c) for c in cs]\n",
     [(3, _dangerous("os.system"))]),
    # ... and in a tuple assignment the other element does not answer inside the comprehension: the import above
    # does (a safe one: nothing; the fault reported os.system, which Python does not call there); under global the
    # first call reaches the built-in, whatever the other element is
    ("import os\nfrom json import loads as run\nrun, rows = os.system, [run(c) for c in cs]\n", []),
    ("import os\ndef run(cs):\n    global exec\n    exec, rows = os.system, [exec(c) for c in cs]\n",
     [(4, _dangerous("exec"))]),
    ("def run(cs):\n    global exec\n    exec, rows = print, [exec(c) for c in cs]\n", [(3, _dangerous("exec"))]),
    # The same rule for the name of an except clause: it is bound when the exception has been matched, so it does
    # not answer a read inside the clause's own type expression (it was placed at the start of the clause)
    ("from os import system\ntry:\n    go()\nexcept system(c) as system:\n    pass\n",
     [(4, _dangerous("os.system"))]),
    # Pins, right before and after: the name of a `with` item is bound after the item's value; a binding above the
    # statement answers inside it; a call that only wraps the comprehension ends the statement after it; and a
    # generator expression runs later, so the scope is read as built, where the name is the generator itself
    ("from os import system\nwith [system(c) for c in cs] as system:\n    pass\n", [(2, _dangerous("os.system"))]),
    ("from os import system\nsystem = print\nsystem = [system(c) for c in cs]\n", []),
    ("def run(xs):\n    global exec\n    exec = list([exec(s) for s in xs])\n", [(3, _dangerous("exec"))]),
    ("from os import system\nsystem = (system(c) for c in cs)\n", []),
    # ROW 22 of the list (the designer's answer E3 (c) of 2026-12-25): the rule applied to an assignment expression.
    # What it binds takes effect when its value has been made, so it does not answer a read inside its own value,
    # also where a comprehension holds both: the bindings above answer, which is what Python calls on the first
    # pass (a later pass calls what the first one bound)
    ("from os import system\nr = [(system := system(c)) for c in cs]\n", [(2, _dangerous("os.system"))]),
    ("from os import system\nr = {(system := system(c)) for c in cs}\n", [(2, _dangerous("os.system"))]),
    ("from os import system\nr = {c: (system := system(c)) for c in cs}\n", [(2, _dangerous("os.system"))]),
    ("from os import system\nr = [[(system := system(c)) for c in cs] for cs in rows]\n",
     [(2, _dangerous("os.system"))]),
    ("from os import system\nr = [(system := [system(c) for c in cs]) for cs in rows]\n",
     [(2, _dangerous("os.system"))]),
    ("def f(cs):\n    from os import system\n    return [(system := system(c)) for c in cs]\n",
     [(3, _dangerous("os.system"))]),
    # ... under global the calling body's own binding above answers, and the built-in where it bound nothing above
    ("def run(cs):\n    global exec\n    r = [(exec := exec(c)) for c in cs]\n", [(3, _dangerous("exec"))]),
    ("def run(cs):\n    global exec\n    exec = print\n    r = [(exec := exec(c)) for c in cs]\n", []),
    ("import os\ndef run(cs):\n    global exec\n    exec = os.system\n    r = [(exec := exec(c)) for c in cs]\n",
     [(5, _dangerous("os.system"))]),
    # ... in a function the assignment expression makes the name a local, not yet bound on the first pass (Python
    # raises there), whatever the module holds
    ("from os import system\ndef f(cs):\n    return [(system := system(c)) for c in cs]\n", []),
    # ... pins of what stays. An assignment expression that has run answers a read after it; one that binds
    # another name changes nothing; outside a comprehension the read stands before the binding, as it always did
    ("from os import system\nr = [(system := print) and system(c) for c in cs]\n", []),
    ("from os import system\nr = [(other := system(c)) for c in cs]\n", [(2, _dangerous("os.system"))]),
    ("from os import system\nif (system := system(c)):\n    pass\n", [(2, _dangerous("os.system"))]),
    # ... another assignment expression of the name below the read in the same comprehension may have run first (a
    # condition runs before the element: Python calls `print` here), so every one of them counts, as before
    ("from os import system\nr = [(system := system(c)) for c in cs if (system := print)]\n", []),
    ("from os import system\nr = [[(system := system(c)) for c in cs] for cs in rows if (system := print)]\n", []),
    # ... a generator expression is read as built, at the end of the scope, where the assignment expression has run
    ("from os import system\nr = list((system := system(c)) for c in cs)\n", []),
    # ... and a read that stands before the assignment expression, which a later pass reaches after it, is read
    # as before: by all the bindings above the closing bracket (the first pass calls `os.system`: a cost that stays)
    ("from os import system\nr = [system(c) or (system := print) for c in cs]\n", []),
])
def test_what_a_statement_binds_does_not_answer_a_read_inside_that_statement(code, expected):
    assert _found(code) == expected


@pytest.mark.parametrize("code, expected", [
    # Edges that CONFIG.md states by a sentence and no row of the table holds (the look k10a1l-10, -11 and -14; the
    # reader is not changed for them): pins of the head as it stands. At module level the end of an except clause
    # leaves the name with no value, as in the previous release, though Python calls the built-in
    ("try:\n    go()\nexcept ValueError as exec:\n    pass\nexec(s)\n", []),
    # ... two except clauses of one name, one the last statement of the other, leave the name unknown below them,
    # though Python calls the built-in
    ("def run(s):\n    global exec\n    try:\n        go()\n    except ValueError as exec:\n        try:\n"
     "            go()\n        except KeyError as exec:\n            pass\n    exec(s)\n", []),
    # ... and a class body is read at the start of its class statement, so an assignment expression in the
    # statement's own header is not counted for it: the built-in is reported, though Python calls what was assigned
    ("def run(s):\n    global exec\n    class Keep(metaclass=(exec := type)):\n        y = exec(s)\n",
     [(4, _dangerous("exec"))]),
])
def test_edges_that_the_documents_state_by_a_sentence_are_as_stated(code, expected):
    assert _found(code) == expected


@pytest.mark.parametrize("code, expected", [
    # k10a1b-5: an assignment expression inside the comprehension that holds the call binds in the scope around it
    ("e = eval\nr = [e(s) for s in xs if (e := print)]\n", []),
    ("e = print\nr = [e(s) for s in xs if (e := eval)]\n", []),
    ("e = eval\nr = [e(s) for s in xs if (t := s)]\n", [(2, _dangerous("eval"))]),
])
def test_an_assignment_expression_in_the_comprehension_that_holds_the_call_is_seen(code, expected):
    assert _found(code) == expected


@pytest.mark.parametrize("code, expected", [
    # k10a1b-8 (b): a name a class body declares global is read in the module at the class statement
    ("e = eval\nclass Box:\n    global e\n    y = e(s)\ne = print\n", [(4, _dangerous("eval"))]),
    ("e = print\nclass Box:\n    global e\n    y = e(s)\ne = eval\n", []),
    # in a function, global still reads the module as built, at the end of its body
    ("e = eval\ndef f(s):\n    global e\n    return e(s)\ne = print\n", []),
])
def test_a_name_a_class_body_declares_global_is_read_at_the_class_statement(code, expected):
    assert _found(code) == expected


# ---------- k10a1b-1, the lead's ruling of 2026-12-23 09:40 (reading R) ----------
# In the call's own scope, in text order above the call, the last binding of another form than an assignment (an
# import, a def, a class, a loop or with target) says what the name is from there on; the assignments after it and
# above the call are judged by the sentence the designer confirmed (every assignment the reader sees gives the value,
# a None excepted); where no assignment stands after it, that binding answers.

@pytest.mark.parametrize("code, expected", [
    # the check's case (a): an assignment after an import answers
    ("import pickle\nimport json as loader\nloader = pickle\nloader.loads(b)\n", [(4, _dangerous("pickle.loads"))]),
    # the check's case (b): a def after an import answers: the project's own function
    ("from os import system\n\ndef system(c):\n    return c\n\nsystem('x')\n", []),
    # two assignments after an import that disagree: no finding
    ("import pickle\nimport json as loader\nloader = pickle\nloader = json\nloader.loads(b)\n", []),
    # an assignment after an import from something the reader cannot follow: no finding
    ("from os import system\nsystem = make()\nsystem(c)\n", []),
    # a None after an import is left out: the import answers
    ("from os import system\nsystem = None\nsystem(c)\n", [(3, _dangerous("os.system"))]),
    # an import after an assignment answers
    ("system = print\nfrom os import system\nsystem(c)\n", [(3, _dangerous("os.system"))]),
    # in a function, the same
    ("def f(c):\n    from os import system\n    system = print\n    system(c)\n", []),
    # a run of assignments keeps the confirmed sentence: two that disagree give no finding
    ("e = print\ne = eval\ne(s)\n", []),
    ("def f(s, c):\n    e = print\n    if c:\n        e = eval\n    e(s)\n", []),
])
def test_the_last_binding_of_another_form_then_every_assignment_after_it(code, expected):
    assert _found(code) == expected


# ---------- the third look of 2026-12-23 (k10a1c) and the lead's rulings on it ----------

@pytest.mark.parametrize("code, expected", [
    # the designer's letter 4 (c) of 2026-12-23: a scope around the function is read as built, at the end of its body,
    # by the rule of the call's own scope; (i): the def is last, no finding (main: the import counted)
    ("from os import system\ndef system(c):\n    return c\ndef run(c):\n    return system(c)\n", []),
    # (ii): two imports in try and except, the last answers
    ("try:\n    import cPickle as pickle\nexcept ImportError:\n    import pickle\ndef load(b):\n    return pickle.loads(b)\n",
     [(6, _dangerous("pickle.loads"))]),
    # the yaml idiom: the last import of the Loader answers, a safe one passes
    ("import yaml\ntry:\n    from yaml import CSafeLoader as L\nexcept ImportError:\n    from yaml import SafeLoader as L\n"
     "def f(s):\n    return yaml.load(s, Loader=L)\n", []),
    # two assignments that disagree, at the end of the body: every assignment the reader sees must give the value
    ("e = print\ndef f(s):\n    return e(s)\ne = eval\n", []),
    # a def, then an assignment last: the assignment answers
    ("def e(s):\n    return s\ndef f(s):\n    return e(s)\ne = eval\n", [(4, _dangerous("eval"))]),
    # the stated limit of branches: both arms read in text order, the last answers
    ("try:\n    from os import system\nexcept ImportError:\n    def system(c):\n        return c\n"
     "def run(c):\n    return system(c)\n", []),
    ("from os import system\ndef run(c):\n    return system(c)\nsystem = make()\n", []),
    ("def run(c):\n    return system(c)\nfrom os import system\nsystem = None\n", [(2, _dangerous("os.system"))]),
    ("from os import system\ndef run(c):\n    return system(c)\n", [(3, _dangerous("os.system"))]),
    ("import os\nrun = os.system\ndef f(c):\n    return run(c)\nfrom os import system as run\n",
     [(4, _dangerous("os.system"))]),
])
def test_a_scope_around_the_function_is_read_as_built_at_the_end_of_its_body(code, expected):
    assert _found(code) == expected


@pytest.mark.parametrize("code, expected", [
    # k10a1c-4: an augmented assignment is an assignment the reader cannot follow: no finding
    ("def f(s):\n    e = print\n    e += 0\n    e = eval\n    e(s)\n", []),
    # a tuple of plain values is followed element by element
    ("e, x = eval, 1\ne(s)\n", [(2, _dangerous("eval"))]),
    ("[e, x] = [eval, 1]\ne(s)\n", [(2, _dangerous("eval"))]),
    ("x, (y, e) = 0, (1, eval)\ne(s)\n", [(2, _dangerous("eval"))]),
    # a tuple whose value is a call, a starred target, or a tuple of another length: not followed
    ("e, x = make()\ne(s)\n", []),
    ("*e, x = eval, 1\ne(s)\n", []),
    ("e, x = eval, 1, 2\ne(s)\n", []),
    ("def f(s):\n    e = print\n    a, e = 0, print\n    e = eval\n    e(s)\n", []),
])
def test_every_statement_that_assigns_is_an_assignment(code, expected):
    assert _found(code) == expected


def test_a_bare_annotation_in_a_function_makes_the_name_local():
    """k10a1c-5: in a function a bare annotation makes the name local with no value, as Python does: the binding
    around the function is hidden and the call gives no finding; at module level it binds nothing"""
    assert _found("e = eval\ndef f(s):\n    e: object\n    return e(s)\n") == []
    assert _found("e = eval\nclass A:\n    e: object\n    y = e(s)\n") == [(4, _dangerous("eval"))]


@pytest.mark.parametrize("code, expected", [
    # k10a1c-3: an assignment after a binding of another form answers (each a start against main)
    ("import os\ndef run(cmd, runner=None):\n    runner = os.system\n    runner(cmd)\n",
     [(4, _dangerous("os.system"))]),
    ("def e(s):\n    return s\ne = eval\ne(s)\n", [(4, _dangerous("eval"))]),
    ("class e:\n    pass\ne = eval\ne(s)\n", [(4, _dangerous("eval"))]),
    ("for e in xs:\n    pass\ne = eval\ne(s)\n", [(4, _dangerous("eval"))]),
    ("with open(p) as e:\n    pass\ne = eval\ne(s)\n", [(4, _dangerous("eval"))]),
    # and the binding of another form after the assignment answers nothing
    ("e = eval\ndef e(s):\n    return s\ne(s)\n", []),
])
def test_an_assignment_after_a_binding_of_another_form_answers(code, expected):
    assert _found(code) == expected


def test_config_lists_the_forms_of_binding_from_the_one_table():
    """k10a1c-4: CONFIG.md section 11 names each form of the reader's one table, under its kind"""
    from pathlib import Path
    from headrace.checkers.dangerous_calls.python import BINDING_FORMS
    text = (Path(__file__).resolve().parents[1] / "CONFIG.md").read_text(encoding="utf-8")
    for kind, words, _nodes in BINDING_FORMS:
        heading = "Assignments are " if kind == "assignment" else "Bindings of another form are "
        start = text.index(heading)
        sentence = text[start:text.index("\n", start)]  # each kind is listed in a paragraph of its own
        assert words in sentence, (kind, words, sentence)


# ---------- a name another body binds under global or nonlocal: the designer's three steps ----------
# His answer of 2026-12-23 to the sixth file (letter (c), with his amendment on I7), as he read it again on
# 2026-12-24 on thirteen rows (reading (iii) of question 10). S is the state of the scope's own bindings of the name
# in the order of the text at the place that is read (the anchor: the call in the call's own scope, the place of a
# class body or a comprehension, the end of the body in a scope around a function); B is the last import another body
# makes of the name under global or nonlocal. In order:
# 1. S an import: S answers;
# 2. else, where the scope's own body imports the name nowhere ABOVE the place that is read and B exists: B answers
#    (his step 2 read at the anchor, as steps 1 and 3 are: a departure he made from his own whole-body wording);
# 3. else S answers, the bindings other bodies make of the name that are no imports counting among every assignment
#    that must give the value. Where no binding of the scope's own body stands above the place: at the MODULE anchor
#    the name is the built-in if it is one of eval, exec, compile, __import__ and getattr, and otherwise names nothing,
#    whether or not a binding stands below in the module or in another body; inside a function a binding below the
#    place gives no finding. A star import is no binding of a name.
# A name NO other body binds: his answer holds the plain case to reading (a) ("Under (iii) the plain case stays as (a)
# gives it", his lines 87-88), and so it is built where no body declares the name global or nonlocal (the groups PLAIN
# and NAMES below). It is NOT so for a name that a function or a class body declares global and no body binds in the
# module: reading (a) gave the built-in there for eval, exec and compile only (main's rule), and since the lead's
# ruling of 2026-12-24 on the look k10a1h-4 the one table of the five answers there too, so `global getattr` or
# `global __import__` followed by a call through that name is a finding that main and reading (a) do not give (three
# rows of FIVE). The letter of his lines 67-71 covers it and his lines 87-88 read against it; the question was put
# to him (the look k10a1i-1), and he answered on 2026-12-25, his letter (a): one place holds the five names and both
# sites ask it, the three rows stay; the exception is by the language's kind (the names Python resolves without a
# binding in the module), not by whether another body binds the name.
#
# THE CALLING BODY ITSELF BINDS THE NAME (his answer of 2026-12-25 to question A1, his letter (b), with two
# clarifications; the lead's ruling of that day on its reach: the built-in half alone). The built-in at the module
# anchor answers "independently of what another body does" (his words), and the body that makes the call is no
# other body: where the body that reads the name declares it global and itself binds it above the place that is
# read, that binding answers in place of the built-in, read as the bindings of any name are in the order of the
# text, so by the value of the right-hand side. `exec = print` then `exec(s)` gives no finding (it gave `exec`,
# where Python calls print); `exec = make()` gives none, the value being unknown; `eval = eval` keeps its finding,
# the built-in being the value assigned (his clarification 1). The conditional binding (`if quiet: exec = print`,
# then `exec(s)`) stands above the call in the text and answers too: no finding, although Python calls the built-in
# when quiet is false: a STATED LIMIT, not a hidden one (his clarification 2; main reports nothing there either).
# Only the five names are touched: a name that is none of them is read as before (main's own tested cases, such as
# `global os`, `os = reload(os)`, `os.system(cmd)` under a module-level `import os`, keep their finding); and the
# second step is not narrowed (another body's import still answers). A comprehension or a class body inside the
# body is read at its place there; a function, a lambda or a generator expression inside it is ANOTHER body, for
# which the built-in still answers: a residual cost, stated in CONFIG.md beside the clause.
#
# THE LOOK k10a1j AND THE LEAD'S RULINGS ON IT (2026-12-25, the ninth sitting). (1) What runs IN PLACE inside the
# body reads the name there, however deep: a list, set or dict comprehension and a class body, also a class body
# that declares the name global again or binds it itself below the call, and also inside a calling CLASS body,
# whose own names a scope inside it does not see while what it bound under global is the module's name. The walk
# from the read outwards asks every scope that runs in place (one place: _Binder._own). A function, a lambda and
# a generator expression run when they are called: for them the body is another body, the cost that stays. (2) A
# `del` of the name that is a statement of the body itself ENDS its binding: the clause applies no longer and the
# built-in answers again, a true finding (the eighth sitting pinned "nothing reported" there: turned). A `del`
# that MAY OR MAY NOT HAVE RUN (inside an if, a loop, a try, a with or a match; and the end of an `except ... as`
# clause, which deletes its name where the clause ran) is read by ONE rule (the lead's, of the tenth sitting, in
# place of his ruling of the ninth on the name of an except clause): unbound with unbound is unbound, and a value
# with unbound is unknown. Where the body bound nothing of its own before it, nothing is bound after it either way:
# the road goes on as before the clause and the built-in answers. Where the body held a value before it, the value
# is unknown afterwards: nothing reported, a STATED LIMIT of the kind of his clarification 2. The same rule holds
# between a scope that runs in place and the bodies around it (a class body that bound nothing of its own and may
# have deleted the name: a value around it is unknown, nothing around it is the built-in). A `del` inside a `with`
# may not have run: a context manager can swallow an exception and skip the rest of its block. Inside an except
# clause the name is the exception. (3) Steps one and two are NOT narrowed in this change: the module's own
# binding answers, and an import any body makes under global answers, the calling body's own too, above the call
# or below it; the calling body's binding above the call is not asked there. As on main; his sentence covers these
# shapes by its letter, so each is a row (STEPS) and the cost is stated whole in CONFIG.md. (4) What the clause
# takes from main is told whole (TAKES): in a class body above the module's own import of the name a finding of
# main goes, also where it was true (the conditional form), or changes its name.
#
# OTHER_BODY is the column he asked to be measured against main (his condition 1), as (id, code, what main reports,
# what is reported now): a finding is written (line, name), no finding None. Main is the main the line holds
# (the column's document names its commit); the main of his letters, 60129f6f, and the mains the line held before
# answer as it on every input, which the column measures. All literals: the column
# measurement of the line's waiting runs reads this table (and the groups below it), so the column measured against
# main and the column tested are one table. Its groups:
# - NINE: the seven inputs of the sixth file (I1 to I7) and his two mirrors (M1: a safe import by the body; M2: a
#   safe assignment by the body, here with the call in the scope itself, since with the call in a function it is I7);
#   beside them M1 with the call in the scope itself, and a twin of each of these ten under nonlocal.
# - ROWS: the thirteen rows of question 10 as the two replies of 2026-12-24 numbered them (row 9 in its two forms, a
#   class body and a comprehension; row 12 in its two forms, read at module level and from a function). ADDED against
#   main: rows 1, 9 and 12 (the built-in at the module anchor). LOST: row 2 (Python raises), row 6 (a star import is
#   no binding of the name), row 7 (Python raises), row 10 (another body gives the name by an
#   assignment, which is no import). Rows 3, 4 and 8 keep main's finding through the other body's import, rows 11 and
#   13 keep main's none.
# - STOPS: the five stops of the reply, with the twins under nonlocal. Stops 1 and 2 (his steps 3 and 2) and stop 4
#   (the limit of a further name) lose main's finding; stop 3 is recovered by step 2 at the anchor; stop 5 has no
#   other body in it (the order of the text alone stops main's finding).
# - SHAPES: the two new shapes his condition 2 names, so that step 2 at the anchor hides no unmeasured departure: B
#   answers though the other body never ran (main reports too, through the import below; Python raises); and B
#   against the scope's own import below where they name different things, in both directions (B safe: main's
#   finding goes; B dangerous: a finding main does not give). The last of them stands in four forms: the other
#   body ran first (a true call); it never ran (Python raises: the name is not bound); it never ran and a def of
#   the scope's own body stands above the call (Python calls that def); it ran, and a def of the scope's own body
#   stands between its run and the call (Python calls that def too: the look k10a1i-x2). The look k10a1h-5 asked
#   for the false forms.
# - COST: the cost of the built-in at the module anchor: the built-in answers where Python does not call it. The
#   other body ran first and assigned the name; a star import above the call gives the name (k10a1h-7). Each is a
#   finding main does not give. And the sister of the first (the look k10a1k-2; not built, a stated cost): a CLASS
#   BODY that stands above the call and assigns the name under a `global` of its own always ran, being run in
#   place, yet it is another body and is not asked: the built-in is reported where Python calls what the class
#   body assigned (a finding main does not give), and the other way round a dangerous call is missed (as main).
# - OWN: the calling body itself binds the name above the call (above; his letter (b) of 2026-12-25). The three
#   rows of question A1, which were findings of the cost and are none now (`exec = print` in a function and in a
#   class body; `getattr = safe_get`, where the finding named os.system); the two forms he asked to be added:
#   `eval = eval`, which keeps its finding (in a function, the row "row 12, the calling body assigns the built-in
#   itself", a case of main's test file that changed; and in a class body), and the conditional form, the stated
#   limit; `exec = make()`, none; another dangerous call assigned to the built-in's name, reported under the name
#   of what was assigned; a name that is none of the five, which the clause does not reach (none on main and now,
#   a call Python makes); and where the binding ENDS: a `del` that is a statement of the body (the built-in
#   answers again, a true finding); a `del` that may or may not have run, after a value (a `del` under an `if`; the
#   name of an `except` clause, with `exec = print` above the `try`: the value unknown, nothing reported, stated
#   limits) and with nothing of the body's own before it (the name of an `except` clause; a `del` under an `if`:
#   the built-in answers, as it did before the clause).
# - INSIDE: a scope inside the calling body. What runs in place reads the name at its place there (none): a
#   comprehension in a function and in a class body, a class body in a class body, a class body that binds the
#   name itself below the call, a class body that declares it global again (the last four reported the built-in
#   until the ninth sitting, where Python calls print and main reports nothing: the look k10a1j-3 and -x1). What
#   runs when it is called does not: a function inside the body is another body (the built-in still answers: the
#   cost that stays).
# - TAKES: what the clause takes from MAIN, told whole (the look k10a1j-4): a class body the module holds, below
#   which the module itself imports the built-in's name. Main reports the call through that import. The class
#   body's own binding above the call answers now: the finding goes where the body assigned print (Python calls
#   print), goes also where the assignment stands under an `if` (a TRUE finding lost when the branch does not
#   run: the stated limit of the conditional binding, here against main) and, its sister, where a `del` under an
#   `if` follows the assignment (true when the branch runs; the designer accepted both as stated, 2026-12-25), and
#   changes its name where the body assigned another dangerous call.
# - STEPS: steps one and two are not narrowed (the lead's ruling of 2026-12-25 on the look k10a1j-1, -2 and -x2;
#   his letter leaves the narrowing of step two to us as "a separate departure from the step-2 wording I
#   accepted"). The calling body's own import under global answers by step two, above the call (also where the
#   body binds the name again after it) or below it; the module's own binding answers by steps one and three. In
#   FIVE of the six the calling body binds the name above the call, that binding is not asked, and Python calls
#   what it gave. The SIXTH binds nothing above the call: its import stands below, the first call reaches the
#   built-in and a later one what the import bound. The cost goes BOTH ways (the look k10a1k-x2): on three rows a
#   call is reported that Python does not make, and on three a dangerous call is MISSED (the two where the body
#   assigned os.system, and the sixth on its first call). All six answer as main: costs that stay, visible here.
# - WITHIN: what a statement binds takes effect when its value has been made, so it never answers a read inside
#   that statement (the look k10a1k-1 and -x1, one cause: an assignment is placed at its statement's end, a
#   comprehension was read at ITS end, and where the comprehension ends the statement the two places were equal
#   and the equal place counted). Under global the built-in answers on the first call (main: nothing; the head he
#   read reported it); an import above answers inside the comprehension (as main: the fault lost main's finding),
#   also where the comprehension is a loop's iterable and the name the loop's target; and in a tuple assignment
#   the other element does not answer inside the comprehension (the fault reported a call Python does not make).
# - EDGES: THE EDGES OF THE MODEL (the look k10a1l of 2026-12-25 and the lead's ruling on it: three looks in a row
#   found a new shape in this corner, so the reader was not changed again; the designer saw the model with its
#   edges, ten rows that pinned the head as it stood, and said which he wants closed). HIS ANSWER E3 (c) of
#   2026-12-25: rows 22, 23, 24 and 27 of the list he holds, a generator read at both times; "no further widening
#   from me". THE LAST STRETCH built those four, each in commits of its own, and the look of the stretch (k10a1m)
#   found a HIGH fault in two of them. By the lead's decision made before that look ROWS 23 AND 24 ARE TAKEN BACK
#   WHOLE and are stated costs again; rows 22 and 27 stand:
#   row 22, an assignment expression does not answer a read inside its own value, also where a comprehension holds
#   both (main's finding is back);
#   row 27, a del that is a statement of a finally block has always run (the built-in answers again).
#   What STAYS as at the head he read, each a row: a generator expression is read as another body, also where its
#   own statement consumes it (rows 20 and 21: a finding of main lost, twice; row 23: a false finding main does
#   not give); two values assigned one after the other give nothing, whichever is last (row 24: every assignment
#   the reader sees must give the value); the built-in under its module's name, then a del that may have run, is
#   unknown (values are compared as they are spelled); a conditional binding after such a del answers alone; and
#   a later target of an assignment that reads the name is read by the bindings above the statement, though
#   Python has bound the earlier target by then.
#   Rows ADDED with the stretch: two values of which the second stands under an `if`, each way (nothing is
#   reported: the two must agree); and a generator made above the import of the name and consumed below it, which
#   main and this head report (reading at both times, as row 23 was built, lost that finding: the second cost).
# - LOOK: THE INPUTS OF THE LOOK OF THE LAST STRETCH (k10a1m, 2026-12-25), each as main and this head answer it
#   (measured on both, on the head before the stretch and on the head that held all four rows, 2cb6c40fd, by the
#   job of 20:17 of that day). The first ten are what rows 23 and 24 would have cost as they were built: on the
#   first six that head lost a finding (five that main gives, where the generator is consumed above the import of
#   the built-in's own name, kept and consumed below it, or stands between two dangerous imports of one name;
#   and the unsafe Loader of a yaml.load in such a generator), and on the other four it reported a call Python
#   does not make (one name twice among the targets of one assignment; a later target that binds the name by an
#   assignment expression; a None after two values; a later target that reads the name after two values). With
#   the two rows taken back this head answers all ten as the head before the stretch. The last four are of row
#   22, which stands: an assignment expression above the read in the text counts for it though it runs after it
#   (a finding of main that stays lost; and a finding that a first pass does not bear out); for a built-in name
#   the row adds a finding main does not give, true on the first pass; and inside a generator the finding of
#   main stays lost, the generator being read as built.
# - SECOND: THE INPUTS OF THE LOOK OF THE REVERTED HEAD (k10a1n, 2026-12-25) and of its check, each as main and this
#   head answer it (measured on both and on the head before the stretch, jobs of 23:23 and 23:24 of that day; the
#   free names of the look's inputs are written here as names and literals that a run of the input can take). NO
#   LINE OF THE READER CHANGES FOR THEM (the lead's decision: stated, not mended). The first two are the check's
#   k10a1n-x1, HIGH by the measure and OLDER than the stretch: the VALUE of an assignment expression inside a
#   comprehension is read in the scope around the comprehension, so a variable of the comprehension in it is taken
#   for the import or the built-in of that name, and a call through the target is reported that Python does not
#   make; main reports nothing. The others are LOW: the element's assignment expression counts for a read in the
#   first iterable, which runs before any pass (a finding of main lost; a false finding); it counts for a read
#   in the other arm of a conditional expression (a false finding, new with row 22); two assignment expressions
#   of one name keep a finding of main lost; a None given by such an expression is not left out; in a function
#   the built-in's own name is a local not yet bound (nothing, and Python raises); and a read that stands before
#   the assignment expression in the element is missed on its first pass.
# - FIVE: his five names stand at ONE place (the lead's ruling on k10a1h-4; his letter (a) of 2026-12-25): row 12
#   with each of the three names it did not hold (compile; __import__ and getattr, through which another call is
#   named), so that cutting a name from the table turns a row red (k10a1h-2); and a name a function or a class body
#   declares global that NO body binds, which is the built-in for __import__ and getattr as it was for the three
#   (before, it named nothing for those two): the three rows he ruled to stay.
# - FORMS: rows 1, 2 and 10 in further forms. Row 1 read from a function, where the built-in does NOT start: the
#   module is read as built, at the end of its body, where it binds the name, so nothing is reported, on main and
#   now (k10a1i-x1; with no binding in the module it is row 12 from a function). Rows 2 and 10 in forms that lose
#   main's finding (k10a1h-6, k10a1h-x2): row 2 read from a class body and from a comprehension (Python raises
#   there); row 10 under nonlocal, an inner function that ran assigning the name while the function's own import
#   stands below the call (Python makes the call).
# - NAMES: a finding that changes its NAME against main (the look k10a1i-3 and its check): the call is reported on
#   both sides, under another name, because another binding answers and both give a dangerous call. With another
#   body: one of the five built-ins called above the module's own import of that name as another dangerous call
#   (main: what the import binds; now: the built-in, which Python calls there); the other body's import above the
#   module's own import of another dangerous call (main: the module's own; now: the other body's, step 2 at the
#   place, which Python calls where that body ran). And three with no other body, for comparison, which the order
#   of the text alone gives: the first of the two without the function; a call between two imports of one name; an
#   assignment after the import. In each of the five the name reported now is the call Python makes.
# - PLAIN: rows 2, 7 and 11 with no other body in them, for comparison: a name no body declares global or nonlocal
#   is read as reading (a) gives it (his answer on the plain case), by the order of the text alone: the name not
#   yet bound is the name as the call spells it, so the twin of row 2 keeps main's finding, the twin of row 7 loses
#   it, and the twin of row 11 is a finding main does not give, at a call where Python finds no such name
OTHER_BODY = [
    ("I1", "from os import system\ndef system(c):\n    return c\ndef setup():\n    global system\n    system = print\n"
           "def run(c):\n    return system(c)\n", (8, "os.system"), None),
    ("I2", "from os import system\ndef system(c):\n    return c\nsystem('x')\ndef setup():\n    global system\n"
           "    system = print\n", (4, "os.system"), None),
    ("I3", "import os\ndef close():\n    global os\n    os = None\ndef run(c):\n    os.system(c)\n",
     (6, "os.system"), (6, "os.system")),
    ("I4", "def system(c):\n    return c\ndef setup():\n    global system\n    from os import system\n"
           "def run(c):\n    system(c)\n", (7, "os.system"), (7, "os.system")),
    ("I5", "from os import system\ndef setup():\n    global system\n    system = print\ndef run(c):\n    system(c)\n",
     (6, "os.system"), (6, "os.system")),
    ("I6", "try:\n    from os import system\nexcept ImportError:\n    def system(c):\n        return c\n"
           "def setup():\n    global system\n    system = print\ndef run(c):\n    return system(c)\n",
     (10, "os.system"), None),
    ("I7", "e = eval\ndef f():\n    global e\n    e = print\ndef g(s):\n    return e(s)\n", None, None),
    ("M1", "e = eval\ndef f():\n    global e\n    from json import loads as e\ndef g(s):\n    return e(s)\n",
     None, None),
    ("M1 in the scope itself", "e = eval\ndef f():\n    global e\n    from json import loads as e\ne(s)\n", None, None),
    ("M2", "e = eval\ndef f():\n    global e\n    e = print\ne(s)\n", None, None),
    ("I1 nonlocal", "def outer(c):\n    from os import system\n    def system(c):\n        return c\n    def setup():\n"
                    "        nonlocal system\n        system = print\n    def run():\n        return system(c)\n"
                    "    return run\n", (9, "os.system"), None),
    ("I2 nonlocal", "def outer(c):\n    from os import system\n    def system(c):\n        return c\n    system('x')\n"
                    "    def setup():\n        nonlocal system\n        system = print\n", (5, "os.system"), None),
    ("I3 nonlocal", "def outer(c):\n    import os\n    def close():\n        nonlocal os\n        os = None\n"
                    "    def run():\n        os.system(c)\n    return run\n", (7, "os.system"), (7, "os.system")),
    ("I4 nonlocal", "def outer(c):\n    def system(c):\n        return c\n    def setup():\n        nonlocal system\n"
                    "        from os import system\n    def run():\n        system(c)\n    return run\n",
     (8, "os.system"), (8, "os.system")),
    ("I5 nonlocal", "def outer(c):\n    from os import system\n    def setup():\n        nonlocal system\n"
                    "        system = print\n    def run():\n        system(c)\n    return run\n",
     (7, "os.system"), (7, "os.system")),
    ("I6 nonlocal", "def outer(c):\n    try:\n        from os import system\n    except ImportError:\n"
                    "        def system(c):\n            return c\n    def setup():\n        nonlocal system\n"
                    "        system = print\n    def run():\n        return system(c)\n    return run\n",
     (11, "os.system"), None),
    ("I7 nonlocal", "def outer():\n    e = eval\n    def f():\n        nonlocal e\n        e = print\n"
                    "    def g(s):\n        return e(s)\n    return g\n", None, None),
    ("M1 nonlocal", "def outer():\n    e = eval\n    def f():\n        nonlocal e\n"
                    "        from json import loads as e\n    def g(s):\n        return e(s)\n    return g\n",
     None, None),
    ("M1 in the scope itself, nonlocal", "def outer(s):\n    e = eval\n    def f():\n        nonlocal e\n"
                                         "        from json import loads as e\n    return e(s)\n", None, None),
    ("M2 nonlocal", "def outer(s):\n    e = eval\n    def f():\n        nonlocal e\n        e = print\n"
                    "    return e(s)\n", None, None),
    ("row 1", "exec(s)\ndef setup():\n    global exec\n    exec = make()\nexec = print\n", None, (1, "exec")),
    ("row 2", "os.system(c)\nimport os\ndef close():\n    global os\n    os = None\n", (1, "os.system"), None),
    ("row 3", "class Box:\n    global os\n    import os\n    os.system(c)\nimport os\n",
     (4, "os.system"), (4, "os.system")),
    ("row 4", "def setup():\n    global os\n    import os\nsetup()\nos.system(c)\nimport os\n",
     (5, "os.system"), (5, "os.system")),
    ("row 5", "eval(s)\nfrom builtins import eval\ndef f():\n    global eval\n    eval = print\n",
     (1, "eval"), (1, "eval")),
    ("row 6", "from os import *\nsystem(c)\nfrom os import system\ndef f():\n    global system\n"
              "    system = print\n", (2, "os.system"), None),
    ("row 7", "system(c)\nfrom os import system\ndef setup():\n    global system\n    system = print\n",
     (1, "os.system"), None),
    ("row 8", "def outer(c):\n    def inner():\n        nonlocal os\n        import os\n    inner()\n"
              "    os.system(c)\n    import os\n", (6, "os.system"), (6, "os.system")),
    ("row 9, class body", "class Box:\n    y = exec(s)\nexec = print\ndef setup():\n    global exec\n"
                          "    exec = make()\n", None, (2, "exec")),
    ("row 9, comprehension", "r = [exec(s) for s in xs]\nexec = print\ndef setup():\n    global exec\n"
                             "    exec = make()\n", None, (1, "exec")),
    ("row 10", "def setup():\n    global os\n    os = __import__('os')\nsetup()\nclass Box:\n"
               "    os.system(c)\n    import os\n", (6, "os.system"), None),
    ("row 11", "os.system(c)\ndef setup():\n    global os\n    os = make()\nos = wrap()\n", None, None),
    ("row 12", "exec(s)\ndef setup():\n    global exec\n    exec = make()\n", None, (1, "exec")),
    ("row 12, from a function", "def setup():\n    global eval\n    eval = make()\ndef run(s):\n"
                                "    return eval(s)\n", None, (5, "eval")),
    ("row 13", "def outer(s):\n    exec(s)\n    exec = print\n    def inner():\n        nonlocal exec\n"
               "        exec = make()\n", None, None),
    ("stop 1", "import os\nfrom os import system\nsystem = os.system\ndef setup():\n    global system\n"
               "    system = print\ndef run(c):\n    system(c)\n", (8, "os.system"), None),
    ("stop 1 nonlocal", "def outer(c):\n    import os\n    from os import system\n    system = os.system\n"
                        "    def setup():\n        nonlocal system\n        system = print\n    def run():\n"
                        "        system(c)\n    return run\n", (9, "os.system"), None),
    ("stop 2", "from os import system\ndef system(c):\n    return c\ndef setup():\n    global system\n"
               "    from os import system\ndef run(c):\n    return system(c)\n", (8, "os.system"), None),
    ("stop 2 nonlocal", "def outer(c):\n    from os import system\n    def system(c):\n        return c\n"
                        "    def setup():\n        nonlocal system\n        from os import system\n    def run():\n"
                        "        return system(c)\n    return run\n", (9, "os.system"), None),
    ("stop 3", "os = None\ndef setup():\n    global os\n    import os\nsetup()\nos.system(c)\nimport os\n",
     (6, "os.system"), (6, "os.system")),
    ("stop 3 nonlocal", "def outer(c):\n    os = None\n    def setup():\n        nonlocal os\n        import os\n"
                        "    setup()\n    os.system(c)\n    import os\n", (7, "os.system"), (7, "os.system")),
    ("stop 4", "import os\nfrom os import system\nrun = os.system\ndef f():\n    global run\n    run = os.system\n"
               "system = run\nsystem(c)\n", (8, "os.system"), None),
    ("stop 5", "os = None\nos.system(c)\nimport os\n", (2, "os.system"), None),
    ("shape 1, B never ran", "def setup():\n    global os\n    import os\nos.system(c)\nimport os\n",
     (4, "os.system"), (4, "os.system")),
    ("shape 2, B safe", "def setup():\n    global system\n    from json import dumps as system\nsetup()\n"
                        "system(c)\nfrom os import system\n", (5, "os.system"), None),
    ("shape 2, B dangerous", "def setup():\n    global run\n    from os import system as run\nsetup()\n"
                             "run(c)\nfrom json import dumps as run\n", None, (5, "os.system")),
    ("shape 2, B dangerous, never ran", "def setup():\n    global run\n    from os import system as run\n"
                                        "run(c)\nfrom json import dumps as run\n", None, (4, "os.system")),
    ("shape 2, B dangerous, never ran, a def above",
     "def setup():\n    global run\n    from os import system as run\ndef run(c):\n    return c\nrun('x')\n"
     "from json import dumps as run\n", None, (6, "os.system")),
    ("shape 2, B dangerous, a def between",
     "def setup():\n    global run\n    from os import system as run\nsetup()\ndef run(c):\n    return c\n"
     "run('x')\nfrom json import dumps as run\n", None, (7, "os.system")),
    ("cost, the body ran first", "def setup():\n    global exec\n    exec = make()\nsetup()\nexec(s)\n",
     None, (5, "exec")),
    ("cost, a star import gives the name", "from re import *\ncompile(p)\ndef setup():\n    global compile\n"
                                           "    compile = make()\n", None, (2, "compile")),
    ("cost, a class body above the call assigns",
     "def run(s):\n    class Keep:\n        global exec\n        exec = print\n    exec(s)\n", None, (5, "exec")),
    ("cost, a class body above the call assigns a dangerous call",
     "import os\ndef run(c):\n    global exec\n    exec = print\n    class Keep:\n        global exec\n"
     "        exec = os.system\n    exec(c)\n", None, None),
    ("cost, the calling body assigns", "def run(s):\n    global exec\n    exec = print\n    exec(s)\n", None, None),
    ("cost, the calling class body assigns", "class Box:\n    global exec\n    exec = print\n    exec(s)\n",
     None, None),
    ("cost, the calling body assigns getattr",
     "import os\ndef safe_get(o, n):\n    return print\ndef run(c):\n    global getattr\n    getattr = safe_get\n"
     "    getattr(os, 'system')(c)\n", None, None),
    ("row 12, the calling body assigns the built-in itself",
     "def run(s):\n    global eval\n    eval = eval\n    return eval(s)\n", None, (4, "eval")),
    ("the calling class body assigns the built-in itself",
     "class Box:\n    global eval\n    eval = eval\n    y = eval(s)\n", None, (4, "eval")),
    ("the calling body assigns under an if",
     "def run(s, quiet):\n    global exec\n    if quiet:\n        exec = print\n    exec(s)\n", None, None),
    ("the calling body assigns what a call gives", "def run(s):\n    global exec\n    exec = make()\n    exec(s)\n",
     None, None),
    ("the calling body assigns another dangerous call",
     "import os\ndef run(c):\n    global exec\n    exec = os.system\n    exec(c)\n", None, (5, "os.system")),
    ("the calling body assigns a name that is none of the five",
     "import os\ndef run(c):\n    global runner\n    runner = os.system\n    runner(c)\n", None, None),
    ("the calling body assigns, then a del",
     "def run(s):\n    global exec\n    exec = print\n    del exec\n    exec(s)\n", None, (5, "exec")),
    ("the calling body assigns, then a del under an if",
     "def run(s, quiet):\n    global exec\n    exec = print\n    if quiet:\n        del exec\n    exec(s)\n",
     None, None),
    ("the calling body, the name of an except clause",
     "def run(s, quiet):\n    global exec\n    try:\n        if quiet:\n            raise ValueError\n"
     "    except ValueError as exec:\n        pass\n    exec(s)\n", None, (8, "exec")),
    ("the calling body assigns, then the name of an except clause",
     "def run(s, quiet):\n    global exec\n    exec = print\n    try:\n        if quiet:\n"
     "            raise ValueError\n    except ValueError as exec:\n        pass\n    exec(s)\n", None, None),
    ("the calling body, a del under an if and no binding above",
     "def run(s, quiet):\n    global exec\n    if quiet:\n        del exec\n    exec(s)\n", None, (5, "exec")),
    ("the calling body assigns, then a del in a with",
     "import threading\nlock = threading.Lock()\ndef run(s):\n    global exec\n    exec = print\n    with lock:\n"
     "        del exec\n    exec(s)\n", None, None),
    ("the calling body assigns, a comprehension calls",
     "def run(xs):\n    global exec\n    exec = print\n    return [exec(s) for s in xs]\n", None, None),
    ("the calling body assigns, a function inside calls",
     "def outer():\n    global exec\n    exec = print\n    def inner(s):\n        exec(s)\n    return inner\n",
     None, (5, "exec")),
    ("the calling class body assigns, a comprehension calls",
     "class Box:\n    global exec\n    exec = print\n    r = [exec(s) for s in xs]\n", None, None),
    ("the calling class body assigns, a class body inside calls",
     "class Box:\n    global exec\n    exec = print\n    class Keep:\n        y = exec(s)\n", None, None),
    ("the calling body assigns, a class body inside binds the name below",
     "def run(s):\n    global exec\n    exec = print\n    class Keep:\n        y = exec(s)\n        exec = None\n",
     None, None),
    ("the calling body assigns, a class body inside declares the name global",
     "def run(s):\n    global exec\n    exec = print\n    class Keep:\n        global exec\n        y = exec(s)\n",
     None, None),
    ("the calling class body assigns, the module imports the name below",
     "class Box:\n    global eval\n    eval = print\n    y = eval(s)\nfrom builtins import eval\n", (4, "eval"), None),
    ("the calling class body assigns under an if, the module imports the name below",
     "class Box:\n    global eval\n    if quiet:\n        eval = print\n    y = eval(s)\n"
     "from builtins import eval\n", (5, "eval"), None),
    ("the calling class body assigns, then a del under an if, the module imports the name below",
     "class Box:\n    global eval\n    eval = print\n    if quiet:\n        del eval\n    y = eval(s)\n"
     "from builtins import eval\n", (6, "eval"), None),
    ("the calling class body assigns another dangerous call, the module imports the name below",
     "import os\nclass Box:\n    global eval\n    eval = os.system\n    y = eval(c)\nfrom builtins import eval\n",
     (5, "eval"), (5, "os.system")),
    ("the calling body imports the name, then assigns it",
     "def run(s):\n    global eval\n    from builtins import eval\n    eval = print\n    eval(s)\n",
     (5, "eval"), (5, "eval")),
    ("the calling body imports a safe name, then assigns a dangerous call",
     "import os\ndef run(c):\n    global exec\n    from json import dumps as exec\n    exec = os.system\n"
     "    exec(c)\n", None, None),
    ("the module imports the name, the calling body assigns it",
     "from builtins import eval\ndef run(s):\n    global eval\n    eval = print\n    eval(s)\n",
     (5, "eval"), (5, "eval")),
    ("the module assigns the name, the calling body assigns a dangerous call",
     "import os\nexec = None\ndef run(c):\n    global exec\n    exec = os.system\n    exec(c)\n", None, None),
    ("the calling body assigns, and imports the name below the call",
     "def run(s):\n    global exec\n    exec = print\n    exec(s)\n    from os import system as exec\n",
     (4, "os.system"), (4, "os.system")),
    ("the calling body imports a safe name below the call",
     "def run(s):\n    global exec\n    exec(s)\n    from json import dumps as exec\n", None, None),
    ("the calling body assigns a comprehension that calls the name",
     "def run(xs):\n    global exec\n    exec = [exec(s) for s in xs]\n", None, (3, "exec")),
    ("an import, then an assignment of a comprehension that calls the name",
     "from os import system\nsystem = [system(c) for c in cs]\n", (2, "os.system"), (2, "os.system")),
    ("an import, then a loop over a comprehension that calls the loop's target",
     "from os import system\nfor system in [system(c) for c in cs]:\n    pass\n", (2, "os.system"), (2, "os.system")),
    ("a tuple assignment that ends with a comprehension calling a name it binds",
     "import os\nfrom json import loads as run\nrun, rows = os.system, [run(c) for c in cs]\n", None, None),
    ("a generator consumed in its own statement, below an import of the name",
     "from os import system\nsystem = any(system(c) for c in cs)\n", (2, "os.system"), None),
    ("a generator consumed by an unpacking in its own statement",
     "from os import system\nsystem, *rest = (system(c) for c in cs)\n", (2, "os.system"), None),
    ("an assignment expression whose own value holds the call",
     "from os import system\nr = [(system := system(c)) for c in cs]\n", (2, "os.system"), (2, "os.system")),
    ("a tuple assignment with a generator consumed in it",
     "import os\nfrom json import loads as run\nrun, rows = os.system, list(run(c) for c in cs)\n",
     None, (3, "os.system")),
    ("two values one after the other, the dangerous one last",
     "import os\ndef run(c):\n    global exec\n    exec = print\n    exec = os.system\n    exec(c)\n", None, None),
    ("two values one after the other, the safe one last",
     "import os\ndef run(c):\n    global exec\n    exec = os.system\n    exec = print\n    exec(c)\n", None, None),
    ("two values, the second under an if, the dangerous one second",
     "import os\ndef run(c, q):\n    global exec\n    exec = print\n    if q:\n        exec = os.system\n"
     "    exec(c)\n", None, None),
    ("two values, the second under an if, the safe one second",
     "import os\ndef run(c, q):\n    global exec\n    exec = os.system\n    if q:\n        exec = print\n"
     "    exec(c)\n", None, None),
    ("the built-in under its module's name, then a del under an if",
     "import builtins\ndef run(s, q):\n    global eval\n    eval = builtins.eval\n    if q:\n        del eval\n"
     "    return eval(s)\n", None, None),
    ("a conditional binding after a del that may have run",
     "import os\ndef run(c, q, r):\n    global exec\n    exec = print\n    if q:\n        del exec\n    if r:\n"
     "        exec = os.system\n    exec(c)\n", None, (9, "os.system")),
    ("the calling body assigns, then a del in a finally",
     "def run(s):\n    global exec\n    exec = print\n    try:\n        go()\n    finally:\n        del exec\n"
     "    exec(s)\n", None, (8, "exec")),
    ("a later target of the statement reads the name",
     "def run(s, d):\n    global exec\n    exec, d[exec(s)] = print, 1\n", None, (3, "exec")),
    ("a generator made above the import of the name and consumed below it",
     "g = (system(c) for c in cs)\nfrom os import system\nlist(g)\n", (1, "os.system"), (1, "os.system")),
    ("a generator consumed above the import of the built-in's own name",
     "r = list(eval(s) for s in xs)\nfrom builtins import eval\n", (1, "eval"), (1, "eval")),
    ("a generator unpacked above the import of the built-in's own name",
     "first, *rest = (eval(s) for s in xs)\nfrom builtins import eval\n", (1, "eval"), (1, "eval")),
    ("a generator kept above the import of the built-in's own name and consumed below it",
     "g = (eval(s) for s in xs)\nfrom builtins import eval\nlist(g)\n", (1, "eval"), (1, "eval")),
    ("a generator consumed between two dangerous imports of one name",
     "from os import system as run\nr = list(run(c) for c in cs)\nfrom os import popen as run\n",
     (2, "os.popen"), (2, "os.popen")),
    ("a generator unpacked between two dangerous imports of one name",
     "from os import system as run\nfirst, *rest = (run(c) for c in cs)\nfrom os import popen as run\n",
     (2, "os.popen"), (2, "os.popen")),
    ("a Loader of PyYAML named in a generator between two imports of it",
     "import yaml\nfrom yaml import Loader\ndocs = list(yaml.load(s, Loader=Loader) for s in ss)\n"
     "from yaml.loader import Loader\n", None, (3, "yaml.load with an unsafe Loader")),
    ("one name twice among the targets of one assignment",
     "import os\ndef run(c):\n    global exec\n    exec, exec = os.system, print\n    exec(c)\n", None, None),
    ("a later target of the statement binds the name by an assignment expression",
     "import os\ndef run(c):\n    global exec\n    d = {}\n    exec = d[(exec := print)] = os.system\n"
     "    exec(c)\n", None, None),
    ("two values one after the other, then None",
     "import os\ndef run(c):\n    global exec\n    exec = print\n    exec = os.system\n    exec = None\n"
     "    exec(c)\n", None, None),
    ("two values one after the other, then a later target that reads the name",
     "import os\ndef run(c, d):\n    global exec\n    exec = print\n    exec = os.system\n"
     "    exec, d[exec(c)] = print, 1\n", None, None),
    ("an assignment expression in the element, a read of its name in the condition",
     "from os import system\nr = [(system := print) for c in cs if (system := system(c))]\n",
     (2, "os.system"), None),
    ("an assignment expression in the element gives a dangerous call, the condition reads the name",
     "import os\nfrom json import loads as run\nr = [(run := os.system) for c in cs if (run := run(c))]\n",
     None, (3, "os.system")),
    ("an assignment expression of a built-in name whose own value holds the call",
     "r = [(eval := eval(s)) for s in xs]\n", None, (1, "eval")),
    ("an assignment expression whose own value holds the call, in a generator",
     "from os import system\nr = list((system := system(c)) for c in cs)\n", (2, "os.system"), None),
    ("the value of an assignment expression is the comprehension's own variable, an import's name",
     "from os import system\nr = [(run := system) for system in [print]]\nrun(c)\n", None, (3, "os.system")),
    ("the value of an assignment expression is the comprehension's own variable, a built-in's name",
     "r = [(run := eval) for eval in [print]]\nrun(s)\n", None, (2, "eval")),
    ("an assignment expression in the element, a read of its name in the first iterable",
     "from os import system as run\nr = [(run := print) for c in run(s)]\n", (2, "os.system"), None),
    ("an assignment expression in the element gives a dangerous call, the first iterable reads the name",
     "import os\nfrom json import loads as run\nr = [(run := os.system) for c in run(s)]\n", None, (3, "os.system")),
    ("an assignment expression in one arm of a conditional expression, a read of its name in the other",
     "import os\nfrom json import loads as run\nr = [(run := os.system) if q else (run := run(c)) for c in cs]\n",
     None, (3, "os.system")),
    ("two assignment expressions of one name, the second in a condition that may not reach it",
     "from os import system\nr = [(system := system(c)) for c in cs if q or (system := print)]\n",
     (2, "os.system"), None),
    ("an assignment expression in the value of another of the same name",
     "from os import system\nr = [(system := [(system := system(c)) for c in cs]) for n in (1,)]\n",
     (2, "os.system"), None),
    ("None given by an assignment expression in a comprehension, then a dangerous value",
     "e = None\nr = [(e := None) for _ in xs]\ne = eval\ne(s)\n", None, None),
    ("None given by an assignment expression in a comprehension, below an import of the name",
     "from os import system\nr = [(system := None) for _ in xs]\nsystem(c)\n", (3, "os.system"), None),
    ("an assignment expression of a built-in name whose own value holds the call, in a function",
     "def run(xs):\n    return [(eval := eval(s)) for s in xs]\n", None, None),
    ("a read of the name before its assignment expression in the element",
     "from os import system\nr = [system(c) or (system := print) for c in cs]\n", (2, "os.system"), None),
    ("row 12 with compile", "compile(s, 'f', 'exec')\ndef setup():\n    global compile\n    compile = make()\n",
     None, (1, "compile")),
    ("row 12 with __import__", "__import__('os').system(c)\ndef setup():\n    global __import__\n"
                               "    __import__ = make()\n", None, (1, "os.system")),
    ("row 12 with getattr", "import os\ngetattr(os, 'system')(c)\ndef setup():\n    global getattr\n"
                            "    getattr = make()\n", None, (2, "os.system")),
    ("global getattr, no body binds it", "import os\ndef run(c):\n    global getattr\n"
                                         "    getattr(os, 'system')(c)\n", None, (4, "os.system")),
    ("global __import__, no body binds it", "def run(c):\n    global __import__\n"
                                            "    __import__('os').system(c)\n", None, (3, "os.system")),
    ("global getattr in a class body, no body binds it",
     "import os\nclass Box:\n    global getattr\n    y = getattr(os, 'system')(c)\n", None, (4, "os.system")),
    ("row 1, from a function", "def run(s):\n    return exec(s)\ndef setup():\n    global exec\n"
                               "    exec = make()\nexec = print\n", None, None),
    ("row 2, from a class body", "class Box:\n    y = os.system(c)\nimport os\ndef close():\n    global os\n"
                                 "    os = None\n", (2, "os.system"), None),
    ("row 2, from a comprehension", "r = [os.system(c) for c in cs]\nimport os\ndef close():\n    global os\n"
                                    "    os = None\n", (1, "os.system"), None),
    ("row 10 under nonlocal", "def outer(c):\n    def inner():\n        nonlocal os\n"
                              "        os = __import__('os')\n    inner()\n    os.system(c)\n    import os\n",
     (6, "os.system"), None),
    ("name, built-in above the own import", "eval(s)\nfrom os import system as eval\ndef f():\n    global eval\n"
                                            "    eval = print\n", (1, "os.system"), (1, "eval")),
    ("name, B above the own import", "def setup():\n    global run\n    from os import system as run\nsetup()\n"
                                     "run(c)\nfrom os import popen as run\n", (5, "os.popen"), (5, "os.system")),
    ("name, built-in above the own import, plain", "eval(s)\nfrom os import system as eval\n",
     (1, "os.system"), (1, "eval")),
    ("name, the call between two imports, plain",
     "from os import popen as run\nrun(c)\nfrom os import system as run\n", (2, "os.system"), (2, "os.popen")),
    ("name, an assignment after the import, plain",
     "import pickle as loader\nimport marshal\nloader = marshal\nloader.loads(b)\n",
     (4, "pickle.loads"), (4, "marshal.loads")),
    ("plain twin of row 2", "os.system(c)\nimport os\n", (1, "os.system"), (1, "os.system")),
    ("plain twin of row 7", "system(c)\nfrom os import system\n", (1, "os.system"), None),
    ("plain twin of row 11", "os.system(c)\nos = wrap()\n", None, (1, "os.system")),
]

# The groups of the column (the ids of OTHER_BODY; the measurement reads them too): the seven inputs and the two
# mirrors; the thirteen rows; the five stops; the shapes of his condition 2; the rows of the cost; the rows of the
# calling body's own binding; a scope inside the calling body; what the clause takes from main; the steps that are
# not narrowed; the five names at one place; further forms of rows 1, 2 and 10; the rows of a finding that changes
# its name; the three rows of a name no other body binds
NINE = ("I1", "I2", "I3", "I4", "I5", "I6", "I7", "M1", "M2")
ROWS = ("row 1", "row 2", "row 3", "row 4", "row 5", "row 6", "row 7", "row 8", "row 9, class body",
        "row 9, comprehension", "row 10", "row 11", "row 12", "row 12, from a function", "row 13")
STOPS = ("stop 1", "stop 1 nonlocal", "stop 2", "stop 2 nonlocal", "stop 3", "stop 3 nonlocal", "stop 4", "stop 5")
SHAPES = ("shape 1, B never ran", "shape 2, B safe", "shape 2, B dangerous", "shape 2, B dangerous, never ran",
          "shape 2, B dangerous, never ran, a def above", "shape 2, B dangerous, a def between")
COST = ("cost, the body ran first", "cost, a star import gives the name", "cost, a class body above the call assigns",
        "cost, a class body above the call assigns a dangerous call")
OWN = ("cost, the calling body assigns", "cost, the calling class body assigns",
       "cost, the calling body assigns getattr", "row 12, the calling body assigns the built-in itself",
       "the calling class body assigns the built-in itself", "the calling body assigns under an if",
       "the calling body assigns what a call gives", "the calling body assigns another dangerous call",
       "the calling body assigns a name that is none of the five", "the calling body assigns, then a del",
       "the calling body assigns, then a del under an if", "the calling body, the name of an except clause",
       "the calling body assigns, then the name of an except clause",
       "the calling body, a del under an if and no binding above", "the calling body assigns, then a del in a with")
INSIDE = ("the calling body assigns, a comprehension calls", "the calling body assigns, a function inside calls",
          "the calling class body assigns, a comprehension calls",
          "the calling class body assigns, a class body inside calls",
          "the calling body assigns, a class body inside binds the name below",
          "the calling body assigns, a class body inside declares the name global")
TAKES = ("the calling class body assigns, the module imports the name below",
         "the calling class body assigns under an if, the module imports the name below",
         "the calling class body assigns, then a del under an if, the module imports the name below",
         "the calling class body assigns another dangerous call, the module imports the name below")
STEPS = ("the calling body imports the name, then assigns it",
         "the calling body imports a safe name, then assigns a dangerous call",
         "the module imports the name, the calling body assigns it",
         "the module assigns the name, the calling body assigns a dangerous call",
         "the calling body assigns, and imports the name below the call",
         "the calling body imports a safe name below the call")
WITHIN = ("the calling body assigns a comprehension that calls the name",
          "an import, then an assignment of a comprehension that calls the name",
          "an import, then a loop over a comprehension that calls the loop's target",
          "a tuple assignment that ends with a comprehension calling a name it binds")
EDGES = ("a generator consumed in its own statement, below an import of the name",
         "a generator consumed by an unpacking in its own statement",
         "an assignment expression whose own value holds the call",
         "a tuple assignment with a generator consumed in it",
         "two values one after the other, the dangerous one last",
         "two values one after the other, the safe one last",
         "two values, the second under an if, the dangerous one second",
         "two values, the second under an if, the safe one second",
         "the built-in under its module's name, then a del under an if",
         "a conditional binding after a del that may have run",
         "the calling body assigns, then a del in a finally",
         "a later target of the statement reads the name",
         "a generator made above the import of the name and consumed below it")
LOOK = ("a generator consumed above the import of the built-in's own name",
        "a generator unpacked above the import of the built-in's own name",
        "a generator kept above the import of the built-in's own name and consumed below it",
        "a generator consumed between two dangerous imports of one name",
        "a generator unpacked between two dangerous imports of one name",
        "a Loader of PyYAML named in a generator between two imports of it",
        "one name twice among the targets of one assignment",
        "a later target of the statement binds the name by an assignment expression",
        "two values one after the other, then None",
        "two values one after the other, then a later target that reads the name",
        "an assignment expression in the element, a read of its name in the condition",
        "an assignment expression in the element gives a dangerous call, the condition reads the name",
        "an assignment expression of a built-in name whose own value holds the call",
        "an assignment expression whose own value holds the call, in a generator")
SECOND = ("the value of an assignment expression is the comprehension's own variable, an import's name",
          "the value of an assignment expression is the comprehension's own variable, a built-in's name",
          "an assignment expression in the element, a read of its name in the first iterable",
          "an assignment expression in the element gives a dangerous call, the first iterable reads the name",
          "an assignment expression in one arm of a conditional expression, a read of its name in the other",
          "two assignment expressions of one name, the second in a condition that may not reach it",
          "an assignment expression in the value of another of the same name",
          "None given by an assignment expression in a comprehension, then a dangerous value",
          "None given by an assignment expression in a comprehension, below an import of the name",
          "an assignment expression of a built-in name whose own value holds the call, in a function",
          "a read of the name before its assignment expression in the element")
FIVE = ("row 12 with compile", "row 12 with __import__", "row 12 with getattr", "global getattr, no body binds it",
        "global __import__, no body binds it", "global getattr in a class body, no body binds it")
FORMS = ("row 1, from a function", "row 2, from a class body", "row 2, from a comprehension", "row 10 under nonlocal")
NAMES = ("name, built-in above the own import", "name, B above the own import",
         "name, built-in above the own import, plain", "name, the call between two imports, plain",
         "name, an assignment after the import, plain")
PLAIN = ("plain twin of row 2", "plain twin of row 7", "plain twin of row 11")


@pytest.mark.parametrize("name, code, main, now", OTHER_BODY, ids=[row[0] for row in OTHER_BODY])
def test_a_name_another_body_binds_is_read_in_the_three_steps(name, code, main, now):
    assert _found(code) == ([] if now is None else [(now[0], _dangerous(now[1]))])


@pytest.mark.parametrize("code, expected", [
    # The look's k10a1h-4 (the lead's ruling): ONE place says which names are the built-in of that name, the
    # designer's five. A name a function or a class body declares global, which no body binds in the module, is the
    # built-in if it is one of them (before, only the three dangerous built-ins were read so in a function, so
    # getattr and __import__ named nothing there, though they did once another body assigned them)
    ("import os\ndef run(c):\n    global getattr\n    getattr(os, 'system')(c)\n", [(4, _dangerous("os.system"))]),
    ("def run(c):\n    global __import__\n    __import__('os').system(c)\n", [(3, _dangerous("os.system"))]),
    ("def run(s):\n    global compile\n    return compile(s, 'f', 'exec')\n", [(3, _dangerous("compile"))]),
    ("import os\nclass Box:\n    global getattr\n    y = getattr(os, 'system')(c)\n",
     [(4, _dangerous("os.system"))]),
    ("class Box:\n    global eval\n    y = eval(s)\n", [(3, _dangerous("eval"))]),
    # ... and names nothing otherwise, in a function and in a class body alike (a class body gave the name itself
    # there, so `os.system(c)` was reported where main reports nothing and Python finds no name `os`)
    ("def run(c):\n    global os\n    os.system(c)\n", []),
    ("class Box:\n    global os\n    y = os.system(c)\n", []),
    # ... also where a star import above would give the name: it is not asked for a name declared global (main's
    # rule for a function, which misses the call Python makes there; a class body asked it and reported)
    ("from os import *\ndef run(c):\n    global system\n    system(c)\n", []),
    ("from os import *\nclass Box:\n    global system\n    y = system(c)\n", []),
])
def test_a_global_name_no_body_binds_is_the_built_in_for_the_five_names_and_nothing_otherwise(code, expected):
    assert _found(code) == expected


@pytest.mark.parametrize("code, expected", [
    # The designer's answer of 2026-12-25 to question A1, his letter (b): "Where the calling body itself binds the
    # name above the call, that binding answers". The three findings of the question go: Python calls print, and
    # through the third neither getattr nor os.system
    ("def run(s):\n    global exec\n    exec = print\n    exec(s)\n", []),
    ("class Box:\n    global exec\n    exec = print\n    exec(s)\n", []),
    ("import os\ndef safe_get(o, n):\n    return print\ndef run(c):\n    global getattr\n    getattr = safe_get\n"
     "    getattr(os, 'system')(c)\n", []),
    # His clarification 1: that binding answers by the VALUE of the right-hand side. The built-in assigned to its own
    # name is the built-in, a finding kept; what a call gives is unknown, no finding
    ("def run(s):\n    global eval\n    eval = eval\n    return eval(s)\n", [(4, _dangerous("eval"))]),
    ("class Box:\n    global eval\n    eval = eval\n    y = eval(s)\n", [(4, _dangerous("eval"))]),
    ("def run(s):\n    global exec\n    exec = make()\n    exec(s)\n", []),
    # ... so another dangerous call assigned to the built-in's name is reported under the name of what was assigned
    # (it was reported as the built-in, which Python does not call there)
    ("import os\ndef run(c):\n    global exec\n    exec = os.system\n    exec(c)\n", [(5, _dangerous("os.system"))]),
    # ... read as the bindings of any name are in the order of the text: every assignment above the call must give
    # the value; a None is left out; a binding of another form (a def, a del) names nothing; and a call above the
    # binding is not answered by it: the built-in answers there, as before
    ("def run(s):\n    global eval\n    eval = eval\n    eval = print\n    eval(s)\n", []),
    ("def run(s):\n    global exec\n    exec = None\n    exec(s)\n", []),
    ("def run(s):\n    global exec\n    def exec(t):\n        return t\n    exec(s)\n", []),
    ("def run(s):\n    global exec\n    exec(s)\n    exec = print\n", [(3, _dangerous("exec"))]),
    # His clarification 2, a STATED LIMIT: a conditional binding stands above the call in the text and answers, so
    # nothing is reported, although Python calls the built-in when the branch did not run (main reports nothing
    # either)
    ("def run(s, quiet):\n    global exec\n    if quiet:\n        exec = print\n    exec(s)\n", []),
    # A `del` of the name that is a statement of the body itself ENDS the body's binding (the lead's ruling of
    # 2026-12-25 on the look k10a1j-5): the clause applies no longer, and the built-in answers again as it did
    # before the clause, which is what Python calls. The eighth sitting pinned no finding here: turned
    ("def run(s):\n    global exec\n    exec = print\n    del exec\n    exec(s)\n", [(5, _dangerous("exec"))]),
    ("class Box:\n    global exec\n    exec = print\n    del exec\n    y = exec(s)\n", [(5, _dangerous("exec"))]),
    ("def run(s):\n    global exec\n    del exec\n    exec(s)\n", [(4, _dangerous("exec"))]),
    # ... and a binding after the del answers again: an assignment by its value, a None by naming nothing
    ("def run(s):\n    global exec\n    exec = print\n    del exec\n    exec = len\n    exec(s)\n", []),
    ("def run(s):\n    global exec\n    exec = print\n    del exec\n    exec = None\n    exec(s)\n", []),
    ("def run(s):\n    global eval\n    eval = print\n    del eval\n    eval = eval\n    return eval(s)\n",
     [(6, _dangerous("eval"))]),
    # A `del` that MAY OR MAY NOT HAVE RUN (inside an if, a loop, a try, a with or a match; the end of an
    # `except ... as` clause, which deletes its name where the clause ran): one rule (the lead's, of the tenth
    # sitting). After a VALUE of the body it leaves the name unknown: nothing is reported, although Python calls the
    # built-in where it ran. STATED LIMITS, as the conditional binding is
    ("def run(s, quiet):\n    global exec\n    exec = print\n    if quiet:\n        del exec\n    exec(s)\n", []),
    ("def run(s, lock):\n    global exec\n    exec = print\n    with lock:\n        del exec\n    exec(s)\n", []),
    ("def run(s):\n    global exec\n    exec = print\n    try:\n        go()\n    except ValueError as exec:\n"
     "        pass\n    exec(s)\n", []),
    ("def run(s):\n    global exec\n    exec = print\n    try:\n        del exec\n    finally:\n        pass\n"
     "    exec(s)\n", []),
    # ... and where the body bound NOTHING of its own before it, nothing is bound after it either way: the road goes
    # on as before the clause and the built-in answers, which is what Python calls where the call is reached
    ("def run(s):\n    global exec\n    try:\n        go()\n    except ValueError as exec:\n        pass\n"
     "    exec(s)\n", [(7, _dangerous("exec"))]),
    ("def run(s, quiet):\n    global exec\n    if quiet:\n        del exec\n    exec(s)\n",
     [(5, _dangerous("exec"))]),
    ("def run(s, lock):\n    global exec\n    with lock:\n        del exec\n    exec(s)\n",
     [(5, _dangerous("exec"))]),
    ("def run(s):\n    global exec\n    try:\n        del exec\n    finally:\n        pass\n    exec(s)\n",
     [(7, _dangerous("exec"))]),
    # ROW 24 of the list (two values one after the other) was BUILT on the designer's answer E3 (c) of 2026-12-25,
    # so that the last value answered, and TAKEN BACK the same day: the look k10a1m found a call reported that
    # Python does not make (one name twice among the targets of one assignment; rows of the table hold its
    # inputs), and by the lead's decision made before the look the row is not mended again. So two values one
    # after the other give nothing, whichever is last: every assignment the reader sees must give the value (the
    # designer's sentence of 2026-12-22). Pins of the reader as it stands: values that agree answer, also where
    # the second stands under a condition
    ("import os\ndef run(c):\n    global exec\n    exec = os.system\n    exec = os.system\n    exec(c)\n",
     [(6, _dangerous("os.system"))]),
    ("import os\ndef run(c, q):\n    global exec\n    exec = os.system\n    if q:\n        exec = os.system\n"
     "    exec(c)\n", [(7, _dangerous("os.system"))]),
    ("import os\ndef run(c):\n    global exec\n    exec = os.system\n    exec = print\n    exec = os.system\n"
     "    exec(c)\n", []),
    # ... and an assignment of None is left out, here as anywhere (his sentence of that day: "a null excepted"),
    # so a None after the value does not take the finding away, although Python raises at the call
    ("import os\ndef run(c):\n    global exec\n    exec = os.system\n    exec = None\n    exec(c)\n",
     [(6, _dangerous("os.system"))]),
    # ROW 27 of the list (the designer's answer E3 (c) of 2026-12-25): a `finally` block has always run when the line
    # after the statement is reached, so a del that is a statement of the `finally` of a `try` that is itself a
    # statement of the body counts as a statement of the body: the binding is ended, and the built-in answers
    ("def run(s):\n    global exec\n    exec = print\n    try:\n        go()\n    finally:\n        del exec\n"
     "    exec(s)\n", [(8, _dangerous("exec"))]),
    ("def run(s):\n    global exec\n    exec = print\n    try:\n        go()\n    finally:\n        try:\n"
     "            go()\n        finally:\n            del exec\n    exec(s)\n", [(11, _dangerous("exec"))]),
    ("class Box:\n    global exec\n    exec = print\n    try:\n        go()\n    finally:\n        del exec\n"
     "    y = exec(s)\n", [(8, _dangerous("exec"))]),
    # ... not so where the `try` itself may not have run, where the del stands under a condition inside the
    # `finally`, or in the `try` block, an `except` or an `else` (it may not have run: the value is unknown)
    ("def run(s, q):\n    global exec\n    exec = print\n    if q:\n        try:\n            go()\n"
     "        finally:\n            del exec\n    exec(s)\n", []),
    ("def run(s, q):\n    global exec\n    exec = print\n    try:\n        go()\n    finally:\n        if q:\n"
     "            del exec\n    exec(s)\n", []),
    ("def run(s):\n    global exec\n    exec = print\n    try:\n        go()\n    except ValueError:\n"
     "        del exec\n    else:\n        pass\n    exec(s)\n", []),
    # ... the same after a del that always ran (unbound with unbound is unbound), and a binding below it answers
    ("def run(s, quiet):\n    global exec\n    exec = print\n    del exec\n    if quiet:\n        del exec\n"
     "    exec(s)\n", [(7, _dangerous("exec"))]),
    ("def run(s, quiet):\n    global exec\n    if quiet:\n        del exec\n    exec = print\n    exec(s)\n", []),
    # An except clause is two events: inside it the name is the exception (nothing the check can name), and at its
    # end the name is deleted where the clause ran, whatever was assigned inside: what the body held BEFORE the
    # clause is what the del meets
    ("def run(s):\n    global exec\n    try:\n        go()\n    except ValueError as exec:\n        exec(s)\n", []),
    ("def run(s):\n    global exec\n    try:\n        go()\n    except ValueError as exec:\n"
     "        exec = print\n    exec(s)\n", [(7, _dangerous("exec"))]),
    ("import os\ndef run(c):\n    global exec\n    try:\n        go()\n    except ValueError as exec:\n"
     "        exec = os.system\n    exec(c)\n", [(8, _dangerous("exec"))]),
    # The merge compares what the call would REACH (the look k10a1k-x5; his clarification 1): where the value the
    # body held is the built-in itself, the call reaches the built-in whether or not the del ran, so the finding
    # stays; any other value with unbound is unknown
    ("def run(s, q):\n    global eval\n    eval = eval\n    if q:\n        del eval\n    return eval(s)\n",
     [(6, _dangerous("eval"))]),
    ("def run(s):\n    global eval\n    eval = eval\n    try:\n        go()\n    except ValueError as eval:\n"
     "        pass\n    return eval(s)\n", [(8, _dangerous("eval"))]),
    ("def run(s, q):\n    global eval\n    eval = eval\n    class Keep:\n        global eval\n        if q:\n"
     "            del eval\n        y = eval(s)\n", [(8, _dangerous("eval"))]),
    ("import os\ndef run(c, q):\n    global exec\n    exec = os.system\n    if q:\n        del exec\n"
     "    exec(c)\n", []),
    # ... in a loop and in a match as under an if (the look k10a1k-13)
    ("def run(s, xs):\n    global exec\n    exec = print\n    for x in xs:\n        del exec\n    exec(s)\n", []),
    ("def run(s, xs):\n    global exec\n    for x in xs:\n        del exec\n    exec(s)\n",
     [(5, _dangerous("exec"))]),
    ("def run(s):\n    global exec\n    exec = print\n    match s:\n        case _:\n            del exec\n"
     "    exec(s)\n", []),
    # The same rule between a scope that runs in place and the bodies around it: a class body that bound nothing of
    # its own and may have deleted the name. A value around it: unknown, nothing reported. Nothing around it, or a
    # del around it that always ran: the built-in
    ("def run(s, q):\n    global exec\n    exec = print\n    class Keep:\n        global exec\n        if q:\n"
     "            del exec\n        y = exec(s)\n", []),
    ("def run(s, q):\n    global exec\n    class Keep:\n        global exec\n        if q:\n"
     "            del exec\n        y = exec(s)\n", [(7, _dangerous("exec"))]),
    ("def run(s, q):\n    global exec\n    exec = print\n    del exec\n    class Keep:\n        global exec\n"
     "        if q:\n            del exec\n        y = exec(s)\n", [(9, _dangerous("exec"))]),
    # What runs IN PLACE inside the body reads the name there (the lead's edge 1, mended at its cause on the look
    # k10a1j-3 and -x1): a list, set or dict comprehension and a class body run where they stand. Below the body's
    # binding the call is answered by it, above it by the built-in
    ("def run(xs):\n    global exec\n    exec = print\n    return [exec(s) for s in xs]\n", []),
    ("def run(xs):\n    global exec\n    r = [exec(s) for s in xs]\n    exec = print\n    return r\n",
     [(3, _dangerous("exec"))]),
    ("def run(s):\n    global exec\n    exec = print\n    class Keep:\n        y = exec(s)\n", []),
    # ... also in a calling CLASS body, whose own names a scope inside it does not see, while what it bound under
    # global is the module's name (the first four reported the built-in, where Python calls print and main reports
    # nothing)
    ("class Box:\n    global exec\n    exec = print\n    r = [exec(s) for s in xs]\n", []),
    ("class Box:\n    global exec\n    exec = print\n    class Keep:\n        y = exec(s)\n", []),
    ("class Box:\n    global exec\n    exec = print\n    r = {exec(s) for s in xs}\n", []),
    ("class Box:\n    global exec\n    exec = print\n    r = {s: exec(s) for s in xs}\n", []),
    ("class Box:\n    global exec\n    r = [exec(s) for s in xs]\n    exec = print\n", [(3, _dangerous("exec"))]),
    # ... also where the class body inside binds the name itself below the call (it reads the module's name until
    # then) or declares it global again (both reported the built-in as well)
    ("def run(s):\n    global exec\n    exec = print\n    class Keep:\n        y = exec(s)\n        exec = None\n",
     []),
    ("def run(s):\n    global exec\n    exec = print\n    class Keep:\n        global exec\n        y = exec(s)\n",
     []),
    # ... however deep: every scope that runs in place on the way out is asked, the innermost that bound the name
    # answering, and a del that is a statement of one of them ends what the bodies around it bound
    ("def run(xs):\n    global exec\n    exec = print\n    class Keep:\n        r = [exec(s) for s in xs]\n", []),
    ("class Box:\n    global exec\n    exec = print\n    class Keep:\n        class Deep:\n"
     "            r = [exec(s) for s in xs]\n", []),
    ("def run(s):\n    global eval\n    eval = print\n    class Keep:\n        global eval\n        eval = eval\n"
     "        y = eval(s)\n", []),
    ("def run(s):\n    global exec\n    exec = print\n    class Keep:\n        global exec\n        del exec\n"
     "        y = exec(s)\n", [(7, _dangerous("exec"))]),
    # What runs WHEN IT IS CALLED does not: a function, a lambda or a generator expression inside the body that
    # assigned the name is ANOTHER body, and the built-in answers "independently of what another body does" (his
    # words): reported, although Python calls print there. The cost of the clause that stays, stated in CONFIG.md
    # beside it; in a function and in a class body alike
    ("def outer():\n    global exec\n    exec = print\n    def inner(s):\n        exec(s)\n    return inner\n",
     [(5, _dangerous("exec"))]),
    ("def outer():\n    global exec\n    exec = print\n    return lambda s: exec(s)\n", [(4, _dangerous("exec"))]),
    ("def outer(xs):\n    global exec\n    exec = print\n    return (exec(s) for s in xs)\n",
     [(4, _dangerous("exec"))]),
    ("class Box:\n    global exec\n    exec = print\n    def go(self, s):\n        exec(s)\n",
     [(5, _dangerous("exec"))]),
    ("class Box:\n    global exec\n    exec = print\n    go = lambda s: exec(s)\n", [(4, _dangerous("exec"))]),
    # Another function that assigns the name too is another body: the calling body's own binding still answers
    ("def setup():\n    global exec\n    exec = make()\ndef run(s):\n    global exec\n    exec = print\n"
     "    exec(s)\n", []),
    # The clause narrows the built-in ALONE (the lead's ruling of 2026-12-25 on its reach). The second step is read
    # as before: another body's import answers, also where the calling body bound the name itself above the call
    # (main reports the same; Python calls print: a cost of step 2 that stays)
    ("def setup():\n    global exec\n    from os import system as exec\ndef run(s):\n    global exec\n"
     "    exec = print\n    exec(s)\n", [(7, _dangerous("os.system"))]),
    # ... and a name that is none of the five is read as before: the module's import answers over the calling
    # body's assignment (a case of main's own tests), and a name only that body assigns names nothing
    ("import os\n\ndef refresh(cmd):\n    global os\n    os = reload(os)\n    os.system(cmd)\n",
     [(6, _dangerous("os.system"))]),
    ("import os\ndef run(c):\n    global runner\n    runner = os.system\n    runner(c)\n", []),
])
def test_where_the_calling_body_itself_binds_a_built_in_name_under_global_that_binding_answers(code, expected):
    assert _found(code) == expected


@pytest.mark.parametrize("code, expected", [
    # The designer's answer of 2026-12-25 to question A2, his letter (a): the five names answer as the built-in by
    # the language's kind, not by whether another body binds the name. So a call through getattr in a function that
    # declares it global is followed where no body binds getattr (a row of the table) and where another function
    # assigns it alike (the example CONFIG.md gives beside the five names)
    ("import os\ndef setup():\n    global getattr\n    getattr = make()\ndef run(c):\n    global getattr\n"
     "    getattr(os, 'system')(c)\n", [(7, _dangerous("os.system"))]),
    # ... and independently of what another body does: also after a function that ran assigned the name, where
    # Python calls what was assigned (the cost CONFIG.md states among the known limitations, through getattr)
    ("import os\ndef safe_get(o, n):\n    return print\ndef setup():\n    global getattr\n    getattr = safe_get\n"
     "setup()\ngetattr(os, 'system')(c)\n", [(8, _dangerous("os.system"))]),
])
def test_the_five_names_answer_by_their_kind_whatever_another_body_assigns(code, expected):
    assert _found(code) == expected


def test_the_column_says_what_it_adds_and_what_it_loses_against_main():
    """The designer's condition 1 of 2026-12-24 on reading (iii): the whole column is stated against main. Among the
    seven inputs and two mirrors, the thirteen rows and the five stops, no finding is added beyond rows 1, 9 and 12
    (his sentence, narrowed by him), and the losses are those he names: I1, I2 and I6; rows 2, 6, 7
    and 10; stops 1 and 2 (his steps 3 and 2), stop 4 (the limit of a further name) and stop 5 (the order of the
    text, no other body). Every further row is stated apart: the shapes of his condition 2, the rows of the cost of
    the built-in, the rows of the calling body's own binding (his letter (b) of 2026-12-25: main reports nothing on
    any of them; a finding stands on six, the two where the value assigned is the built-in itself, the one where
    it is another dangerous call, the one where a del that always runs ended the binding, and the two where a del
    that may have run met nothing of the body's own), a scope inside the
    calling body (main reports nothing; a finding stands on one, the function inside, which is another body), what
    the clause takes from main (main reports on all four: three findings go, one changes its name), the steps that
    are not narrowed (all six as main), a statement's own binding inside its own value (a finding stands on three:
    one that main does not give, under global, and two as main), the edges where the model's answer is not what
    Python does (two findings of main lost, four that main does not give, seven as main), the inputs of the look of
    the last stretch (two findings of main lost, three that main does not give, nine as main), the inputs of the look
    of the reverted head (five findings of main lost, four that main does not give, two as main), the five names at one
    place, the further forms of rows 1, 2 and 10, the rows of a finding that changes its name (none of them among
    the inputs, the mirrors, the rows and the stops; the call is reported on both sides at the same line, under
    another name), and the three rows of a name no body declares global or nonlocal, which reading (a) answers.
    Which of the findings stand where Python raises or makes another call is said in the measured column (by
    reading), not here. A statement about the table, so green on any base: what main reports for each row is
    measured by the waiting runs, not here"""
    rows = {name: (main, now) for name, _code, main, now in OTHER_BODY}
    twenty = list(rows)[:20]  # the nine, M1 with the call in the scope itself, and a nonlocal twin of each
    assert len(rows) == len(OTHER_BODY) == 144 and set(NINE) <= set(twenty)
    assert list(rows)[20:] == [*ROWS, *STOPS, *SHAPES, *COST, *OWN, *INSIDE, *TAKES, *STEPS, *WITHIN, *EDGES, *LOOK,
                               *SECOND, *FIVE, *FORMS, *NAMES, *PLAIN]
    added = [name for name, (main, now) in rows.items() if main is None and now is not None]
    lost = [name for name, (main, now) in rows.items() if main is not None and now is None]
    changed = [name for name, (main, now) in rows.items() if None not in (main, now) and main != now]
    stated = [*twenty, *ROWS, *STOPS]
    assert [name for name in added if name in stated] == [
        "row 1", "row 9, class body", "row 9, comprehension", "row 12", "row 12, from a function"]
    assert [name for name in lost if name in stated] == [
        "I1", "I2", "I6", "I1 nonlocal", "I2 nonlocal", "I6 nonlocal", "row 2", "row 6", "row 7", "row 10",
        "stop 1", "stop 1 nonlocal", "stop 2", "stop 2 nonlocal", "stop 4", "stop 5"]
    own_found = ["row 12, the calling body assigns the built-in itself",
                 "the calling class body assigns the built-in itself",
                 "the calling body assigns another dangerous call", "the calling body assigns, then a del",
                 "the calling body, the name of an except clause",
                 "the calling body, a del under an if and no binding above",
                 "the calling body assigns, a function inside calls"]
    assert all(rows[name][0] is None for name in (*OWN, *INSIDE))
    assert all(rows[name][0] is not None for name in TAKES) and all(rows[name][0] == rows[name][1] for name in STEPS)
    assert all(rows[name][0] == rows[name][1] for name in WITHIN[1:])
    assert [name for name in added if name not in stated] == [
        *SHAPES[2:], *COST[:3], *own_found, WITHIN[0], EDGES[3], EDGES[9], EDGES[10], EDGES[11], LOOK[5], LOOK[11],
        LOOK[12], SECOND[0], SECOND[1], SECOND[3], SECOND[4], *FIVE, "plain twin of row 11"]
    assert [name for name in lost if name not in stated] == [
        "shape 2, B safe", *TAKES[:3], *EDGES[:2], LOOK[10], LOOK[13], SECOND[2], SECOND[5], SECOND[6], SECOND[8],
        SECOND[10], *FORMS[1:], "plain twin of row 7"]
    assert changed == [TAKES[3], *NAMES] and all(rows[name][0][0] == rows[name][1][0] for name in changed)


@pytest.mark.parametrize("code, expected", [
    # the twin of I5: with no other body the import answers the same
    ("from os import system\ndef setup():\n    pass\ndef run(c):\n    return system(c)\n",
     [(5, _dangerous("os.system"))]),
    # one helper, two anchors: at the call's line the module's own state is its import (step 1, a finding at line 2);
    # at the end of its body it is the def, which names nothing (step 3, none at line 9)
    ("from os import system\nsystem(c)\ndef system(c):\n    return c\ndef setup():\n    global system\n"
     "    system = print\ndef run(c):\n    return system(c)\n", [(2, _dangerous("os.system"))]),
    # step 1 in the call's own scope and from a class body, which reads the module at its class statement
    ("from os import system\nsystem(c)\ndef setup():\n    global system\n    system = print\n",
     [(2, _dangerous("os.system"))]),
    ("from os import system\nclass Box:\n    y = system(c)\ndef setup():\n    global system\n    system = print\n",
     [(3, _dangerous("os.system"))]),
    # step 1 under nonlocal: the function's own import answers, whatever an inner function imports
    ("def outer(cmd):\n    import os\n    def inner():\n        nonlocal os\n        import fakeos as os\n"
     "    os.system(cmd)\n", [(6, _dangerous("os.system"))]),
    # step 2 at a call above the module's own binding: its body imports the name nowhere above the call (here
    # nowhere at all), so the other body's import answers
    ("system(c)\ndef setup():\n    global system\n    from os import system\nsystem = print\n",
     [(1, _dangerous("os.system"))]),
    # the call's own scope is read at the call's line: a binding of the scope's own body that reaches the call answers,
    # and its import below the call does not (step 3 on the assignment above; main reported os.system, its import
    # counting without order; rows 2 to 8 of the table hold the other case, where no binding of the scope's own
    # body stands above the call)
    ("system = print\nsystem(c)\nfrom os import system\ndef setup():\n    global system\n    system = print\n", []),
    # step 2 asks that the scope's own body imports the name NOWHERE ABOVE THE PLACE that is read: where it does,
    # the body's import is not asked, and the scope's own assignment after its import answers (step 3), as it
    # does for a name no other body binds
    ("import pickle\nimport json as loader\nloader = pickle\ndef setup():\n    global loader\n"
     "    import yaml as loader\ndef run(b):\n    return loader.loads(b)\n", [(8, _dangerous("pickle.loads"))]),
    # step 3, every assignment the reader sees: those of the other body agree, a finding (the twin of I7)
    ("e = eval\ndef f():\n    global e\n    e = eval\ndef g(s):\n    return e(s)\n", [(6, _dangerous("eval"))]),
    ("def outer():\n    e = eval\n    def f():\n        nonlocal e\n        e = eval\n    def g(s):\n"
     "        return e(s)\n    return g\n", [(7, _dangerous("eval"))]),
    # ... two other bodies: every one of them must give the value (the look's k10a1f-4)
    ("e = eval\ndef f():\n    global e\n    e = eval\ndef h():\n    global e\n    e = eval\ndef g(s):\n"
     "    return e(s)\n", [(9, _dangerous("eval"))]),
    ("e = eval\ndef f():\n    global e\n    e = eval\ndef h():\n    global e\n    e = print\ndef g(s):\n"
     "    return e(s)\n", []),
    # ... an assignment of None by the other body is left out, as the scope's own is
    ("e = eval\ndef f():\n    global e\n    e = None\ndef g(s):\n    return e(s)\n", [(6, _dangerous("eval"))]),
    # ... and one the reader cannot follow gives no value
    ("e = eval\ndef f():\n    global e\n    e = make()\ndef g(s):\n    return e(s)\n", []),
    ("e = eval\ndef f():\n    global e\n    e += 1\ndef g(s):\n    return e(s)\n", []),
    # the value another body assigns is read where that body stands: its own import of the name decides
    ("import os\nrun = os.system\ndef setup():\n    global run\n    import os\n    run = os.system\n"
     "def go(c):\n    return run(c)\n", [(8, _dangerous("os.system"))]),
    ("import os\nrun = os.system\ndef setup():\n    global run\n    import fakeos as os\n    run = os.system\n"
     "def go(c):\n    return run(c)\n", []),
    # values are compared as they are spelled once followed (the look's k10a1f-3; CONFIG.md says it): eval beside
    # builtins.eval, and eval read above the module's last star import beside eval read from a function, are two
    # values; with the star import above both they are one
    ("import builtins\ne = eval\ndef f():\n    global e\n    e = builtins.eval\ndef g(s):\n    return e(s)\n", []),
    ("e = eval\nfrom os import *\ndef f():\n    global e\n    e = eval\ndef g(s):\n    return e(s)\n", []),
    ("from os import *\ne = eval\ndef f():\n    global e\n    e = eval\ndef g(s):\n    return e(s)\n",
     [(7, _dangerous("eval"))]),
    # a name the other body gives its own value names nothing: no cycle is followed
    ("e = eval\ndef f():\n    global e\n    e = e\ndef g(s):\n    return e(s)\n", []),
])
def test_the_three_steps_at_both_places_and_every_assignment_the_reader_sees(code, expected):
    assert _found(code) == expected


@pytest.mark.parametrize("code", [
    # The designer's letter 11 of 2026-12-24, (a): the word "assignments" of his step 3 is widened to "any other
    # binding" (the reason at his :38): a def, a class, a loop target, a with or except name, a match capture or a del
    # that another body makes of the name is a binding of the scope whose value the reader does not follow, so the
    # scope's own `e = eval` does not stand (reporting `eval` there would be the false finding his I7 removed)
    "e = eval\ndef f():\n    global e\n    def e(s):\n        return s\ndef g(s):\n    return e(s)\n",
    "e = eval\ndef f():\n    global e\n    class e:\n        pass\ndef g(s):\n    return e(s)\n",
    "e = eval\ndef f(xs):\n    global e\n    for e in xs:\n        pass\ndef g(s):\n    return e(s)\n",
    "e = eval\ndef f(m):\n    global e\n    with m as e:\n        pass\ndef g(s):\n    return e(s)\n",
    "e = eval\ndef f():\n    global e\n    try:\n        pass\n    except Exception as e:\n        pass\n"
    "def g(s):\n    return e(s)\n",
    "e = eval\ndef f(v):\n    global e\n    match v:\n        case e:\n            pass\ndef g(s):\n    return e(s)\n",
    "e = eval\ndef f():\n    global e\n    del e\ndef g(s):\n    return e(s)\n",
    "def outer():\n    e = eval\n    def f():\n        nonlocal e\n        def e(s):\n            return s\n"
    "    def g(s):\n        return e(s)\n    return g\n",
])
def test_a_binding_another_body_makes_in_another_form_gives_no_value(code):
    assert _found(code) == []


@pytest.mark.parametrize("code, expected", [
    # The look's k10a1g-1, under the designer's reading (iii): an import the scope's own body makes BELOW the place
    # that is read is never the value of a name read above it. Step 2 is asked at the place: the module imports
    # `loads` nowhere above `run = loads`, and setup imports it, so `loads` is json.loads there (which is what Python
    # runs), `run` holds nothing dangerous and `run(b)` is not reported
    ("def setup():\n    global loads\n    from json import loads\nsetup()\nrun = loads\nfrom pickle import loads\n"
     "run(b)\n", []),
    # ... and where the other body imports a dangerous call, the value read above the module's own import is that
    # call (the look: "not every added finding is false")
    ("def setup():\n    global os\n    import os\nsetup()\nrun = os.system\nimport os\nrun(c)\n",
     [(7, _dangerous("os.system"))]),
    # ... nor is the import below the value another body assigns: `run = system` in the class body is read above the
    # module's import of `system`, which no other body imports and which is none of the five built-ins, so it names
    # nothing, and the module's own `run = os.system` does not stand beside it (Python calls print)
    ("import os\ndef setup():\n    global system\n    system = print\nsetup()\nrun = os.system\nclass Keep:\n"
     "    global run\n    run = system\nfrom os import system\nrun(c)\n", []),
    # the built-in read as a value above the module's own binding of the name: `run` holds the built-in
    ("run = eval\neval = print\ndef setup():\n    global eval\n    eval = make()\nrun(s)\n",
     [(6, _dangerous("eval"))]),
])
def test_a_name_read_as_a_value_above_the_scope_s_own_bindings_follows_the_three_steps(code, expected):
    assert _found(code) == expected


def test_a_loader_named_above_its_import_is_the_one_the_other_body_imports(tmp_path):
    """The look's k10a1g-1, input B and its turned form, under the designer's reading (iii): a Loader read above the
    module's own import of its name is the one a function imports under global (step 2 at the place), not the one
    the import below binds: SafeLoader passes with no word (the load Python makes when the function ran), and
    Loader is reported, where the import below would have said the contrary"""
    code = ("import yaml\ndef setup():\n    global L\n    from yaml import {first} as L\nsetup()\n"
            "yaml.load(s, Loader=L)\nfrom yaml import {below} as L\n")
    safe = Headrace(str(_project(tmp_path, code.format(first="SafeLoader", below="Loader"))),
                    language="python").check_file("a.py")
    assert [v for v in safe.violations if v.type == "pattern"] == [] and safe.skips == []
    assert _found(code.format(first="Loader", below="SafeLoader")) == [
        (6, _dangerous("yaml.load with an unsafe Loader"))]


@pytest.mark.parametrize("sentence", [
    # the designer's condition 2 of 2026-12-23 and his condition 3 of 2026-12-24: the three-step order, the anchor
    # reading of step 2 and the module-anchor rule of the built-ins stand in CONFIG.md, section 11
    "a name another body binds under `global` or `nonlocal` is read in three steps, in this order",
    "the class statement or the comprehension for a class body or a comprehension that reads the name",
    "One: where they make the name an import there, that import answers",
    "Two: otherwise, where the scope's own body imports the name nowhere above the place that is read and another "
    "body imports it, the last import the other bodies make answers",
    "An import the scope's own body makes below the place does not count for this step, whatever it binds the name to",
    "Three: otherwise the scope's own bindings answer",
    "stands only when every assignment other bodies make of the name gives that value too",
    "In the module, the name is the built-in of that name if it is one of `eval`, `exec`, `compile`, `__import__` "
    "and `getattr`, and otherwise names nothing",
    "since a star import is no binding of a name",
    "In a function, the name is read as a local not yet bound and names nothing",
    # ... the justification recorded beside the exception (his condition 3)
    "The five built-in names are a stated exception to the rule that the reader treats no name by what it is "
    "called: they are of Python's own kind, the names the language resolves without a binding in the module",
    # ... the costs he named, and the calls that are missed, said as limits
    "although that function may never have run",
    "although Python calls what was assigned when that body ran first",
    "a class body reads a name it has not yet bound in the module",
    # ... the look k10a1h (the lead's rulings of 2026-12-24, evening): one place for the five names, also for a
    # global name no body binds (k10a1h-4); the clauses of the known limitations that the built-in rule made untrue,
    # put right (k10a1h-3); the built-in reported where the calling body assigned the name itself, said (k10a1h-1);
    # the call that is missed under nonlocal, said (k10a1h-x2)
    "a global name that no body binds in the module is that built-in if it is one of the five, in a function and in "
    "a class body alike",
    "the five built-ins read in the module excepted",
    "is the built-in as the value of an assignment too",
    "Every other name that another body binds is read by its bindings alone",
    "where an inner function that ran assigned the name under `nonlocal`",
    # ... the look k10a1i (the lead's rulings of 2026-12-24, 20:10): the clauses that were too wide, put right. The
    # calling body's own assignment answers in Python only where its statement ran (k10a1i-5); for a call in a
    # function the built-in is reported only where the module binds the name nowhere (k10a1i-x1); the other body's
    # import is not what Python calls where a binding of the scope's own stands between that body's run and the call
    # (k10a1i-x2); and the cost through getattr or __import__ names the call they would give (k10a1i-6)
    "the module's own body binds it nowhere above the place that is read (for a call in a function that is the end "
    "of the module's body, so nowhere at all)",
    "which it also calls where the function did run and that binding stands between its run and the call",
    "where the name is `getattr` or `__import__`, the call named through it is reported in the same way",
    "whatever `safe_get` gives",
    # ... the designer's answers of 2026-12-25 (his letter (b) to question A1, with its two clarifications; his
    # letter (a) to question A2; his word on Told A3) and the lead's rulings of that day. The calling body's own
    # binding answers in place of the built-in, by the value it gives; the two limits stand BESIDE the clause (the
    # conditional binding; a function inside the body is another body); the clause narrows the built-in alone; the
    # exception of the five is by the language's kind and not by whether another body binds the name, with his
    # reason; and the cost of the second step that stays is said
    "the names Python resolves without a binding in the module. They answer as the built-in by that kind of the "
    "language, and not by whether another body binds the name",
    "as it does where another function assigns `getattr` under `global`",
    "where the body that reads the name declares it `global` and itself binds it above the place that is read, that "
    "binding answers in place of the built-in",
    "so by the value it gives",
    "with `eval = eval`, `eval(s)` reports `eval`, the built-in being the value assigned",
    "The model behind the clause is one",
    "A binding above the call answers also where it is conditional",
    "although Python calls the built-in when `quiet` is false",
    "that body is another body, and the built-in still answers",
    "The clause narrows the built-in alone",
    "This cost of the second step stays: a binding of the scope's own body above the place that is no import does "
    "not keep the other body's import from answering",
    "the body that makes the call is read by its own binding above the call, within the limits said above",
    "`run(c)` in another, or below it in that same function",
    # ... the look k10a1j and the lead's rulings on it (2026-12-25, the ninth sitting). Which scopes inside the body
    # read the name at their place and which are another body (k10a1j-3, -x1); a del that always runs ends the
    # binding, a del under a condition and an except name leave the value unknown (k10a1j-5, -7); and the cost of
    # the steps that are not narrowed, stated WHOLE, with the right reason for the example of `os = reload(os)`
    # (k10a1j-1, -2, -x2)
    "What runs in place inside that body reads the name there",
    "also where the class body declares the name `global` again or binds it itself below the call",
    "What runs when it is called does not",
    "A `del` of the name that is a statement of the body itself ends its binding",
    "`exec = print`, `del exec`, `exec(s)` reports `exec`, which Python calls",
    # the model, stated once, and the del that may or may not have run as an event of it (the lead's rule and his
    # condition of the tenth sitting: the limits are read off the model, not added to a list)
    "The name holds what the body's own bindings above the place left it holding, with those of every body that "
    "runs in place around it",
    "where the body bound nothing of its own, or what it bound is gone, the road goes on as before the clause and "
    "the built-in answers",
    "A `del` that may or may not have run is an event of the same kind",
    "After a value it leaves the name unknown, so nothing is reported, although Python calls the built-in where it "
    "ran",
    "where the body bound nothing of its own before it, nothing is bound after it either way, and the built-in "
    "answers",
    "`except ValueError as exec:`, then `exec(s)` reports `exec`, which Python calls whichever way the `try` went",
    "a context manager can swallow an exception and skip the rest of its block, so nothing in a `with` is certain to "
    "have run",
    "Inside an `except ... as` clause the name is the exception, which the check cannot name",
    "The steps before it are read as they were, and there the calling body's own binding above the call is not asked",
    "Where the module's own body binds the name above the place that is read (anywhere in the module, for a call in "
    "a function), that answers",
    "through the module's import, as one of the five names would",
    "also where the calling body itself makes the import and binds the name again above the call",
    "and where its import stands below the call",
    "the answer is the previous release's",
    # ... the cost of the steps that are not narrowed goes both ways (the look k10a1k-x2): a call reported that
    # Python does not make, and a dangerous call missed, with one example of the second
    "a call is reported that Python does not make, as in these three examples, or a dangerous call is missed",
    "`exec = None` at module level, then `global exec`, `exec = os.system` and `exec(c)` in a function, is not "
    "reported",
    # ... what a statement binds takes effect when its value has been made (the look k10a1k-1 and -x1)
    "What a statement binds takes effect when its value has been made, and its targets are bound from left to right",
    "So it does not answer a read in a list, set or dict comprehension that is part of that statement's value, which "
    "runs in place",
    # ... and the readings beside that rule that the look k10a1l found (-1, -x1, -x3, -14), each said. The reader
    # was not changed for them then (the lead's ruling of 2026-12-25). Of the two that the designer's answer E3 (c)
    # of that day named, the assignment expression is closed (row 22, below); the generator's (row 23) was built
    # and taken back after the look k10a1m, and reads as it did. The later target and the header of a class
    # statement stay as they were
    # ROW 23 (built and taken back on 2026-12-25): a generator expression is read as another body again; rows 20
    # and 21 both said plainly, and the false finding of the tuple assignment
    "A generator expression is read as another body, as built, also where the statement itself consumes it",
    "`system = any(system(c) for c in cs)` below that import is not reported, although Python calls `os.system` "
    "before it binds the name",
    "nor is `system, *rest = (system(c) for c in cs)`, which unpacks the generator before it binds the name",
    "reports `os.system`, although Python calls `json.loads`",
    # ROW 22: an assignment expression does not answer a read inside its own value
    "nor an assignment expression inside its own value, also where a comprehension holds both",
    "`[(system := system(c)) for c in cs]` below that import reports `os.system`, which the first pass calls",
    "where another assignment expression of that name stands below the read in the comprehension, every one of them "
    "counts for it, its own too",
    "Five readings beside this rule are not what Python does",
    # ... the look of the reverted head (k10a1n) and its check: stated, not mended (the lead's decision). x1, older
    # than the stretch: the value of an assignment expression inside a comprehension is read in the scope around
    "The value of an assignment expression inside a comprehension is read in the scope around the comprehension",
    "`r = [(run := system) for system in handlers]` below `from os import system`, then `run(c)`, reports "
    "`os.system`, although Python calls the last of `handlers` (the previous release reports nothing",
    "`r = [(run := eval) for eval in evals]`, then `run(s)`, reports `eval`",
    # ... -1 and -2: the same order of the text for a read in the first iterable and in the other arm
    "The same holds for a read in the comprehension's first iterable, which runs once before any pass",
    "and for a read in the other arm of a conditional expression",
    # ... -3: the cost of the rule for two assignment expressions of one name, and its reason said rightly
    "since one of them may run before the read, as one in a condition does",
    "That costs a finding where the other one runs after the read or not at all",
    # ... -4: a None that an assignment expression inside a comprehension gives is not left out
    "one that an assignment expression inside a comprehension makes excepted: it counts as a value the check "
    "cannot name",
    "an assignment of `None` left out (but for one made by an assignment expression inside a comprehension",
    # ... -x2: the built-in's own name, at module level and in a function
    "and at module level, with no binding above it,",
    "in a function the expression makes the name a local that is not yet bound there",
    "a read inside its own value excepted",
    # ... the look k10a1m-5: for a built-in name the row adds a finding the previous release does not give
    "`[(eval := eval(s)) for s in xs]` reports `eval`, which the first pass calls and the previous release does not "
    "report",
    # ... k10a1m-6: inside a generator expression the finding of the previous release stays lost
    "Inside a generator expression that does not hold: the scope around it is read as built, where the assignment "
    "expression has run",
    "`list((system := system(c)) for c in cs)` below that import is not reported, although the first pass calls "
    "`os.system`",
    # ... k10a1m-x3: an assignment expression above the read in the text counts, though it may run after it. The
    # designer's note of 2026-12-25 on the join (his letter of that evening, lines 73-78): the finding it gives is
    # "a cost of the head that joins", to be stated beside the costs of rows 23 and 24 "in the same way you state
    # the row-23 false finding": so it is one of the readings that are not what Python does, with its input, what
    # Python calls and what the previous release reports
    "An assignment expression that stands above the read in the text counts for it, as any binding above a read "
    "does, also where it runs after the read",
    "`r = [(run := os.system) for c in cs if (run := run(c))]` below `from json import loads as run` reports "
    "`os.system`, although Python calls `json.loads` on the first pass (the previous release reports nothing",
    "`[(system := print) for c in cs if (system := system(c))]` below `from os import system` is not reported, "
    "although the condition runs first and calls `os.system`",
    "so the first pass of `[system(c) or (system := print) for c in cs]` below `from os import system`, which "
    "calls `os.system`, is not reported",
    "`exec, d[exec(s)] = print, 1` reports `exec`, although Python calls `print`",
    "a class body is read at the start of its class statement, so an assignment expression in that statement's own "
    "header is not counted for it",
    # ... the model said as the reader has it (the look k10a1l-5, -4, -3, -6, -7, -11, -10): two values one after
    # the other; the built-in under its own name after a del that may have run, and the limit of its spelling; a
    # conditional binding below such a del; a del in a try and in its finally; two except clauses of one name;
    # and that the model is asked only where the built-in would answer
    # ROW 24 (built and taken back on 2026-12-25): two values one after the other give nothing again
    "`exec = print`, `exec = os.system`, `exec(c)` is not reported: every assignment the check sees must give the "
    "value",
    # ... what stays true whatever that row is: a None after the value is left out
    "An assignment of `None` is left out here as anywhere",
    "`exec = os.system`, `exec = None`, `exec(c)` reports `os.system`, although Python raises at the call",
    "the built-in bound to its own name (`eval = eval`, `if q: del eval`, `eval(s)` reports `eval`), as far as it is "
    "spelled so",
    "after `eval = builtins.eval` the same body is not reported, although Python calls the built-in either way",
    "A binding below such a `del` starts anew, as below any `del`, so a conditional binding there answers alone",
    # ... the list of the dels that may not have run names the exception of row 27, and the limit of the conditional
    # binding names the two values of row 24, so that neither sentence says more than the reader does
    "a `del` inside an `if`, a loop, a `try` (a statement of its `finally` block excepted, as said below), a `with` "
    "or a `match`",
    "as if it had run, where the body gave the name no other value above it (two values are read as said above)",
    # ROW 27: the `finally` block has always run
    "The `finally` block is different: it has always run when the line after the statement is reached",
    "`exec = print`, then `try:` with `finally: del exec`, then `exec(s)` reports `exec`, which Python calls",
    "Two `except` clauses that bind the same name, one the last statement of the other, leave the name unknown below "
    "them",
    "at module level, and for a class body's own name, a `del` and the end of an `except` clause leave the name with "
    "no value, as in the previous release",
    "`system = [system(c) for c in cs]` below `from os import system` reports `os.system`",
    "a loop's target does not answer inside its own iterable",
    # ... and the sister of the cost he knows (the look k10a1k-2; not built): a class body that always ran
    "a class body that stands above the call and assigns the name under a `global` of its own is another body in "
    "this sense too, although it always ran, being run where it stands",
    "and the other way round a call is missed",
    # ... each limit said as far as it goes and no further: the conditional binding stays in the module once a call
    # made it (shown by a run of the input, 2026-12-25); an except clause deletes its name only where it ran
    "as long as no earlier call bound the name (the binding is the module's and stays)",
    # ... the one true finding of the previous release that the conditional binding loses, and its sister, said in
    # CONFIG.md too (the designer's answer E2 (a) of 2026-12-25 takes it as written there)
    "In one shape that limit takes a finding of the previous release that was true",
    "with `if quiet: eval = print` there, the call was reported as `eval` and is not now, although Python calls the "
    "built-in when `quiet` is false",
    "and with `eval = print` and then `if quiet: del eval` there, although Python calls it when `quiet` is true",
    # ... how values are compared (k10a1f-3)
    "`eval` and `builtins.eval` are two values",
    # ... with the limit of branches kept visible on this road (I6), and the limit of a further name
    "the `def` in the `except` clause being last in the order of the text",
    "a further name it is assigned to is not followed",
    # ... the two rows of OTHER_BODY of which only the rule was said, not the way on which Python does otherwise ("the
    # calling body, a del under an if and no binding above"; "the calling body assigns a comprehension that calls the
    # name"): the designer's standard asks a sentence for every known wrong answer
    "with `global exec`, `if quiet: del exec` and `exec(s)`, where nothing else bound the name in the module, `exec` is "
    "reported, and Python calls the built-in when `quiet` is false; when `quiet` is true the `del` raises `NameError`",
    "with `global exec`, `exec = [exec(s) for s in xs]` reports `exec`, which Python calls the first time the function "
    "runs; the second time the name holds the list the first call made, and the call raises `TypeError`",
])
def test_config_states_the_three_steps_and_their_limits(sentence):
    assert sentence in _section_11()


def _section_11():
    from pathlib import Path
    text = (Path(__file__).resolve().parents[1] / "CONFIG.md").read_text(encoding="utf-8")
    start = text.index("\n## 11. ")
    return text[start:text.index("\n## 12. ", start)]


def _python_entry():
    """The entry of the CHANGELOG on Python's dangerous calls through a binding, read by its first words
    (tests/_changelog.py: no test reads the CHANGELOG by position, tests/test_changelog_read_by_name.py)"""
    return _changelog.entry("**The dangerous-call check follows a Python name to the call it is bound to**")


@pytest.mark.parametrize("sentence", [
    # the designer's conditions 1 and 2 of 2026-12-24: what starts and what stops against the previous release for
    # a name another body binds, the rows that are added and the stated losses, the two shapes of step 2 at the
    # place; the looks k10a1f-2, k10a1g-3 and k10a1g-7: the stops and their twins under nonlocal named
    "Beyond those nine, every further shape of such a name is told apart",
    "The second step is read at the place of the call, as the first and the third are",
    "in the module the name is the built-in if it is one of `eval`, `exec`, `compile`, `__import__` and `getattr` "
    "and otherwise names nothing",
    "A finding of the previous release stops in these shapes",
    "both also under `nonlocal`",
    "a star import is no binding of a name",
    "the function's import answers",
    "the class body reads the module's name there",
    "keeps its finding through that import",
    # the check's k10a1g-x1: os.system(c) above import os keeps its finding only where nothing binds os above it
    "keeps its finding there where nothing binds `os` above the call",
    # his sentence on the census, as he narrowed it (said of the table as it stands, k10a1h-9), and the tests of the
    # previous release that change
    "Among the inputs, the mirrors, the rows and the stops no finding is added beyond rows 1, 9 and 12",
    "three cases of `tests/test_forbidden_patterns_binding_forms.py`",
    # the look k10a1h: the start of the built-in is said with when it is true and when it is false (k10a1h-x1, -1,
    # -7), and so is the start through the other body's import (k10a1h-5); the stop of his row 2 is said for a
    # class body and a comprehension too (k10a1h-6), and the stop under nonlocal (k10a1h-x2); the five names at one
    # place (k10a1h-4)
    "not every such finding is true, since the check does not track when a body runs",
    "where it never ran, Python finds no such name at the call",
    "or in a class body or a list, set or dict comprehension the module holds, stands above every binding the "
    "module makes",
    "an inner function assigns the name under `nonlocal`",
    "a global name the module does not bind is the built-in of that name for the five the check knows",
    # the look k10a1i: a finding can change its NAME, which no sentence said (k10a1i-3 and its check: with another
    # body, and by the order of the text alone); what the previous release reported in the shapes that start
    # (k10a1i-3: not nothing where an import of the scope's own gives a dangerous call); what Python calls where the
    # built-in is reported and not called (k10a1i-4, -5, -6) and where the other body's import is (k10a1i-x2); and
    # the start that does not happen for a call in a function (k10a1i-x1)
    "a finding changes its name where the binding that answers now and the binding that answered before both give "
    "a dangerous call",
    "was reported as `os.system` and is reported as `os.popen`",
    "an `ignore_names` item written for the earlier name does not match the finding under its new name",
    "was reported as `pickle.loads` and is reported as `marshal.loads`",
    "The previous release reported nothing in these shapes except where an import of the scope's own body binds "
    "the name to a dangerous call",
    "was reported as `os.system` and is reported as `eval`, the built-in Python calls there",
    "was reported as `os.popen` and is reported as `os.system`, which Python calls there",
    "for a call in a function that reads the module's name, only where the module binds the name nowhere",
    "unless a loop comes back to the call",
    "Python calls what the star import gives",
    "whatever `safe_get` gives",
    "and the scope's own body binds the name nowhere between that run and the call",
    "as it does where that binding stands after the other body's run",
    "the shapes in which a finding changes its name",
    # the designer's answers of 2026-12-25: the clause of the calling body's own binding (his letter (b)), said with
    # its two limits and not as closing every missed call of this kind (his clarification 2); that it narrows the
    # built-in alone; and the census, measured, with its figures (his word on Told A4)
    "where the body that makes the call declares the name `global` and itself binds it above the call, that binding "
    "answers, by the value it gives",
    "with `eval = eval`, `eval(s)` reports `eval`, the built-in being the value assigned",
    "The previous release reported nothing in any of these",
    "The clause does not close every missed call of this kind",
    "a binding above the call answers also where it is conditional",
    "although Python calls the built-in when `quiet` is false",
    "is another body, for which the built-in still answers",
    "The clause narrows the built-in alone",
    "38 findings in Python on both sides and 33 in R, none added, removed or changed",
    "16 calls of `yaml.load`",
    "the shapes in which the calling body itself binds the name above the call",
    # the look k10a1j and the lead's rulings on it: what runs in place inside the body, and the del that ends the
    # binding (k10a1j-3, -x1, -5); what the clause takes from the previous release, told whole: a finding that was
    # true, and a change of name (k10a1j-4); the limits and the costs that stand with the clause, the steps that are
    # not narrowed among them (k10a1j-1, -2, -x2, -7); and the census said as measured, no more (k10a1j-6)
    "What runs in place inside that body, a list, set or dict comprehension or a class body, reads the name at its "
    "place there",
    "a `del` of the name that is a statement of the body itself ends its binding, and the built-in answers again",
    "A finding of the previous release goes or changes its name through the clause in one shape only",
    "also where it was true",
    "with another dangerous call assigned the finding changes its name",
    "its limits and its costs stand with it",
    "a `del` that may or may not have run",
    "leaves a value the body held before it unknown, so nothing is reported, although Python calls the built-in "
    "where it ran",
    "where the body bound nothing of its own before it the built-in answers",
    # the look k10a1k: the precision CONFIG.md has on the conditional form (-11); the cost of the steps both ways
    # (-x2); what a statement binds (-1, -x1); the class body above the call (-2)
    "as long as no earlier call bound the name; the previous release reported nothing there either",
    "a call reported that Python does not make, or a dangerous call missed",
    "so it does not answer a read in a list, set or dict comprehension that is part of that statement's value",
    "the name of an `except` clause is bound where the clause's type expression ends",
    "A generator expression is read as another body also where its own statement consumes it, and that costs both "
    "ways against the previous release",
    "an assignment expression does not answer a read inside its own value, also where a comprehension holds both",
    "for a built-in name that is a finding the previous release does not give",
    "`[(eval := eval(s)) for s in xs]` at module level reports `eval`",
    "where another assignment expression of that name stands below the read in the same comprehension every one "
    "of them counts",
    "the same rule keeps two findings of the previous release lost",
    "counts likewise for a read in the comprehension's first iterable",
    "so a variable of the comprehension in it is taken for what that scope binds under the name",
    "is not left out as other assignments of `None` are",
    "inside a generator expression the finding of the previous release stays lost",
    "is no longer reported, although Python calls `os.system`",
    "is reported as `os.system`, although Python calls `json.loads`",
    "the built-in bound to its own name excepted: `eval = eval`, `if q: del eval`, `eval(s)` keeps its finding, as "
    "far as the value is spelled `eval` and not `builtins.eval`",
    "a `del` that is a statement of a `finally` block counts as one that always runs",
    "and the other way round a call is missed there (the body's `exec = print`, then such a class body with "
    "`exec = os.system`, then `exec(c)`, is not reported)",
    "also where that body is a class body that stands above the call and so always ran",
    "runs when it is called and is another body, for which the built-in still answers",
    "the calling body's own binding above the call is not asked there",
    "also where the calling body itself makes the import, above the call or below it",
    # the census of the head that holds the clause (the lead's census of 2026-12-25 12:36), with the commit and the
    # folder's name; and what came after it, said as such
    "It was measured again on 2026-12-25 with that clause in it, at commit `1b82102f0`",
    "the folder `census-1b82102f0-1225-1140` of the line's account",
    "the same figures on both sides, 38 findings in Python and 33 in R, none added, removed or changed, and the "
    "same 64 notes in the same 16 places",
    # ... and the census of the reader as it stands (the lead's whole run of 2026-12-25, 14:13 to 15:11, on
    # b61f92bc5: no line of the reader changed after that commit)
    "It was measured a third time on 2026-12-25 at commit `b61f92bc5`",
    "the folder `census-b61f92bc5-1225-1413` of the line's account",
    "once more the same figures: 38 findings in Python and 33 in R on both sides, none added, removed or changed, "
    "and the same 64 notes in the same 16 places",
    # ... and the FOURTH census (the main machine, 2026-12-25 from 19:12 to 19:18, by the lead's word), of the head
    # that held all four rows of the last stretch (64df16ff9). Two of the four were taken back after the look of
    # that day, so that reader is not the one that stands; the fifth census measured the one that does
    "It was measured a fourth time on 2026-12-25 at commit `64df16ff9`, whose reader held four further changes",
    "Two of those four were taken back afterwards",
    # ... and the FIFTH census, of the reader as it stands (the main machine's queue, 2026-12-25 from 23:26 to 23:31,
    # on a commit of tests whose reader is that of the reverted head and of every commit since)
    "It was measured a fifth time on 2026-12-25 at commit `52250f350`, whose reader is the reader as it stands",
    "the folder `census-52250f350-1225-2326` of the line's account",
    "the same figures a fifth time: 38 findings in Python and 33 in R on both sides, none added, removed or "
    "changed, and the same 64 notes in the same 16 places",
    "the folder `census-64df16ff9-1225-1912` of the line's account",
    "the same figures a fourth time: 38 findings in Python and 33 in R on both sides, none added, removed or "
    "changed, and the same 64 notes in the same 16 places",
    "So where the module's own body binds the name above the place that is read it answers",
    # the reference project that is this project's own copy is not named by its directory, which bears a former
    # name of the project (tests/test_project_name.py searches every tracked file for those names: the census
    # sentence named the directory, and the whole suite found it on 2026-12-25)
    "7 in this project's own copy among the reference projects, 8 in `lag-py`, 1 in `json`",
])
def test_the_changelog_says_what_starts_and_what_stops_for_a_name_another_body_binds(sentence):
    assert sentence in _python_entry()


def test_the_changelog_gives_the_number_of_inputs_of_the_table_as_it_stands():
    """The look k10a1h-9 and the sittings since: the entry speaks of the line's table as it stands, so its count
    of inputs is the table's own, held here and not written by hand twice"""
    assert f"The line's table of inputs ({len(OTHER_BODY)} inputs) says" in _python_entry()


@pytest.mark.parametrize("document, sentence", [
    # The lead's reading (c) of 2026-12-24, 12:25 (an import the scope's own body makes below the place answers) is
    # withdrawn (the look's k10a1g-1 and -2), and no sentence the look and its check call untrue stays
    ("CONFIG.md", "an import of the name that the scope's own body makes below that place answers"),
    ("docs/CHANGELOG.md", "nothing moves for such a name against the previous release"),
    ("docs/CHANGELOG.md", "which stops only for a name no other body binds"),
    ("docs/CHANGELOG.md", "stops in three more shapes"),
    ("docs/CHANGELOG.md", "keeps its finding there, as the name `os` is `os` either way"),
    ("docs/CHANGELOG.md", "(expected: three findings taken away, none added)"),
    # ... nor a sentence of reading (a) as the helper gave it, which stood for an afternoon until the designer's
    # reading (iii), nor his sentence on a name the scope does not bind as it stood before he amended it
    ("CONFIG.md", "is read as any name not yet bound is (the next paragraph), whatever the other bodies assign"),
    ("CONFIG.md", "the name names nothing: it is not the built-in of that name"),
    ("docs/CHANGELOG.md", "is read as any name not yet bound is, whatever the other bodies assign"),
    ("docs/CHANGELOG.md", "keeps its finding where a function binds `os` under `global`, as it does where none does"),
    # ... nor a sentence the look k10a1h calls untrue: two clauses of the known limitations as they stood before
    # the built-in rule (k10a1h-3), the reason given for the start of the built-in (k10a1h-x1), and the column
    # spoken of as still to come (k10a1h-9)
    ("CONFIG.md", "and are not reported; where a scope assigns a name and another body assigns it too"),
    ("CONFIG.md", "Every other name is read by its bindings alone"),
    ("docs/CHANGELOG.md", "as if they stood above it"),
    ("docs/CHANGELOG.md", "it is to say that no finding is added"),
    # ... nor a sentence the look k10a1i and its check call untrue or too wide: that the previous release reported
    # nothing in the shapes that start (k10a1i-3: his row 5 was reported, and two shapes change the name); that
    # Python calls something else where the calling body assigned the name (k10a1i-4: not for `eval = eval`); the
    # two clauses with "never" and "always" (k10a1i-5); the start announced for any call in a function (k10a1i-x1);
    # the other body's import as what Python calls wherever that body ran (k10a1i-x2)
    ("docs/CHANGELOG.md", "The previous release reported nothing in these shapes, and"),
    ("docs/CHANGELOG.md", "Python calls something else and the built-in is reported all the same"),
    ("docs/CHANGELOG.md", "the module's own below the call never has"),
    ("docs/CHANGELOG.md", "and for a call in a function that reads the module's name; so for"),
    ("docs/CHANGELOG.md", "is what Python calls where that body ran before the call;"),
    ("CONFIG.md", "and always does so where the body that makes the call assigned the name itself above the call"),
    ("CONFIG.md", "and the module's own body binds it nowhere above the call, although"),
    # ... nor a sentence that the designer's answer of 2026-12-25 made untrue: the built-in, or the call named
    # through getattr, reported where the body that makes the call assigned the name itself above the call; and the
    # census spoken of as still to come
    ("CONFIG.md", "and does so too where the body that makes the call assigned the name itself in a statement that "
                  "ran above the call"),
    ("CONFIG.md", "(`getattr = safe_get` under `global getattr` in a function, then"),
    ("docs/CHANGELOG.md", "or where the body that makes the call assigned the name itself above it in a statement "
                          "that ran"),
    ("docs/CHANGELOG.md", "(`getattr = safe_get` under `global getattr` in a function, then"),
    ("docs/CHANGELOG.md", "is to be measured on this head"),
    # ... nor a sentence the look k10a1j and the lead's rulings on it turned: the del said to give no finding; the
    # wrong reason for the example of `os = reload(os)`; "two limits" and "one shape", which were not all; and the
    # sentence that claimed more than the census saw
    ("CONFIG.md", "the same after `del exec` there, which gives the built-in back"),
    ("CONFIG.md", "(the `os = reload(os)` example above keeps its finding)"),
    ("CONFIG.md", "Two limits stand beside this clause"),
    ("docs/CHANGELOG.md", "It did report one shape that the clause takes away"),
    ("docs/CHANGELOG.md", "and two limits stand with it"),
    ("docs/CHANGELOG.md", "None of the shapes on which the line's table gains or loses a finding moves one in these "
                          "repositories"),
    # ... nor the ruling of the ninth sitting on the name of an except clause, which the tenth replaced by one rule
    ("CONFIG.md", "and the name of an `except ... as` clause leave the value unknown"),
    ("docs/CHANGELOG.md", "and the name of an `except ... as` clause leave the value unknown"),
    ("CONFIG.md", "Limits stand beside this clause"),
    # ... nor "never": the rule for what a statement binds holds for what runs in place, not for a generator
    # expression that its own statement consumes (the look k10a1l-1 and -x1)
    ("CONFIG.md", "so it never answers a read inside that statement"),
    ("docs/CHANGELOG.md", "so it does not answer a read inside that statement"),
    # ... nor what stood before row 22 was built: an assignment expression that answered inside its own value
    ("CONFIG.md", "An assignment expression answers from where it ends, also for a read inside its own value"),
    ("CONFIG.md", "`[(system := system(c)) for c in cs]` below that import is not reported"),
    ("CONFIG.md", "Three readings beside the rule for what a statement binds"),
    ("docs/CHANGELOG.md", "whose assignment expression answers inside its own value"),
    # ... nor the count of those readings as it stood before the new cost of row 22 was put among them
    ("CONFIG.md", "Three readings beside this rule"),
    # ... nor as it stood before the look of the reverted head, nor the reason that look showed to be too narrow
    ("CONFIG.md", "Four readings beside this rule"),
    ("CONFIG.md", "since one in a condition runs before the element"),
    # ... nor the sentences of row 23 as it was built and taken back on 2026-12-25 (a generator read at both times)
    ("CONFIG.md", "is read at both times"),
    ("CONFIG.md", "A star import below the generator is such an import"),
    ("CONFIG.md", "for a generator expression, at that end and where the generator stands"),
    ("docs/CHANGELOG.md", "is read at both times"),
    ("docs/CHANGELOG.md", "a scope around a generator expression at that end and where the generator stands"),
    # ... nor the sentences of row 24 as it was built and taken back on 2026-12-25 (the last of two values)
    ("CONFIG.md", "Of two assignments one after the other the last answers"),
    ("CONFIG.md", "reports `os.system`, and in the other order nothing"),
    ("docs/CHANGELOG.md", "Of two values assigned one after the other the last answers"),
    # ... nor what stood before row 27 was built: a del in a finally read as one that may not have run
    ("CONFIG.md", "is not reported, although the `finally` has always run when the next line is reached"),
    ("docs/CHANGELOG.md", "and a `del` in a `finally`, which always ran, is read like any other in a `try`"),
    # ... nor the sentence that stood until the reader as it stands was measured
    ("docs/CHANGELOG.md", "The reader as it stands has not been measured on those repositories by itself"),
    # ... nor the fourth census called the one of the reader as it stands: two of its four changes were taken back
    ("docs/CHANGELOG.md", "at commit `64df16ff9`, whose reader is the reader as it stands"),
    # ... nor the third census called the one of the reader as it stands: the last stretch changed the reader
    ("docs/CHANGELOG.md", "at commit `b61f92bc5`, whose reader is the reader as it stands"),
    # ... nor the sentence that stood between the second census and the third
    ("docs/CHANGELOG.md", "The rule for a `del` that may or may not have run was built after that measurement"),
    # ... nor the sentence that stood until the census of the head that holds the clause was taken
    ("docs/CHANGELOG.md", "No measurement on those repositories has read the clause of the calling body's own "
                          "binding yet"),
])
def test_no_sentence_of_a_reading_that_was_withdrawn_stays_in_the_documents(document, sentence):
    assert sentence not in (_section_11() if document == "CONFIG.md" else _python_entry())


def test_an_alias_of_a_name_another_body_assigns_too_is_not_followed():
    """A stated limit (CONFIG.md): the assignments other bodies make are judged where the name itself is read at a
    call, not while the value of an assignment is being read, so x = e gives x no value where another body assigns e
    too; the call through e itself is judged, and x = e is followed where no other body assigns e. The value another
    body assigns is read under the same limit: where it is such a name in turn, it gives no value"""
    code = "e = eval\ndef f():\n    global e\n    e = eval\nx = e\nx(s)\ne(s)\n"
    assert _found(code) == [(7, _dangerous("eval"))]
    assert _found("e = eval\ndef f():\n    pass\nx = e\nx(s)\ne(s)\n") == [(5, _dangerous("eval")),
                                                                              (6, _dangerous("eval"))]
    chained = ("a = eval\nb = eval\ndef f():\n    global a\n    a = b\ndef g():\n    global b\n    b = eval\n"
               "def h(s):\n    return a(s)\ndef k(s):\n    return b(s)\n")
    assert _found(chained) == [(12, _dangerous("eval"))]


@pytest.mark.parametrize("code, expected", [
    # the designer's condition 3 on (c): a del or a bare annotation last in a scope around the function
    ("e = eval\ndef f(s):\n    return e(s)\ndel e\n", []),  # a del leaves the name with no value
    ("e = eval\ndef f(s):\n    return e(s)\ne: object\n", [(3, _dangerous("eval"))]),  # module: binds nothing
    # in a function a bare annotation last changes nothing: the name is local and keeps the value assigned before
    ("def outer():\n    e = eval\n    def inner(s):\n        return e(s)\n    e: object\n    return inner\n",
     [(4, _dangerous("eval"))]),
    ("def outer():\n    e: object\n    def inner(s):\n        return e(s)\n    return inner\n", []),
])
def test_a_del_or_a_bare_annotation_at_the_end_of_a_scope_has_a_stated_answer(code, expected):
    assert _found(code) == expected


@pytest.mark.parametrize("words, code, kinds", [
    # every row of the one table is read by the reader as its kind ("assign" or "none" for an assignment; "import" or
    # "other" for another form): the reader reads the table, the table names what the reader does
    ("an assignment with `=`, a tuple or starred target included", "e, *x = 1, 2\n", {"assign"}),
    ("an annotated assignment with a value", "e: int = 1\n", {"assign"}),
    ("an augmented assignment such as `+=`", "e += 1\n", {"assign"}),
    ("an assignment expression `:=`", "(e := 1)\n", {"assign"}),
    ("an import", "import e\n", {"import"}),
    ("a `def`", "def e():\n    pass\n", {"other"}),
    ("a `class`", "class e:\n    pass\n", {"other"}),
    ("a loop target", "for e in x:\n    pass\n", {"other"}),
    ("a `with ... as` target", "with x as e:\n    pass\n", {"other"}),
    ("an `except ... as` name", "try:\n    pass\nexcept E as e:\n    pass\n", {"other"}),
    ("a `match` capture", "match x:\n    case e:\n        pass\n", {"other"}),
    ("a `del` target, which leaves the name with no value from there on", "del e\n", {"other"}),
])
def test_each_form_of_the_table_is_read_as_its_kind(words, code, kinds):
    import ast
    from headrace.checkers.dangerous_calls.python import BINDING_FORMS, _scope_placed
    assert words in [row[1] for row in BINDING_FORMS]
    kind = next(row[0] for row in BINDING_FORMS if row[1] == words)
    assert kinds <= ({"assign", "none"} if kind == "assignment" else {"import", "other"})
    assert {entry[1] for entry in _scope_placed(ast.parse(code))["e"]} == kinds


def test_a_parameter_is_read_as_another_form():
    import ast
    from headrace.checkers.dangerous_calls.python import _scope_placed
    function = ast.parse("def f(e):\n    pass\n").body[0]
    assert [entry[1] for entry in _scope_placed(function)["e"]] == ["other"]


def test_a_comprehension_s_own_target_is_read_as_another_form():
    """The fifth look's k10a1e-4: the row of the table has its case, for each of the four comprehensions"""
    import ast
    from headrace.checkers.dangerous_calls.python import BINDING_FORMS, _scope_placed
    assert "a comprehension's own target" in [row[1] for row in BINDING_FORMS if row[0] == "other"]
    for code in ("[e for e in x]\n", "{e for e in x}\n", "{e: 1 for e in x}\n", "(e for e in x)\n"):
        comprehension = ast.parse(code).body[0].value
        assert [entry[1] for entry in _scope_placed(comprehension)["e"]] == ["other"], code


@pytest.mark.skipif(sys.version_info < (3, 12), reason="the type statement is read from 3.12 on")
def test_a_type_alias_is_read_as_another_form():
    """The fifth look's k10a1e-4: the row of the table has its case; after the alias the name names nothing"""
    import ast
    from headrace.checkers.dangerous_calls.python import BINDING_FORMS, _scope_placed
    assert "a `type` alias" in [row[1] for row in BINDING_FORMS if row[0] == "other"]
    assert [entry[1] for entry in _scope_placed(ast.parse("type e = int\n"))["e"]] == ["other"]
    assert _found("e = eval\ntype e = int\ne(s)\n") == []


@pytest.mark.parametrize("loader", ["yaml.FullLoader", "yaml.CFullLoader"])
def test_a_full_loader_passes_with_a_note_in_the_result(tmp_path, loader):
    """The designer's note on Ruled 11: FullLoader and CFullLoader pass, and the silence is closed where the
    call is read: a note in skipped_checks and its record in skips"""
    code = f"import yaml\nyaml.load(s, Loader={loader})\n"
    assert _found(code) == []
    result = Headrace(str(_project(tmp_path, code)), language="python").check_file("a.py")
    assert [(record.rule, record.at) for record in result.skips] == [(FULL_RULE, 2)]
    words = FULL.replace("FullLoader", loader.split(".")[1], 1)
    assert any(note.startswith(f"a.py: {words}") for note in result.skipped_checks), result.skipped_checks


def test_a_safe_loader_passes_with_no_note(tmp_path):
    code = "import yaml\nyaml.load(s, Loader=yaml.SafeLoader)\nyaml.safe_load(s)\nyaml.safe_load_all(s)\n"
    result = Headrace(str(_project(tmp_path, code)), language="python").check_file("a.py")
    assert result.skips == []


# ---------- yaml.full_load: the load with the full loader, written another way ----------
# The lead's ruling of 2026-12-24 on the fifth look's k10a1e-6, by the designer's note on Ruled 11
# ("Close the silence at the point of reading"): yaml.full_load(s) is yaml.load(s, FullLoader) and yaml.full_load_all(s)
# is yaml.load_all(s, FullLoader) (read in PyYAML 6.0.3, yaml/__init__.py), so the two spellings of one load give one
# answer: no finding, and the note of the full loader with the call's own name

@pytest.mark.parametrize("code, call", [
    ("import yaml\nyaml.full_load(s)\n", "yaml.full_load"),
    ("import yaml\nyaml.full_load_all(s)\n", "yaml.full_load_all"),
    ("from yaml import full_load as read\nread(s)\n", "yaml.full_load"),  # through a binding: named as it is bound
    ("import yaml\nread = yaml.full_load_all\nread(s)\n", "yaml.full_load_all"),
])
def test_full_load_passes_with_the_note_of_the_full_loader(tmp_path, code, call):
    line = code.count("\n")  # the call stands on the last line
    assert _found(code) == []
    result = Headrace(str(_project(tmp_path, code)), language="python").check_file("a.py")
    assert [(record.cause, record.rule, record.file, record.at, record.checks) for record in result.skips] == [
        ("step_not_run", FULL_RULE, "a.py", line, ("pattern",))]
    assert result.skipped_checks.count(_full_note(call, line)) == 1, result.skipped_checks


def test_the_two_spellings_of_a_load_with_the_full_loader_give_one_answer(tmp_path):
    code = "import yaml\nyaml.load(s, Loader=yaml.FullLoader)\nyaml.full_load(s)\n"
    result = Headrace(str(_project(tmp_path, code)), language="python").check_file("a.py")
    assert [v for v in result.violations if v.type == "pattern"] == []
    said = sorted((record.at, record.rule, record.words) for record in result.skips)
    assert [(at, rule) for at, rule, _words in said] == [(2, FULL_RULE), (3, FULL_RULE)]
    assert said[1][2] == said[0][2].replace("yaml.load at line 2", "yaml.full_load at line 3")


def test_config_and_the_changelog_name_full_load_beside_the_full_loaders():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    config = (root / "CONFIG.md").read_text(encoding="utf-8")
    start = config.index("\n## 11. ")
    assert ("with them `yaml.full_load` and `yaml.full_load_all`, which load with `FullLoader`"
            in config[start:config.index("\n## 12. ", start)])
    assert "`yaml.full_load` and `yaml.full_load_all`, which are those loads with `FullLoader` written another way" \
        in _python_entry()


# ---------- the list of Headrace.skipped_checks gives the two notes of a step not run ----------
# Since the list is the check's own (the designer's answer I2 (a) of 2026-12-25) it gives both notes of this file
# where a check of the same code gives them. The table of the lines of skipped_checks holds one input of each and
# holds the list equal to the check, whole (tests/_lines_of_skipped_checks.py, the row of a cut the forbidden patterns
# check met: the place that hands the notes on is named there); here the list itself is asked, and the documents that
# describe the notes

LISTED = [
    ("import yaml\nyaml.full_load(s)\n", _full_note("yaml.full_load", 2)),
    ("import yaml\nyaml.load(s, Loader=yaml.CFullLoader)\n",
     _full_note("yaml.load", 2).replace("FullLoader", "CFullLoader", 1)),
    ("import yaml\ndef read(s, loader):\n    return yaml.load(s, Loader=loader)\n", _not_judged(3)),
]


@pytest.mark.parametrize("code, note", LISTED)
def test_the_list_gives_the_note_of_a_step_not_run_as_the_check_does(tmp_path, code, note):
    checked = Headrace(str(_project(tmp_path / "check", code)), language="python").check_file("a.py")
    assert checked.skipped_checks.count(note) == 1, checked.skipped_checks
    listed = Headrace(str(_project(tmp_path / "list", code)), language="python").skipped_checks("a.py", code)
    assert [str(line) for line in listed] == [str(line) for line in checked.skipped_checks]


@pytest.mark.parametrize("ignored, times", [("yaml.full_load", 0), ("yaml.safe_load", 1)])
def test_the_list_gives_no_note_of_a_step_not_run_where_ignore_names_leaves_it_out(tmp_path, ignored, times):
    """The note is left out by the item that matches its call, and by nothing else of these rules: with an item that
    matches another call, the same rules give it (so the first case is not green because the rules were not read)"""
    rules = PRESET.replace("dangerous_calls: true\n", f"dangerous_calls: true\n  ignore_names: [{ignored}]\n")
    code, note = LISTED[0]
    listed = Headrace(str(_project(tmp_path, code, rules)), language="python").skipped_checks("a.py", code)
    assert [str(line) for line in listed].count(note) == times, listed


def test_config_and_the_changelog_say_that_the_list_gives_both_notes():
    from pathlib import Path
    config = (Path(__file__).resolve().parents[1] / "CONFIG.md").read_text(encoding="utf-8")
    start = config.index("\n## 11. ")
    assert ("`Headrace.skipped_checks` of the Python API gives this note and the note of a Loader the check cannot "
            "name where a check of the same code gives them: that list is the check's own"
            in config[start:config.index("\n## 12. ", start)])
    assert ("`Headrace.skipped_checks()` gives both notes, the one of a Loader the check cannot name and the one of a "
            "full loader, where a check of the same code gives them (that list is the check's own, as the entry on it "
            "says)" in _python_entry())


def test_docs_api_lists_both_notes_among_the_skipped_checks_sentences_and_says_the_list_is_not_whole():
    """docs/API.md's list "The sentences are:" of skipped_checks holds the two notes in the program's words, with the
    call, the line and the loader as placeholders; and its opening says that the list is not every line, and where every
    place that hands a line on is named"""
    from pathlib import Path
    text = (Path(__file__).resolve().parents[1] / "docs" / "API.md").read_text(encoding="utf-8")
    start = text.index("The sentences are:")
    items = [line[2:] for line in text[start:text.index("\n\n", start + len("The sentences are:\n\n"))].splitlines()
             if line.startswith("- ")]
    not_judged = _not_judged("<line>", "<call>").removeprefix("a.py: ")
    full = _full_note("<call>", "<line>").removeprefix("a.py: ").replace("is FullLoader", "is <loader>", 1)
    for said, rule in ((not_judged, NOT_JUDGED_RULE), (full, FULL_RULE)):
        [item] = [item for item in items if item.startswith(f"`{said}`")]
        assert f"rule `{rule}`" in item and "`step_not_run`" in item and "section 11 of CONFIG.md" in item, item
    opening = text[text.rindex("\n", 0, start) + 1:start]
    assert ("The list below is not every line: a record of `skips` has its line among `skipped_checks` too, and not "
            "every such line is written out here; `tests/_lines_of_skipped_checks.py` names each place of the program "
            "found to hand a line on, with a measured input or the reason it has none "
            "(`tests/test_lines_of_skipped_checks.py` finds the places, and says what escapes it)." in opening), opening


@pytest.mark.parametrize("ignored", ["yaml.full_load", "full_load"])
def test_ignore_names_for_full_load_leaves_out_its_note(tmp_path, ignored):
    rules = PRESET.replace("dangerous_calls: true\n", f"dangerous_calls: true\n  ignore_names: [{ignored}]\n")
    result = Headrace(str(_project(tmp_path, "import yaml\nyaml.full_load(s)\n", rules)),
                      language="python").check_file("a.py")
    assert result.skips == [] and [v for v in result.violations if v.type == "pattern"] == []
