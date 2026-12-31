"""init's path proposals, the findings of the independent review of 2026-11-30 (reports/init-paths-review.md) as the
lead ruled them: M1, a key held with a null value counts as set; M2, the measurement under the rules held in memory
says nothing on the console; L1, a finding an exemption cannot remove is not counted; L2, the singular forms of the
comment and the note; L3, the cover's "exact" condition and its step 4, held at the level of init's written file and
at unit level. Each test names the mutant it kills."""
import json
import os
import sys

import pytest
import yaml

from headrace import Headrace, cli
from headrace.checkers.path_globs import glob_match
from headrace.config_proposal_cover import cover, without_shadowed
from proposal_projects import make_project, write
from test_cli_init_families import controlled_path  # noqa: F401  (autouse: init's last lines do not depend on the host)
from test_init_proposals_trial import make_t_go, run

POSIX_MODES = pytest.mark.skipif(sys.platform == "win32", reason="POSIX modes: a file or directory locked by its mode")

from proposal_projects import BIG  # noqa: E402  (past every family's range, design A)
WARNING = "[headrace] WARNING"


def _made(root):
    return [item["proposal"] for item in Headrace(str(root)).generate_rules().get("proposals", [])]


# ---------- M1 ----------

@pytest.mark.parametrize("text, absent", [("overrides:\n", "test_files_size"), ("overrides: null\n", "test_files_size"),
                                          ("size:\n  overrides:\n", "test_files_size"),
                                          ("exemptions:\n", "vendored_code"), ("exemptions: null\n", "vendored_code")],
                         ids=["overrides", "overrides null", "size.overrides", "exemptions", "exemptions null"])
def test_a_key_held_with_a_null_value_counts_as_set(text, absent, tmp_path):
    """Mutant: a key counts as set only with a value other than null"""
    root = make_t_go(tmp_path / "t_go")
    write(root, ".headrace/rules.yaml", text)
    made = _made(root)
    assert absent not in made and len(made) == 1, made


# ---------- M2 ----------

def _init_streams(monkeypatch, capsys, root, *flags):
    monkeypatch.setattr(sys, "argv", ["headrace", "init", str(root), *flags])
    capsys.readouterr()
    code = cli.main()
    out, err = capsys.readouterr()
    return code, [line for line in (out + err).splitlines() if line.startswith(WARNING)]


def _python_with_tests(root):
    write(root, "pyproject.toml", "[project]\nname = 'shop'\n")
    write(root, "shop/core.py", "VALUE = 1\n")
    write(root, "tests/test_core.py", "".join(f"value_{i} = {i}\n" for i in range(BIG)))
    write(root, "lib/third_party/dep.py", "".join(f"dep_{i} = {i}\n" for i in range(BIG)))
    return root


@pytest.mark.parametrize("case", ["template django", "parse error"])
def test_init_says_what_init_without_proposals_says(case, tmp_path, monkeypatch, capsys):
    """The warnings of init's console are those of init --no-proposals: no warning about a template's layers that
    are never written, a parse error said once. Mutant: the measuring guard logs as any guard"""
    flags = ("--template", "django") if case == "template django" else ()
    found = {}
    for label, extra in (("with", ()), ("without", ("--no-proposals",))):
        root = _python_with_tests(tmp_path / label)
        if case == "parse error":
            write(root, "shop/broken.py", "def broken(:\n    pass\n")
        code, warnings = _init_streams(monkeypatch, capsys, root, *flags, *extra)
        assert code == 0
        found[label] = warnings
    assert found["with"] == found["without"], found
    if case == "parse error":
        assert len(found["with"]) == 1, found


# ---------- L1 ----------

def _locked(root, rel):
    write(root, rel, "package vendor\n\nvar Locked = 1\n")
    os.chmod(root / rel, 0)
    if os.access(root / rel, os.R_OK):
        os.chmod(root / rel, 0o644)
        pytest.skip("the file stays readable for this user")


@POSIX_MODES
@pytest.mark.parametrize("with_other", [False, True], ids=["alone", "beside a vendored file with findings"])
def test_a_finding_the_exemption_cannot_remove_is_not_counted(with_other, tmp_path):
    """An unreadable vendored file keeps its file finding under an exemption, so it is not counted: alone it makes no
    proposal; beside another vendored file with findings the proposal counts that file's findings only (its entries
    still name the whole marked set, as the cover rule does for marked files without a finding). Mutant: every finding
    of a vendored file counted"""
    root = make_project(tmp_path / "p", "go", ("own_big", "vendored_big") if with_other else ("own_big",))
    _locked(root, "lib/vendor/locked.go")
    try:
        answer = Headrace(str(root)).generate_rules()
    finally:
        os.chmod(root / "lib/vendor/locked.go", 0o644)
    item = next((item for item in answer.get("proposals", []) if item["proposal"] == "vendored_code"), None)
    if not with_other:
        assert item is None, item
    else:
        assert (item["files"], item["findings"]) == (1, 2), item
        assert "2 findings in 1 of 2 vendored files" in " ".join(answer["notes"]), answer["notes"]


