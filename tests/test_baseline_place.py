"""Where the baseline file the rules name may be (line R-B of the repair of 2026-12-12, the lead's ruling 1): a path
inside the project, with no component that is the Git directory, whose name ends in .json. One function decides it,
baseline.baseline_path; the command, every gate, rules check and the schema read the key through it, also when the key
is switched off (ruling 6), and with the key switched off the command writes nothing (the designer, 2026-12-12). Before: `baseline.file: .git/hooks/post-commit` let `headrace baseline --force` replace
the executable hook with the baseline's JSON, mode kept, and a file name holding `$(...)` ran at the next commit
(findings 02-1 and C05b-7 of the reading of 2026-12-11).

No git command runs here and nothing written is executed: the Git directory is a plain directory made by the test,
and the "hook" is a file the test reads back."""
import os
import stat
import sys

import pytest

from headrace import cli
from headrace import baseline
from headrace.baseline import baseline_setting
from headrace.cli_commands import lint_rules
from headrace.guard import Headrace

LONG = "def long_one():\n" + "\n".join(f"    x{i} = {i}" for i in range(54)) + "\n"
BAD_NAME = "\n\ndef badName():\n    return 1\n"
HOOK = "#!/bin/sh\necho the user's own hook\n"
INSIDE = "baseline.file should be a path inside the project"
OUTSIDE_GIT = "baseline.file should be outside the Git directory (.git)"
JSON_NAME = "baseline.file should name a .json file"
OWN_FILE = "baseline.file should not name Headrace's own enforcement file (.headrace/enforcement.json)"
NOT_A_PATH = "baseline.file is not a path: it holds a NUL character (U+0000)"
SWITCHED_OFF = ("error: the rules key baseline is switched off (baseline.enabled is false): headrace baseline writes "
                "nothing")


def baseline_path(value):
    """baseline.baseline_path, the one place that decides (on main, before the change, there is none: the test then
    fails by its assertion, not at its import)"""
    decide = getattr(baseline, "baseline_path", None)
    return decide(value) if decide is not None else "no baseline.baseline_path"


def _run(monkeypatch, capsys, *argv):
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    captured = capsys.readouterr()
    return code, captured.out, captured.err


@pytest.fixture
def project(tmp_path, monkeypatch):
    root = tmp_path / "p"
    (root / ".headrace").mkdir(parents=True)
    (root / "a.py").write_text(LONG + BAD_NAME, encoding="utf-8")
    monkeypatch.chdir(root)
    return root


def _planted(root, rel, text=HOOK, executable=True):
    """A file at rel made by hand (a hook, a config file, a source file): its bytes and mode, to compare after"""
    target = root / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    if executable:
        os.chmod(target, 0o755)
    return target.read_bytes(), stat.S_IMODE(os.lstat(target).st_mode)


def _rules(root, text):
    (root / ".headrace" / "rules.yaml").write_text(text, encoding="utf-8")


def _unchanged(root, rel, before):
    target = root / rel
    return (target.read_bytes(), stat.S_IMODE(os.lstat(target).st_mode)) == before


@pytest.mark.parametrize("rel", [".git/hooks/post-commit", ".git/config", ".GIT/hooks/known.json",
                                 "sub/.git/hooks/post-commit", ".git/known.json", "git~1/known.json"])
def test_force_never_writes_into_the_git_directory(project, monkeypatch, capsys, rel):
    before = _planted(project, rel)
    _rules(project, f"baseline:\n  file: {rel}\n")
    code, out, err = _run(monkeypatch, capsys, "baseline", "--force")
    assert code == 2 and out == ""
    assert err == f"error: the rules key baseline cannot be used: {OUTSIDE_GIT}\n"
    assert _unchanged(project, rel, before)


@pytest.mark.parametrize("rel", [".git./known.json", ".git /known.json", "a/.g\u200bit/known.json"])
def test_the_git_directory_is_known_by_every_spelling_that_reaches_it(project, monkeypatch, capsys, rel):
    """Windows drops a name's trailing dots and spaces, and a format character is no part of a name: compared as
    safe_io._component_key compares the components of a write path"""
    _rules(project, f"baseline:\n  file: '{rel}'\n")
    code, _, err = _run(monkeypatch, capsys, "baseline", "--force")
    assert code == 2 and err == f"error: the rules key baseline cannot be used: {OUTSIDE_GIT}\n"


