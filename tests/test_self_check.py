"""Headrace on its own repository: `headrace check . --no-baseline` with the repository's rules file, which holds when it
has no error and passes as any project's check passes (_self_check_holds), and whose findings, but those of the three
size limits and of their early signals, are compared per file with the pin table in tests/_self_check_pins.py.

The check runs on a copy of the tracked files, so that untracked local files do not decide the result, the check's
cache is not written into the working tree, and the runs of a test matrix that share one tree do not meet. A finding
of the three size limits of the repository's own code (a count over the limit of a file, a function or a class, an
info within the range above the limit or a warning beyond it) or of their early signals (their info notes) costs its
file points and fails nothing by itself (the designer, through the user on 2026-12-12: the three sizes are advisory
values, and going over one lowers the health of the code; "not held back, it only costs points"), so it is neither
pinned nor compared. The size check's two other findings, the nesting depth of a function and the note of a container
function, are compared (the lead's ruling of 2026-12-15). Any other finding that is not in the table fails, and so
does a pinned finding that went away, so the table is the true state of the repository and can only shrink: a change
that removes findings deletes their lines from the table first (the test is red) and is done when the test is green
again. Findings are compared without their line numbers, which move as the code is edited."""
import ast
import collections
import json
import math
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

import _self_check_ceiling as ceiling
from _size_limits import end, limit, over
from _self_check_pins import FINDINGS
from conftest import MODE_ENV, TOOL_ENV_VARS, _matrix_mode
from headrace.rule_ui import RuleUI

ROOT = Path(__file__).resolve().parent.parent


def _tracked_files():
    try:
        out = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z", "--cached"], capture_output=True,
                             check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("not a git working tree; skipping the self-check")
    return sorted(rel for rel in set(out.decode("utf-8").split("\0")) if rel and (ROOT / rel).is_file())


def _headrace(copy: Path, *args: str):
    # The environment of every test (conftest._isolated): the tool's variables cleared, the matrix's parse isolation set
    env = {name: value for name, value in os.environ.items() if name not in TOOL_ENV_VARS}
    if _matrix_mode() is not None:
        env[MODE_ENV] = _matrix_mode()
    # The code that checks is the working tree's, installed or not (the matrix's environments do not install it)
    env["PYTHONPATH"] = str(ROOT / "src") + os.pathsep + env.get("PYTHONPATH", "")
    done = subprocess.run([sys.executable, "-m", "headrace.cli", *args], cwd=copy, env=env, capture_output=True,
                          text=True, encoding="utf-8", timeout=600)
    return done.returncode, done.stdout, done.stderr


@pytest.fixture(scope="module")
def copy(tmp_path_factory):
    root = tmp_path_factory.mktemp("self") / "headrace"
    for rel in _tracked_files():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / rel, target)
    return root


@pytest.fixture(scope="module")
def result(copy):
    code, out, err = _headrace(copy, "check", ".", "--no-baseline", "--format", "json")
    assert code in (0, 1), err
    return code, json.loads(out)