# ---------- L2 ----------

def _go_tests(root, sizes):
    write(root, "go.mod", "module example.com/p\n\ngo 1.22\n")
    write(root, "pkg/store/store.go", "package store\n\nvar Store = 1\n")
    for index, lines in enumerate(sizes):
        write(root, f"test/e2e/case{index}_test.go", "package e2e\n\n" + "".join(f"var V{i} = {i}\n"
                                                                                for i in range(lines)))
    return root


@pytest.mark.parametrize("count", [1, 2])
def test_the_comment_and_the_note_of_test_files_agree_in_number(count, tmp_path, monkeypatch, capsys):
    """Mutant: the plural verb whatever the count"""
    root = _go_tests(tmp_path / "p", [BIG] * count)
    lines = run(monkeypatch, capsys, "init", str(root))[1].splitlines()
    note = next(line for line in lines if line.startswith("note: proposed overrides"))
    text = " ".join((root / ".headrace" / "rules.yaml").read_text(encoding="utf-8").replace("# ", "").split())
    if count == 1:
        assert "1 size finding in 1 of 1 test file is reported as info" in note, note
        assert "1 size finding lies in 1 of its 1 test file;" in text, text[-600:]
    else:
        assert "2 size findings in 2 of 2 test files are reported as info" in note, note
        assert "2 size findings lie in 2 of its 2 test files;" in text, text[-600:]


@pytest.mark.parametrize("family, count", [("cpp", 1), ("go", 2)])
def test_the_comment_of_vendored_code_agrees_in_number(family, count, tmp_path, monkeypatch, capsys):
    """A vendored C++ file has one finding (its length), a vendored Go file two (its length and no test file). Mutant:
    the plural verb whatever the count"""
    root = make_project(tmp_path / "p", family, ("vendored_big",))
    run(monkeypatch, capsys, "init", str(root))
    text = " ".join((root / ".headrace" / "rules.yaml").read_text(encoding="utf-8").replace("# ", "").split())
    expected = "1 finding lies in 1 file" if count == 1 else "2 findings lie in 1 file"
    assert expected in text, text[-600:]


# ---------- L3 ----------

def test_a_shared_tail_that_would_take_an_unmarked_file_is_not_written():
    """Unit level (the review's case). Mutant: _exact without its condition that every matched file is marked"""
    files = ["a/Specs/x.cs", "b/Specs/y.cs", "c/Specs/z.cs", "c/Main.cs"]
    found = cover(files, {"a/Specs/x.cs", "b/Specs/y.cs"}, {"a/Specs/x.cs"}, [], [],
                  lambda directory: directory in ("a/Specs", "b/Specs"))
    assert found.globs == ("a/Specs/**", "b/Specs/**")


def test_init_writes_no_shared_tail_that_takes_an_unmarked_file(tmp_path, monkeypatch, capsys):
    """Level of init's written file: two test directories of Composer's autoload-dev, a/check and b/check, and a
    hand-written c/check/Helper.php that is no test: the entries name the two directories, and none matches the
    helper. Mutant: _exact without its condition that every matched file is marked (it writes **/check/**)"""
    root = tmp_path / "p"
    write(root, "composer.json", json.dumps({"name": "shop/shop", "autoload": {"psr-4": {"Shop\\": "src/"}},
                                             "autoload-dev": {"psr-4": {"A\\": "a/check/", "B\\": "b/check/"}}}))
    write(root, "src/Core.php", "<?php\nnamespace Shop;\nclass Core {}\n")
    big = "<?php\n" + "".join(f"$v{i} = {i};\n" for i in range(BIG))
    write(root, "a/check/Alpha.php", big)
    write(root, "b/check/Beta.php", big)
    write(root, "c/check/Helper.php", "<?php\n$x = 1;\n")
    assert run(monkeypatch, capsys, "init", str(root))[0] == 0
    rules = yaml.safe_load((root / ".headrace" / "rules.yaml").read_text(encoding="utf-8"))
    patterns = [entry["pattern"] for entry in rules["overrides"]]
    assert patterns == ["a/check/**", "b/check/**"]
    assert not any(glob_match(pattern, "c/check/Helper.php") for pattern in patterns)


def test_step_4_drops_an_entry_all_of_whose_files_earlier_entries_match():
    """Unit level: step 4 of the cover (no shadowed entry). Through cover() and init no case was found where steps 1
    to 3 leave a shadowed entry (the review's note), so the step is held where it is written. Mutant: a shadowed entry
    kept"""
    files = ["tests/a_test.go", "tests/b_test.go", "pkg/c.go"]
    assert without_shadowed(["tests/**", "**/*_test.go", "tests/a_test.go"], files) == ["tests/**"]