@pytest.mark.parametrize("rel", ["src/app.py", "Makefile", ".githooks/pre-commit", ".husky/pre-commit",
                                 "debt/known.json.sh", "known.jso"])
def test_force_never_replaces_a_file_whose_name_is_not_json(project, monkeypatch, capsys, rel):
    before = _planted(project, rel)
    _rules(project, f"baseline:\n  file: {rel}\n")
    code, out, err = _run(monkeypatch, capsys, "baseline", "--force")
    assert code == 2 and out == ""
    assert err == f"error: the rules key baseline cannot be used: {JSON_NAME}\n"
    assert _unchanged(project, rel, before)


def test_a_switched_off_key_names_no_place_to_write(project, monkeypatch, capsys):
    """The draft's finding (ruling 6): with enabled: false the command took the key's file raw"""
    before = _planted(project, ".git/hooks/pre-push")
    _rules(project, "baseline:\n  enabled: false\n  file: .git/hooks/pre-push\n")
    code, _, err = _run(monkeypatch, capsys, "baseline", "--force")
    assert code == 2 and err == f"error: the rules key baseline cannot be used: {OUTSIDE_GIT}\n"
    assert _unchanged(project, ".git/hooks/pre-push", before)


@pytest.mark.parametrize("key", ["  file: './debt\\known.json'\n", "  file: debt/known.json\n", ""])
@pytest.mark.parametrize("mode", [(), ("--force",), ("--update",)])
def test_a_switched_off_key_writes_nothing(project, monkeypatch, capsys, key, mode):
    """The designer confirmed (answers of 2026-12-12, on the items for his information): "`baseline: {enabled: false,
    file: ...}` no longer makes `headrace baseline` write the named file". With the key off the command writes nothing,
    neither the named file nor the default, says so in one line that names the key, and ends with 2, as for a key that
    cannot be used. Before: it wrote the file the key named (on main, the value as written; on the branch before the
    independent look, the normalised path)"""
    kept = project / ".headrace" / "baseline.json"
    kept.write_text("the person's own file\n", encoding="utf-8")
    _rules(project, "baseline:\n  enabled: false\n" + key)
    code, out, err = _run(monkeypatch, capsys, "baseline", *mode)
    assert (code, out, err) == (2, "", SWITCHED_OFF + "\n")
    assert not (project / "debt").exists()
    assert [entry.name for entry in project.iterdir() if "known" in entry.name] == []
    assert kept.read_text(encoding="utf-8") == "the person's own file\n"


@pytest.mark.parametrize("rel, reason", [(".git/known.json", OUTSIDE_GIT), ("debt/known.txt", JSON_NAME)])
def test_the_gates_and_rules_check_refuse_the_same_key(project, rel, reason):
    (project / rel).parent.mkdir(parents=True, exist_ok=True)
    (project / rel).write_text('{"headrace_baseline": 4, "files": {}, "findings": []}', encoding="utf-8")
    _rules(project, f"baseline:\n  file: {rel}\n")
    result = Headrace(str(project)).check_file("a.py")
    assert result.skipped_checks[-1] == f"baseline (the rules key baseline cannot be used: {reason}; every finding is counted)"
    found = [(f["level"], f["message"]) for f in lint_rules(project)]
    assert ("error", f"the rules key baseline cannot be used: {reason}") in found


@pytest.mark.parametrize("value, reason", [
    ({"file": "../x.py"}, INSIDE),           # the first that applies: outside the project before the rest
    ({"file": "../.git/x"}, INSIDE),
    ({"file": ".git/config"}, OUTSIDE_GIT),  # both the Git directory and no .json: the Git directory first
    ({"file": "a/.Git/b/x.json"}, OUTSIDE_GIT),
    ({"file": "a/.g​it/x.json"}, OUTSIDE_GIT),  # a format character is no part of the name
    ({"file": "../\x00.py"}, NOT_A_PATH),
    ({"file": "src/app.py"}, JSON_NAME),
    ({"file": "x.jſon"}, JSON_NAME),    # a long s is no s: the end is compared in ASCII
    ({"file": ".git"}, OUTSIDE_GIT),    # the look of 2026-12-17, L3: the last part is compared with the Git directory
    ({"file": "sub/.git"}, OUTSIDE_GIT),
    # the lead's ruling on the look's M1 (2026-12-17): Headrace's own enforcement file, in any spelling of its parts
    ({"file": ".headrace/enforcement.json"}, OWN_FILE),
    ({"file": "./.HEADRACE/Enforcement.JSON"}, OWN_FILE),
    ({"file": ".headrace. /enforcement.json"}, OWN_FILE),
    ({"file": "x/../.headrace//enforcement.json/"}, OWN_FILE),
    ({"file": ".headrace\\enforcement.json"}, OWN_FILE),
])
def test_one_reason_per_refusal_in_the_ruled_order(value, reason):
    assert baseline_path(value) == (None, reason)
    assert baseline_setting(value) == (None, reason)
    assert baseline_setting({**value, "enabled": False}) == (None, reason)