def test_the_rules_check_accepts_the_rules_file(copy):
    code, out, err = _headrace(copy, "rules", "check", "--format", "json")
    assert code == 0, err
    # the version first (A12); the last lines are the recorded exceptions to the size limits (`overrides`)
    # without the tree-sitter extra one more info names the checks not made without it (class-methods-check, NS4)
    from headrace import tree_sitter_parser
    extra = 0 if tree_sitter_parser.get_tree_sitter_parser().is_available() else 1
    # and one info per language of the seven the tree declares or detects whose methods per class is off (the
    # designer's 11f), in the words of the result's note: the five the repository's own tree gives (the look's L2)
    off = [f"methods per class: off by default for {title} (set size.max_class_methods)"
           for title in ("C#", "Swift", "C++", "PHP", "Kotlin")]
    assert [entry["message"] for entry in json.loads(out) if entry["message"].startswith(
        "methods per class: off by default")] == off, out
    # the version, the rules file, the enforcement layer, the one recorded exception and the line of Python's rules
    # (its early signal, the lead's answer of 2026-12-12 on design A)
    # and the one warning: the exemption of every file from the test-file check, which is meant (its reason above), as
    # rules check names what it covers (design K1, line C; the designer's answer 5 (a) of 2026-12-19)
    covering = [entry for entry in json.loads(out) if entry["level"] == "warning"]
    assert len(covering) == 1 and covering[0]["file"] == ".headrace/rules.yaml", out
    assert re.fullmatch(r"exemption '\*\*' covers every scanned file \(\d+ files\): the checks it names \(test_presence\) "
                        r"run for no file", covering[0]["message"]), out
    assert [entry["level"] for entry in json.loads(out) if entry not in covering] == ["info"] * (5 + extra + 5), out
    assert {"level": "info", "file": None, "message": "family python: rules from .headrace/rules.yaml: "
            "languages.python; the view: rules check --families"} in json.loads(out)
    assert {"level": "info", "message": "rules file: .headrace/rules.yaml", "file": None} in json.loads(out)
    assert {"level": "info", "file": ".headrace/rules.yaml", "message": "overrides 'scripts/baseline_rerun.py' sets "
            "size: max_file_lines, max_function_lines"} in json.loads(out)
    # the exceptions of lookup_grid.py, rule_ui.py and guard.py are withdrawn: within Python's limits (the lead's
    # ruling 7 of design A, 2026-12-12)
    for withdrawn in ("tests/conformance/lookup_grid.py", "src/headrace/rule_ui.py", "src/headrace/guard.py"):
        assert [entry for entry in json.loads(out) if f"'{withdrawn}'" in entry["message"]] == [], out
    # the exception of tests/test_self_no_size_ledger.py is withdrawn (the designer's answer 9 of 2026-12-08: the
    # file is within the limit), so the rules file sets no size limit of its own
    assert [entry for entry in json.loads(out)
            if "'tests/test_self_no_size_ledger.py'" in entry["message"]] == [], out
    # and the exception of tests/test_self_compliance_docs.py (the designer's answer 2 of 2026-12-08: the module names
    # it checks are derived from the documents, not listed, and the file is within the limit)
    assert [entry for entry in json.loads(out)
            if "'tests/test_self_compliance_docs.py'" in entry["message"]] == [], out


def _exempt() -> str:
    """The note of the one check the rules file switches off for the repository's own code, the test-file check, with
    the reason the file gives (its one entry of `exemptions`, which tests/test_self_rules.py holds)"""
    import yaml
    entries = yaml.safe_load((ROOT / ".headrace" / "rules.yaml").read_text(encoding="utf-8")).get("exemptions") or []
    assert len(entries) == 1, "the rules file records one exemption, the test-file check's, with its reason"
    return f"test_presence (file exempt from this check: {' '.join(entries[0]['reason'].split())})"


def test_the_self_check_reads_the_rules_file_and_skips_the_test_file_check_alone_and_says_so_for_each_file(result):
    code, data = result
    assert data["thresholds"]["source"] == ".headrace/rules.yaml"
    exempt = _exempt()
    notes = {entry["file"]: [note for note in entry["skipped_checks"] if not _PYTHON_KINDS.fullmatch(note)]
             for entry in data["files"]}
    # A file the check reads names the test-file check as not run, with the reason, and no other check; a file the
    # scope leaves out (the example projects) is listed and counted as not checked (scope-empty)
    assert {file: found for file, found in notes.items()
            if found != ([OUTSIDE] if _example_project(file) else [exempt])} == {}
    assert [note for note in data["skipped_checks"] if not _PYTHON_KINDS.fullmatch(note)] in (
        [exempt], [OUTSIDE, exempt])
    assert (code == 0) == data["go_ahead"]


OUTSIDE = "file outside scope"
# The note of the lambdas outside every def that Headrace's own Python holds (queue row KN-1): a kind of function the
# check does not measure, named, not a check skipped
_PYTHON_KINDS = re.compile(r"function length for Python \((?:lambdas at module level|lambdas in class bodies)"
                           r"(?: and lambdas in class bodies)? are not measured(?: in \d+ files?)?\)")


def in_scope(rel: str) -> bool:
    import yaml
    from headrace.checkers.base import path_in_scope
    return path_in_scope(yaml.safe_load((ROOT / ".headrace" / "rules.yaml").read_text(encoding="utf-8"))["scope"], rel)


def _example_project(rel: str) -> bool:
    """A file of an example project, examples/<template>/: a project of its own with its own rules files, which the
    scope of .headrace/rules.yaml leaves out of the self-check and tests/test_examples.py checks under its own rules"""
    parts = rel.split("/")
    return len(parts) > 2 and parts[0] == "examples" and parts[1] in {template.name for template in RuleUI.TEMPLATES}


