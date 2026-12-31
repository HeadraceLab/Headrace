"""init's path proposals, the second look of the review at 911d1d4b (reports/init-paths-review.md) as the lead ruled
it: M3, the count a proposal says is what really disappears in the first check after init, held by measurement for
every kind of finding a marked file can carry (a `path` finding cannot be produced for a scanned file: it belongs to
a path given to a check, outside the project, a directory, or a name the system refuses, and a file the scan listed
has passed those); L5, step 4 of the cover held through init's written file; L6, the singular of the exemptions
comment; the note: the measurement is silent for warnings and below, and an ERROR it logs is still said, once. Each
test names the mutant it kills."""
import os
import re
import sys

import pytest
import yaml

from headrace import cli
from headrace import config_proposals
from headrace.log import write_log
from proposal_projects import write
from test_cli_init_families import controlled_path  # noqa: F401  (autouse: init's last lines do not depend on the host)
from test_init_proposals_trial import run

POSIX_MODES = pytest.mark.skipif(sys.platform == "win32", reason="POSIX modes: a file or directory locked by its mode")

from proposal_projects import BIG  # noqa: E402  (past every family's range, design A)
# The directory that holds the headrace package under test, for a child process
SOURCE = os.path.dirname(os.path.dirname(os.path.abspath(cli.__file__)))
COUNT = re.compile(r"note: proposed (overrides for test files|exemptions for vendored code): (\d+) (?:size )?findings? ")


def _python(root):
    write(root, "pyproject.toml", "[project]\nname = 'shop'\n")
    write(root, "shop/core.py", "VALUE = 1\n")
    write(root, "tests/test_core.py", "from shop import core\n")
    return root


def _findings(monkeypatch, capsys, root, levels):
    _, out = run(monkeypatch, capsys, "check", str(root), "--format", "json")
    import json
    return sum(1 for item in json.loads(out)["violations"] if item["severity"] in levels)


def _said(lines, proposal):
    for line in lines:
        match = COUNT.match(line)
        if match and match.group(1).startswith(proposal):
            return int(match.group(2))
    return 0


def _locked(root, rel):
    write(root, rel, "VALUE = 1\n")
    os.chmod(root / rel, 0)
    if os.access(root / rel, os.R_OK):
        os.chmod(root / rel, 0o644)
        pytest.skip("the file stays readable for this user")


def _vendored(root, case):
    if case in ("parse error only", "every kind"):
        write(root, "lib/vendor/bad.py", "def bad(:\n    pass\n")
        write(root, "tests/test_bad.py", "VALUE = 1\n")  # so that the parse error is the file's only finding
    if case == "every kind":
        write(root, "lib/third_party/dep.py", "".join(f"dep_{i} = {i}\n" for i in range(BIG)))
        _locked(root, "lib/vendor/locked.py")


def _tests(root):
    write(root, "tests/test_big.py", "".join(f"value_{i} = {i}\n" for i in range(BIG)))
    write(root, "tests/test_broken.py", "def broken(:\n    pass\n")
    _locked(root, "tests/test_locked.py")


@pytest.mark.parametrize("case", ["parse error only", pytest.param("every kind", marks=POSIX_MODES),
                                  pytest.param("test files", marks=POSIX_MODES)])
def test_the_count_said_is_what_disappears_in_the_first_check(case, tmp_path, monkeypatch, capsys):
    """For an exemption, every finding that disappears (a parse error does, an unreadable file's `file` finding does
    not); for the test-files entry, every warning or error that does. Mutants: parse_error counted as kept; `file`
    counted as removed"""
    gone = {}
    for label, flags in (("without", ("--no-proposals",)), ("with", ())):
        root = _python(tmp_path / label)
        _tests(root) if case == "test files" else _vendored(root, case)
        try:
            lines = run(monkeypatch, capsys, "init", str(root), *flags)[1].splitlines()
            levels = ("warning", "error") if case == "test files" else ("info", "warning", "error")
            gone[label] = (_findings(monkeypatch, capsys, root, levels), lines)
        finally:
            for path in root.rglob("*locked.py"):
                os.chmod(path, 0o644)
    said = _said(gone["with"][1], "overrides" if case == "test files" else "exemptions")
    assert said > 0, gone["with"][1]
    assert said == gone["without"][0] - gone["with"][0], (said, gone["without"][0], gone["with"][0])


def _rules(root):
    return yaml.safe_load((root / ".headrace" / "rules.yaml").read_text(encoding="utf-8"))