# The default and the documented names, and the path each names (the key switched off included)
NAMES_TAKEN = [
    (None, ".headrace/baseline.json"), ({}, ".headrace/baseline.json"),
    ({"file": "debt/known.json"}, "debt/known.json"), ({"file": "kept/BASE.JSON"}, "kept/BASE.JSON"),
    ({"file": ".\\debt\\known.json"}, "debt/known.json"), ({"file": "a/.gitx/k.json"}, "a/.gitx/k.json"),
    ({"file": ".git/../k.json"}, "k.json"), ({"file": "debt/known.json", "enabled": False}, "debt/known.json"),
    # only the project's own enforcement file is refused (the lead's ruling on the look's M1, 2026-12-17)
    ({"file": ".headrace/enforcement2.json"}, ".headrace/enforcement2.json"),
    ({"file": "sub/.headrace/enforcement.json"}, "sub/.headrace/enforcement.json"),
    ({"file": "enforcement.json"}, "enforcement.json"),
]


@pytest.mark.parametrize("value, rel", NAMES_TAKEN)
def test_the_default_and_the_documented_names_still_work(value, rel):
    """The guard against refusing too much (the design's test 7): green on main before the change as after it, so it
    reads the key through baseline_setting alone, which main has too"""
    assert baseline_setting(value) == ((None, None) if (value or {}).get("enabled") is False else (rel, None))


@pytest.mark.parametrize("value, rel", NAMES_TAKEN)
def test_baseline_path_takes_the_default_and_the_documented_names(value, rel):
    """The same names through the one place that decides, the key switched off included"""
    assert baseline_path(value) == (rel, None)