def test_the_self_check_checks_every_tracked_source_file(result):
    """No tracked file is left out of the self-check: a tracked file named in .gitignore would be skipped by Headrace,
    and with its pins deleted both gates would be green, which works exactly like an exemption. The one exception is
    the example projects (_example_project), which have rules of their own."""
    _, data = result
    tracked = [rel for rel in _tracked_files() if rel.endswith(".py") and not _example_project(rel)]
    checked = [entry["file"] for entry in data["files"] if entry["risk_level"] != "not_checked"]
    assert sorted(checked) == tracked
    assert data["files_checked"] == len(tracked)
    outside = [entry["file"] for entry in data["files"] if entry["risk_level"] == "not_checked"]
    assert all(_example_project(rel) and not in_scope(rel) for rel in outside), outside
    assert data["files_not_checked"] == {"total": len(outside), "by_kind": {"outside the scope": len(outside)} if outside
                                         else {}}, data["files_not_checked"]
    assert data["unread_sources"]["total"] == 0, data["unread_sources"]


def test_no_tracked_file_is_ignored():
    _tracked_files()  # skips outside a git working tree
    ignored = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-ci", "--exclude-standard"], capture_output=True,
                             text=True, encoding="utf-8", check=True).stdout.split("\n")
    assert [rel for rel in ignored if rel] == []


def _table() -> dict:
    """The pinned findings per file, as sorted lists of (type, severity, message)"""
    table = collections.defaultdict(list)
    for file, kind, severity, message in FINDINGS:
        table[file].append((kind, severity, message))
    return {file: sorted(findings) for file, findings in table.items()}


# Left out of the comparison: the findings of the three size limits, lines per file, lines per function and methods per
# class (a count over a limit: an info within the range above it, a warning beyond it), and of their early signals
# (the info notes of the soft thresholds), the designer's three sizes: a count over a limit costs its file points and
# fails nothing by itself (the designer, through the user on 2026-12-12), and the early signal is a signal to look at a
# file and not a debt of the file (his answer 3 of 2026-12-05), so neither is pinned nor counted; how many files carry
# one is read from a run of `headrace check .`, not held by a test. They are told apart by the rule that makes them
# (rule_id), whose keys are asked of the product (config_keys). The size check gives two findings more, with keys of
# their own: the nesting depth of a function (size.max_nesting) and the note of a container function (its level is
# size.container_severity); both are compared like any other finding (the lead's ruling of 2026-12-15 on the look at
# defrag/e, L1), so a new one fails the self-check (the pin table's ceiling gives size no count). A container's note is
# made under the function limit's rule id, and no field of a finding tells it apart: the form its message begins with,
# asked of the product (_container_note), does.
def _left_out_rules() -> frozenset:
    """The rule ids of the three size limits and of their soft thresholds, from the product's table of keys"""
    from headrace.config_keys import SIZE_KEYS, SIZE_SOFT_KEYS
    return frozenset(f"size.{key}" for key in (*SIZE_KEYS, *(soft for soft, _ in SIZE_SOFT_KEYS)))


def _container_form() -> str:
    """The words a container function's note begins with, up to the function's name (_container_note)"""
    return _container_note().message.split("'outer'")[0]


def _left_out(violation) -> bool:
    """Whether the comparison leaves violation out: a finding of the three size limits or of their early signals"""
    return (violation["type"] == "size" and violation.get("rule_id") in _left_out_rules()
            and not violation["message"].startswith(_container_form()))


def _compared(violations) -> list:
    """The violations the pin table is compared with: all but the findings of the three size limits and of their early
    signals"""
    return [violation for violation in violations if not _left_out(violation)]


def _pin_differences(violations) -> dict:
    """Per file, the compared findings (_compared) that the pin table does not hold and the pinned ones that went away;
    empty when the findings are the pinned ones"""
    found = collections.defaultdict(list)
    for violation in _compared(violations):
        found[violation["file"]].append((violation["type"], violation["severity"], violation["message"]))
    found = {file: sorted(findings) for file, findings in found.items()}
    pinned = _table()
    differences = {}
    for file in sorted(set(found) | set(pinned)):
        new = collections.Counter(found.get(file, [])) - collections.Counter(pinned.get(file, []))
        gone = collections.Counter(pinned.get(file, [])) - collections.Counter(found.get(file, []))
        if new or gone:
            differences[file] = {"not pinned": sorted(new.elements()), "pinned but gone": sorted(gone.elements())}
    return differences


def test_the_findings_of_each_file_are_the_pinned_ones(result):
    _, data = result
    differences = _pin_differences(data["violations"])
    assert differences == {}, json.dumps(differences, indent=1)