@pytest.mark.parametrize("kind", ["vendored", "test files"])
def test_step_4_through_init_leaves_no_shadowed_entry(kind, tmp_path, monkeypatch, capsys):
    """a/vendor, b/vendor and c/third_party/vendor: **/vendor/** names all three, and c/third_party/** (the outermost
    vendored directory of the third) is shadowed; the same shape for test directories. Mutant: step 4 not applied at
    its call in cover()"""
    root = _python(tmp_path / "p")
    body = "".join(f"value_{i} = {i}\n" for i in range(BIG))
    if kind == "vendored":
        for rel in ("a/vendor/x.py", "b/vendor/y.py", "c/third_party/vendor/z.py"):
            write(root, rel, body)
        key, expected = "exemptions", ["**/vendor/**"]
    else:
        for rel in ("a/tests/test_x.py", "b/tests/test_y.py", "c/test/tests/test_z.py"):
            write(root, rel, body)
        key, expected = "overrides", ["**/tests/**"]
    assert run(monkeypatch, capsys, "init", str(root))[0] == 0
    assert [entry["pattern"] for entry in _rules(root)[key]] == expected


@pytest.mark.parametrize("count", [1, 2])
def test_the_exemptions_comment_is_singular_for_one_file(count, tmp_path, monkeypatch, capsys):
    """Mutant: "these files skip every check" whatever the count"""
    root = _python(tmp_path / "p")
    for index in range(count):
        write(root, f"lib/third_party/dep{index}.py", "".join(f"dep_{i} = {i}\n" for i in range(BIG)))
    run(monkeypatch, capsys, "init", str(root))
    text = " ".join((root / ".headrace" / "rules.yaml").read_text(encoding="utf-8").replace("# ", "").split())
    if count == 1:
        assert "in 1 file below a directory named third_party; this file skips every check (to leave it out" in text
    else:
        assert "in 2 files below a directory named third_party; these files skip every check (to leave them out" in text


def test_the_measurement_says_its_errors_once_and_its_warnings_not(tmp_path, monkeypatch, capsys):
    """An ERROR logged inside the measurement is said once, a WARNING not at all. Mutant: every level from WARNING up
    kept from the console"""
    root = _python(tmp_path / "p")
    write(root, "lib/third_party/dep.py", "".join(f"dep_{i} = {i}\n" for i in range(BIG)))
    original = config_proposals._measured

    def measured(guard, paths):
        write_log("injected warning of the measurement", "warning")
        write_log("injected error of the measurement", "error")
        return original(guard, paths)
    monkeypatch.setattr(config_proposals, "_measured", measured)
    monkeypatch.setattr(sys, "argv", ["headrace", "init", str(root)])
    capsys.readouterr()
    assert cli.main() == 0
    out, err = capsys.readouterr()
    lines = (out + err).splitlines()
    assert sum("injected error of the measurement" in line for line in lines) == 1, lines
    assert not any("injected warning of the measurement" in line for line in lines), lines


def test_the_measurement_stays_silent_when_records_carry_no_thread(tmp_path, monkeypatch, capsys):
    """A host that sets logging.logThreads = False gives records without a thread id; the measurement's warnings stay
    unsaid all the same (the review's L7). Mutant: the filter reads record.thread"""
    import logging
    monkeypatch.setattr(logging, "logThreads", False)
    test_the_measurement_says_its_errors_once_and_its_warnings_not(tmp_path, monkeypatch, capsys)


def test_the_measurement_adds_no_python_warning_to_standard_error(tmp_path):
    """A project file with an invalid escape sequence makes Python warn when it is parsed (DeprecationWarning before
    3.12, SyntaxWarning from 3.12); init's standard error equals init --no-proposals' line for line: the measurement
    adds nothing (the gate's identity on googletest). Run as a process, so that Python's own warning machinery is the
    one a user meets. Mutant: the measurement's Python warnings shown"""
    import subprocess
    errs = {}
    for label, flags in (("with", ()), ("without", ("--no-proposals",))):
        root = _python(tmp_path / label)
        write(root, "shop/pattern.py", 'PATTERN = "\\d+"\n')
        write(root, "lib/third_party/dep.py", "".join(f"dep_{i} = {i}\n" for i in range(BIG)))
        done = subprocess.run([sys.executable, "-m", "headrace.cli", "init", str(root), *flags], capture_output=True,
                              text=True, env={**os.environ, "PYTHONWARNINGS": "", "PYTHONPATH": SOURCE})
        assert done.returncode == 0, done.stderr
        errs[label] = [line.replace(str(root), "<root>") for line in done.stderr.splitlines()]
    assert errs["with"] == errs["without"], errs