def test_force_never_replaces_headrace_s_own_enforcement_file(monkeypatch, capsys, tmp_path):
    """The look of 2026-12-17, M1: baseline.file: .headrace/enforcement.json let headrace baseline --force replace the
    write gate's own settings with the baseline's JSON, so the gate read its built-in rules. "A gate setting must never
    be loosened by a mistake" (the designer, 2026-12-12): baseline_path refuses Headrace's own enforcement file"""
    (tmp_path / "a.py").write_text(LONG, encoding="utf-8")
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text("baseline:\n  file: .headrace/enforcement.json\n",
                                                       encoding="utf-8")
    settings = '{"safe_write": {"allow_extensions": [".md"]}}'
    (tmp_path / ".headrace" / "enforcement.json").write_text(settings, encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    code, out, err = _run(monkeypatch, capsys, "baseline", "--force")
    assert code == 2, (out, err)
    assert f"error: the rules key baseline cannot be used: {OWN_FILE}" in err
    assert (tmp_path / ".headrace" / "enforcement.json").read_text(encoding="utf-8") == settings


# ---------- the table of loaded files decides which of Headrace's own files are refused (w71, rulings 1 and 2) ----------

def _with_row(monkeypatch, *rows):
    """The table of the files Headrace loads as settings (config_loaded_files.LOADED_FILES) with rows added"""
    from headrace import config_loaded_files as table
    monkeypatch.setattr(table, "LOADED_FILES", table.LOADED_FILES + rows)
    return table


def test_every_json_file_the_table_of_loaded_files_names_is_refused_whatever_its_row_is_called(monkeypatch):
    """The look's F3 (2026-12-18), the lead's ruling 1: the refusal covers every file the table of the files Headrace
    loads as settings names that a baseline's path could name (a .json file), not one row picked by its name, so that
    a settings file Headrace someday loads as .json is refused with no edit to baseline_path; its reason names the row's
    kind and path"""
    from headrace.config_loaded_files import EVERY_FILE, LoadedFile
    _with_row(monkeypatch, LoadedFile("gate-extra", ".headrace/gate-extra.json", "gate extra file", EVERY_FILE))
    reason = "baseline.file should not name Headrace's own gate extra file (.headrace/gate-extra.json)"
    assert baseline_path({"file": ".headrace/gate-extra.json"}) == (None, reason)
    assert baseline_path({"file": "./.HEADRACE/Gate-Extra.JSON"}) == (None, reason)
    assert baseline_path({"file": ".headrace/enforcement.json"}) == (None, OWN_FILE)
    assert baseline_path({"file": ".headrace/other.json"}) == (".headrace/other.json", None)


def test_a_row_whose_file_a_baseline_cannot_name_changes_no_verdict(monkeypatch):
    """A row of the table whose file is no .json (the rules file, the enforcement section's file) is refused already by
    the .json rule, first: the widening changes the verdict of no path but Headrace's own .json files"""
    from headrace.config_loaded_files import EVERY_FILE, LoadedFile
    _with_row(monkeypatch, LoadedFile("gate-yaml", ".headrace/gate.yaml", "gate yaml file", EVERY_FILE))
    assert baseline_path({"file": ".headrace/gate.yaml"}) == (None, JSON_NAME)
    assert baseline_path({"file": ".headrace/rules.yaml"}) == (None, JSON_NAME)


def test_the_schema_refuses_every_json_file_the_table_names(monkeypatch):
    """The schema of baseline path takes its own-file rule from the same table, at the time the schema is built"""
    import re
    from headrace.config_keys import row
    from headrace.config_loaded_files import EVERY_FILE, LoadedFile
    from headrace.config_schema_kinds import KIND_SCHEMAS
    _with_row(monkeypatch, LoadedFile("gate-extra", ".headrace/gate-extra.json", "gate extra file", EVERY_FILE))
    pattern = KIND_SCHEMAS["baseline path"](row("baseline.file"), None)["pattern"]
    for refused in (".headrace/gate-extra.json", "./.HEADRACE/Gate-Extra.JSON", ".headrace/enforcement.json"):
        assert re.search(pattern, refused) is None, refused
    assert re.search(pattern, ".headrace/other.json") is not None


def test_the_schema_s_sentence_names_the_files_the_refusal_names():
    """The look's F9: the description of baseline path names Headrace's own files from the table, as the refusal's
    reason does, not by a second spelling of the path"""
    from headrace.config_loaded_files import LOADED_FILES
    from headrace.config_schema_kinds import KIND_SENTENCES
    own = [loaded.path for loaded in LOADED_FILES if loaded.path is not None and loaded.path.endswith(".json")]
    assert own and all(path in KIND_SENTENCES["baseline path"] for path in own)


def test_no_family_file_can_be_named_by_a_baseline():
    """The table's family row has no path of its own (config_files.family_path spells it): its name ends in .yaml, so
    the .json rule refuses it and the refusal of own files need not spell it"""
    from headrace.config_files import FAMILY_FILE, family_path
    assert not FAMILY_FILE.format("python").lower().endswith(".json")
    assert baseline_path({"file": family_path("python")}) == (None, JSON_NAME)


def test_the_refused_enforcement_file_is_the_one_the_gate_reads(tmp_path):
    """The look's F2, the lead's ruling 2: the refusal reads the table's row of the enforcement file, the gate reads
    config_enforcement.ENFORCEMENT_CONFIG_FILES; if the two parted, the refusal would guard a file the gate does not
    read. A file planted at the table's path is the one enforcement_config_path chooses, and so is the enforcement
    section's file when it alone is there"""
    from pathlib import Path
    from headrace.config_enforcement import enforcement_config_path
    from headrace.config_loaded_files import LOADED
    for name in ("enforcement-section", "enforcement"):  # the second planted beside the first, which it goes before
        planted = tmp_path.joinpath(*LOADED[name].path.split("/"))
        planted.parent.mkdir(parents=True, exist_ok=True)
        planted.write_text("{}", encoding="utf-8")
        assert Path(enforcement_config_path(tmp_path)) == planted, name