def _self_check_holds(data) -> list:
    """What keeps the repository's check of itself from holding, empty when it holds: every finding of level error, and,
    when the check does not pass as the product defines passing (go_ahead: every file without an error and with a risk
    score below the pass threshold), each file that does not pass with its risk score, or the check's own score when no
    file is named. The one place the repository decides it; the product decides what a finding costs. A finding of
    the three size limits (within the range above a limit or beyond it) costs its file points and fails nothing by
    itself
    (the designer's quality policy, A4 section 1: a warning counts toward the risk score and does not block alone;
    through the user on 2026-12-12: "not held back, it only costs points")"""
    errors = [(violation["file"], violation["type"], violation["message"]) for violation in data["violations"]
              if violation["severity"] == "error"]
    if data["go_ahead"]:
        return errors
    failing = [(entry["file"], "does not pass", entry["risk_score"]) for entry in data["files"] if not entry["go_ahead"]]
    return errors + (failing or [(data["file"], "does not pass", data["risk_score"])])


def test_the_self_check_holds(result):
    _, data = result
    assert _self_check_holds(data) == []


def _own_rules_result(tmp_path, files: dict) -> dict:
    """The JSON result of `headrace check . --no-baseline` on a copy of the repository's rules file and the given files
    (project-relative path: text) of a made-up tree"""
    if not (tmp_path / ".headrace" / "rules.yaml").exists():
        (tmp_path / ".headrace").mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / ".headrace" / "rules.yaml", tmp_path / ".headrace" / "rules.yaml")
    for rel, text in files.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text, encoding="utf-8")
    code, out, err = _headrace(tmp_path, "check", ".", "--no-baseline", "--format", "json")
    assert code in (0, 1), err
    data = json.loads(out)
    assert (code == 0) == data["go_ahead"], (code, data["go_ahead"])
    return data


def _own_rules_check(tmp_path, lines: int) -> list:
    """The size findings of `headrace check . --no-baseline` on a copy of the repository's rules file and one file of
    the package of the given number of lines"""
    data = _own_rules_result(tmp_path, {MODULE: "x = 1\n" * lines})
    return [violation for violation in data["violations"] if violation["type"] == "size"]


MODULE = "src/headrace/module.py"  # a module of the package that no entry of `overrides` names
KEYS = {"file": "max_file_lines", "function": "max_function_lines", "class": "max_class_methods"}


def _limits(tmp_path) -> dict:
    """The size limits and the range the product resolves for MODULE under the repository's own rules, asked of the
    product (the thresholds of a check of that one file), not written here"""
    (tmp_path / ".headrace").mkdir(parents=True)
    shutil.copy2(ROOT / ".headrace" / "rules.yaml", tmp_path / ".headrace" / "rules.yaml")
    (tmp_path / MODULE).parent.mkdir(parents=True)
    (tmp_path / MODULE).write_text("x = 1\n", encoding="utf-8")
    code, out, err = _headrace(tmp_path, "check", MODULE, "--no-baseline", "--format", "json")
    assert code == 0, err
    return json.loads(out)["thresholds"]


def _count(kind: str, limits: dict, where: str) -> int:
    """A count of kind above its limit: one past the limit and the end of the range above it (both within the range,
    an info), or one past the end of the range (beyond it, a warning); the range is the product's (range_end)"""
    from headrace.config_keys import range_end
    limit = limits[KEYS[kind]]
    return {"past the limit": limit + 1, "at the end of the range": range_end(limit, limits["range_percent"]),
            "past the range": range_end(limit, limits["range_percent"]) + 1}[where]


def _sized(kind: str, count: int, name: str = "f") -> str:
    """A text of the given count of kind: a file of that many lines, a function of that many lines, a class of that
    many methods"""
    if kind == "file":
        return "x = 1\n" * count
    if kind == "function":
        return f"def {name}():\n" + "    x = 1\n" * (count - 1)
    return "class C:\n" + "".join(f"    def m{index}(self):\n        pass\n" for index in range(count))


LEVEL = {"past the limit": "info", "at the end of the range": "info", "past the range": "warning"}


@pytest.mark.parametrize("where", list(LEVEL))
@pytest.mark.parametrize("kind", list(KEYS))
def test_under_the_own_rules_a_size_finding_alone_leaves_the_self_check_holding(tmp_path, kind, where):
    """A finding of a size limit of the repository's own code, an info within the range above its limit or a warning
    beyond it, costs its file points and fails nothing by itself, and the comparison with the pin table leaves it out
    (the designer, through the user on 2026-12-12: the sizes are advisory values; going over one lowers the health of
    the code, it does not fail)"""
    data = _own_rules_result(tmp_path, {MODULE: _sized(kind, _count(kind, _limits(tmp_path / "limits"), where))})
    assert [(violation["type"], violation["severity"], violation["rule_id"]) for violation in data["violations"]] == [
        ("size", LEVEL[where], f"size.{KEYS[kind]}")]
    assert data["go_ahead"] is True
    assert _self_check_holds(data) == []
    assert _pin_differences(data["violations"]) == {}


def test_under_the_own_rules_an_error_fails_the_self_check(tmp_path):
    """The counterpart: an error-level finding (here an import that the layers of the rules file forbid) fails"""
    data = _own_rules_result(tmp_path, {"src/headrace/cli.py": "x = 1\n",
                                        "src/headrace/checkers/base.py": "import headrace.cli\n"})
    errors = [violation for violation in data["violations"] if violation["severity"] == "error"]
    assert [(violation["file"], violation["type"]) for violation in errors] == [
        ("src/headrace/checkers/base.py", "dependency")]
    assert ("src/headrace/checkers/base.py", "dependency", errors[0]["message"]) in _self_check_holds(data)


@pytest.mark.parametrize("where", ["past the limit", "past the range"])
def test_under_the_own_rules_a_file_the_product_fails_by_its_size_findings_fails_the_self_check(tmp_path, where):
    """Size findings count toward the risk score as the product counts them, within the range and beyond it: a file
    with as many functions over the limit as reach the pass threshold does not pass, and the self-check does not hold.
    The points of one finding and the threshold are read from the product"""
    from headrace.config import ConfigManager
    limits = _limits(tmp_path / "limits")
    count = _count("function", limits, where)
    one = _own_rules_result(tmp_path / "one", {MODULE: _sized("function", count)})
    [points] = [entry["score_points"]["size"] for entry in one["files"] if entry["file"] == MODULE]
    threshold = ConfigManager(tmp_path / "one").get_go_ahead_threshold()
    functions = math.ceil(threshold / points)
    data = _own_rules_result(tmp_path / "many", {MODULE: "\n".join(_sized("function", count, f"f{index}")
                                                                   for index in range(functions))})
    [entry] = [entry for entry in data["files"] if entry["file"] == MODULE]
    assert entry["risk_score"] >= threshold and entry["go_ahead"] is False and data["go_ahead"] is False
    # the size findings at the level of where, and no error (the copies of one body are duplicate-body notes at 0 points)
    assert {violation["severity"] for violation in data["violations"] if violation["type"] == "size"} == {LEVEL[where]}
    assert [violation for violation in data["violations"] if violation["severity"] == "error"] == []
    assert _self_check_holds(data) != []


def test_the_real_self_check_asserts_through_the_predicate_alone():
    """The one place the repository decides whether its own check holds is _self_check_holds: the test of the real run
    is exactly the result unpacked and one comparison of the predicate's answer on it with no finding (the look at
    repair/rg2 of 2026-12-12: a guard that allowed any assertion calling the predicate let the result pass with its
    verdict forced)"""
    tree = ast.parse(Path(__file__).read_text(encoding="utf-8"))
    [function] = [node for node in tree.body
                  if isinstance(node, ast.FunctionDef) and node.name == "test_the_self_check_holds"]
    assert [ast.dump(node) for node in function.body] == [
        ast.dump(node) for node in ast.parse("_, data = result\nassert _self_check_holds(data) == []").body]
    assert [argument.arg for argument in function.args.args] == ["result"]


# The repository's early signal and Python's file limit, read from the rules file and asked of the product (design A)
_SIGNAL_LINES = yaml.safe_load((ROOT / ".headrace" / "rules.yaml").read_text(encoding="utf-8"))["languages"]["python"][
    "size"]["warn_file_lines"]
_LIMIT = limit("python")


@pytest.mark.parametrize("lines", [_SIGNAL_LINES + 1, _LIMIT])
def test_under_the_own_rules_a_file_above_the_signal_gets_the_signal_alone_and_the_comparison_leaves_it_out(tmp_path,
                                                                                                         lines):
    found = _own_rules_check(tmp_path, lines)
    assert [(violation["severity"], violation["rule_id"], violation["message"]) for violation in found] == [
        ("info", "size.warn_file_lines", f"file exceeds {_SIGNAL_LINES} lines ({lines} lines); the limit is {_LIMIT}")]
    assert _compared(found) == []


@pytest.mark.parametrize("lines, severity", [(_LIMIT + 1, "info"), (end("python"), "info"), (over("python"), "warning")])
def test_under_the_own_rules_the_comparison_leaves_a_file_above_the_limit_out(tmp_path, lines, severity):
    """Within the range above the limit an info, beyond it a warning: the comparison with the pin table leaves both out,
    as it leaves out the early signal; a finding of a size limit costs its file points and is neither pinned nor
    compared"""
    found = _own_rules_check(tmp_path, lines)
    assert [(violation["severity"], violation["rule_id"]) for violation in found] == [(severity, "size.max_file_lines")]
    assert _compared(found) == []


def test_under_the_own_rules_a_warning_that_is_not_of_size_still_fails_the_self_check(tmp_path):
    """What the self-check held beyond the sizes (its "no error and no warning"): a warning of any other kind fails it.
    The product passes such a file (a warning alone fails nothing), so the predicate holds; the comparison with the
    pin table keeps the warning and names it as not pinned, and the pin table can hold none
    (test_no_warning_or_error_can_be_pinned)"""
    data = _own_rules_result(tmp_path, {MODULE: "class lower_case:\n    pass\n"})
    found = [violation for violation in data["violations"] if violation["type"] != "size"]
    assert [(violation["type"], violation["severity"], violation["file"]) for violation in found] == [
        ("naming", "warning", MODULE)]
    assert _compared(data["violations"]) == found
    assert _self_check_holds(data) == []
    assert _pin_differences(data["violations"]) == {
        MODULE: {"not pinned": [("naming", "warning", found[0]["message"])], "pinned but gone": []}}


def test_under_the_own_rules_findings_that_are_not_of_size_are_compared_at_every_level(tmp_path):
    """A non-size info (a duplicate body, 0 points) and a non-size warning of a type other than naming (a duplicate
    name) leave the product passing and the predicate holding; the comparison keeps both and names them as not pinned
    (the look at defrag/e, M1)"""
    body = "".join(f"    value_{index} = compute({index}, {index} + 1, 'text')\n" for index in range(10))
    data = _own_rules_result(tmp_path, {"src/headrace/alpha.py": "def shared(x):\n    return x\n\n\ndef long_one():\n" + body,
                                        "src/headrace/beta.py": "def shared(y):\n    return y\n\n\ndef long_two():\n" + body})
    kinds = sorted((violation["file"], violation["type"], violation["severity"]) for violation in data["violations"])
    assert kinds == [("src/headrace/alpha.py", "duplicate_content", "info"), ("src/headrace/alpha.py", "duplication", "warning"),
                     ("src/headrace/beta.py", "duplicate_content", "info"), ("src/headrace/beta.py", "duplication", "warning")]
    assert _compared(data["violations"]) == data["violations"]
    assert _self_check_holds(data) == []
    differences = _pin_differences(data["violations"])
    assert {file: sorted((kind, severity) for kind, severity, _ in found["not pinned"])
            for file, found in differences.items()} == {
        file: [("duplicate_content", "info"), ("duplication", "warning")] for file in ("src/headrace/alpha.py",
                                                                                      "src/headrace/beta.py")}


def test_the_comparison_leaves_out_the_three_size_limits_and_their_signals_alone_at_every_level():
    """Every type of finding the product has (core_findings.KINDS), at each level, is compared, and of the size check's
    findings only those of the three limits and of their early signals are left out (the lead's ruling of 2026-12-15
    on the look at defrag/e, L1): the rule ids of the limits and of the soft thresholds, asked of the product
    (config_keys); a nesting-depth finding (size.max_nesting) and a container function's note are compared"""
    from headrace.config_keys import SIZE_KEYS, SIZE_OPTIONAL_KEYS, SIZE_SOFT_KEYS
    from headrace.core_findings import KINDS
    others = [{"type": kind.name, "severity": severity, "file": MODULE, "message": "m", "rule_id": f"{kind.name}.x"}
              for kind in KINDS if kind.name != "size" for severity in ("error", "warning", "info")]
    advisory = [{"type": "size", "severity": severity, "file": MODULE, "message": "m", "rule_id": f"size.{key}"}
                for key in (*SIZE_KEYS, *(soft for soft, _ in SIZE_SOFT_KEYS)) for severity in ("warning", "info")]
    nesting = [{"type": "size", "severity": severity, "file": MODULE, "message": "m", "rule_id": f"size.{key}"}
               for key in SIZE_OPTIONAL_KEYS for severity in ("error", "warning", "info")]
    container = [{"type": "size", "severity": severity, "file": MODULE, "rule_id": f"size.{SIZE_KEYS[1]}",
                  "message": _container_note().message} for severity in ("error", "warning", "info")]
    assert "size" in {kind.name for kind in KINDS} and len(KINDS) > 2 and len(advisory) == 10 and nesting
    assert _compared(others + advisory + nesting + container) == others + nesting + container


def _container_note():
    """The note the size check gives a container function (one past Python's function limit in all, one line of its
    own), asked of the product"""
    from headrace.checkers.size import SizeChecker
    checker = SizeChecker({}, "python")
    [note] = checker.check_function_lengths([("outer", 1, checker.max_function_lines + 1, 1, 1)])
    return note


def _container_text(limit: int) -> str:
    """A container function longer than limit in all, whose own lines and whose nested function are each within it;
    named otherwise than _container_note's, so that a form that keeps the name is caught (the look at defrag/f, L4)"""
    half = limit // 2 + 1
    return ("def wrapper():\n    def inner():\n" + "        x = 1\n" * half + "        return x\n"
            + "    y = 2\n" * half + "    return inner\n")


def test_under_the_own_rules_a_container_function_note_is_compared(tmp_path):
    """The note of a container function is compared with the pin table like any other finding (the lead's ruling of
    2026-12-15): a new one fails the self-check's comparison though the product passes the file"""
    limits = _limits(tmp_path / "limits")
    data = _own_rules_result(tmp_path / "project", {MODULE: _container_text(limits[KEYS["function"]])})
    assert [(violation["type"], violation["rule_id"]) for violation in data["violations"]] == [
        ("size", "size.max_function_lines")]
    [note] = data["violations"]
    assert note["message"].startswith(_container_note().message.split("'outer'")[0] + "'wrapper'")
    assert _compared(data["violations"]) == data["violations"]
    assert _self_check_holds(data) == []
    assert _pin_differences(data["violations"]) == {
        MODULE: {"not pinned": [("size", note["severity"], note["message"])], "pinned but gone": []}}


def _own_rules_with(tmp_path, **python_size):
    """A copy of the repository's rules file whose Python rules write the size keys given besides its own"""
    rules = yaml.safe_load((ROOT / ".headrace" / "rules.yaml").read_text(encoding="utf-8"))
    rules["languages"]["python"]["size"].update(python_size)
    (tmp_path / ".headrace").mkdir(parents=True)
    (tmp_path / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules), encoding="utf-8")


def test_under_the_own_rules_with_a_nesting_limit_a_nesting_depth_finding_is_compared(tmp_path):
    """A nesting-depth finding (size.max_nesting, which the repository's rules do not set: set here one level below
    the function's depth) is compared with the pin table like any other finding (the lead's ruling of 2026-12-15)"""
    depth = 3
    _own_rules_with(tmp_path, max_nesting=depth - 1)
    text = "def deep(a):\n" + "".join("    " * level + "    if a:\n" for level in range(depth)) + (
        "    " * (depth + 1) + "return 1\n    return 0\n")
    data = _own_rules_result(tmp_path, {MODULE: text})
    assert [(violation["type"], violation["rule_id"]) for violation in data["violations"]] == [
        ("size", "size.max_nesting")]
    [finding] = data["violations"]
    assert _compared(data["violations"]) == data["violations"]
    assert _self_check_holds(data) == []
    assert _pin_differences(data["violations"]) == {
        MODULE: {"not pinned": [("size", finding["severity"], finding["message"])], "pinned but gone": []}}


def test_under_the_own_rules_the_function_signal_is_left_out(tmp_path):
    """The early signal of the function limit (size.warn_function_lines, which the repository's rules do not set: set
    here at half of Python's function limit, asked of the product) is left out of the comparison, as the file's is"""
    function = _limits(tmp_path / "limits")[KEYS["function"]]
    _own_rules_with(tmp_path / "project", warn_function_lines=function // 2)
    data = _own_rules_result(tmp_path / "project", {MODULE: _sized("function", function // 2 + 1)})
    assert [(violation["severity"], violation["rule_id"]) for violation in data["violations"]] == [
        ("info", "size.warn_function_lines")]
    assert _compared(data["violations"]) == []
    assert _pin_differences(data["violations"]) == {}


def test_no_warning_or_error_can_be_pinned():
    """The real self-check asserted no error and no warning, so no warning or error could stand in the pin table or its
    ceiling; with that assertion gone for the sizes, this keeps it for every other kind"""
    assert [entry for entry in FINDINGS if entry[2] in ("error", "warning")] == []
    assert [entry for entry in ceiling.FINDING_COUNTS if entry[2] in ("error", "warning")] == []


def test_a_check_that_does_not_pass_and_names_no_failing_file_does_not_hold():
    """The predicate's last answer: when the check does not pass and no file is named as not passing, the check's own
    verdict is given, so the self-check does not hold"""
    data = {"violations": [], "go_ahead": False, "file": ".", "risk_score": 0,
            "files": [{"file": MODULE, "go_ahead": True, "risk_score": 0}]}
    assert _self_check_holds(data) == [(".", "does not pass", 0)]
    assert _self_check_holds({**data, "go_ahead": True}) == []


def test_the_pin_table_is_sorted_and_each_entry_is_listed_once():
    assert FINDINGS == sorted(FINDINGS)
    # The test-file check is off for the repository's own code (the rules file's one exemption), so none of its notes
    # can be pinned
    assert all(kind != "test_presence" for _, kind, _, _ in FINDINGS)


# The ceiling of the pin table (tests/_self_check_ceiling.py): generated by _ceiling_text from the pin table as commit
# FROZEN_AT wrote it, and never edited afterwards. The table may only shrink below it.
CEILING_DOC = '''"""The ceiling of the pin table in tests/_self_check_pins.py, generated by tests/test_self_check.py (_ceiling_text)
from the pin table as commit {frozen} wrote it. Do not edit it: the pin table may only shrink below it.

FINDING_COUNTS holds, per file, type and severity, how many findings may be pinned, but for two kinds it does not
hold: the size findings (a ratchet on lines, withdrawn by the designer's answer of 2026-12-05) and the notes of the
test-file check (the list of the files without a test file named after them, retired by his answer of 2026-12-06: the
check is off for the repository's own code, and tests/test_self_modules_reached.py asks whether the suite reaches
each module). Neither can be pinned. Messages are not frozen, since the numbers in them move. A file that is not
listed here cannot have a pinned finding: a new module and a new test file are clean.

An entry of FINDING_COUNTS is added only by the lead, with a reason, seen by an independent look (L2), by moving
FROZEN_AT to a commit whose pin table holds it, which freezes every count of FINDING_COUNTS anew at that commit; this
file is never edited by hand."""
'''


def _assigned(text: str) -> dict:
    """The literal values the module assigns at its top level"""
    return {node.targets[0].id: ast.literal_eval(node.value) for node in ast.parse(text).body
            if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)}


def _ceiling_text(frozen: str, findings) -> str:
    counts = collections.Counter((file, kind, severity) for file, kind, severity, _ in findings
                                 if kind not in ("size", "test_presence"))
    lines = [CEILING_DOC.format(frozen=frozen), f"FROZEN_AT = {frozen!r}", "", "FINDING_COUNTS = ("]
    lines += [f"    {key + (count,)!r}," for key, count in sorted(counts.items())]
    return "\n".join(lines + [")", ""])


def test_the_ceiling_is_the_pin_table_of_the_first_commit():
    """An entry of FINDING_COUNTS is added only by the lead, with a reason, seen by an independent look (L2), by moving
    FROZEN_AT to a commit whose pin table holds it, which freezes every count of FINDING_COUNTS anew at that commit;
    the ceiling file is never edited by hand, and this test fails if it is."""
    _tracked_files()  # skips outside a git working tree
    shown = subprocess.run(["git", "-C", str(ROOT), "show", f"{ceiling.FROZEN_AT}:tests/_self_check_pins.py"],
                           capture_output=True, text=True, encoding="utf-8")
    if shown.returncode != 0:
        pytest.skip(f"commit {ceiling.FROZEN_AT} is not in this clone")
    pins = _assigned(shown.stdout)
    expected = _ceiling_text(ceiling.FROZEN_AT, pins["FINDINGS"])
    assert (ROOT / "tests" / "_self_check_ceiling.py").read_text(encoding="utf-8") == expected


def test_the_pinned_findings_of_each_file_stay_below_the_ceiling():
    allowed = {(file, kind, severity): count for file, kind, severity, count in ceiling.FINDING_COUNTS}
    pinned = collections.Counter((file, kind, severity) for file, kind, severity, _ in FINDINGS)
    assert {key: (count, allowed.get(key, 0)) for key, count in sorted(pinned.items())
            if count > allowed.get(key, 0)} == {}
