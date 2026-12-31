"""A file exempt from some checks (W19, rulings D3, D4 and D6 of 2026-11-20).

Several entries that match one file exempt it from the union of what they name (an entry without checks names every
check); the reason shown for a check is that of the first entry that names it. A file exempt from every check behaves
as today. A file exempt from some checks is a checked file: those checks do not run for it, each leaves the note
"<check> (file exempt from this check: <reason>)" in skipped_checks in place of the check's own notes, and its other
findings, score, verdict and level are those of the remaining checks. An exemption from dependency silences the file's
own imports only.
"""
import json
import sys
from pathlib import Path

from headrace import Headrace, cli

BAD = "import os\nfrom app.core import run\n\n\nclass bad_name:\n    pass\n"
LAYERS = ("layers:\n  - name: core\n    pattern: app/core/**\n    forbidden_dependencies: [shell]\n"
          "  - name: shell\n    pattern: app/shell/**\n    forbidden_dependencies: [core]\n")


def _project(root: Path, exemptions: str) -> Path:
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    files = {"app/__init__.py": "", "app/core/__init__.py": "", "app/shell/__init__.py": "",
             "app/core/run.py": "from app.shell.legacy import bad_name\n\n\ndef run():\n    return bad_name\n",
             "app/shell/legacy.py": BAD}
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    (root / ".headrace").mkdir(exist_ok=True)
    (root / ".headrace" / "rules.yaml").write_text(LAYERS + "unused_imports:\n  enabled: true\nexemptions:\n"
                                                 + exemptions, encoding="utf-8")
    return root


def _entry(reason: str, checks: str = "") -> str:
    return f"  - pattern: 'app/shell/**'\n    reason: {reason}\n" + (f"    checks: {checks}\n" if checks else "")


def _types(result):
    return sorted({v.type for v in result.violations})


def test_a_file_without_exemptions_has_these_findings(tmp_path):
    _project(tmp_path, "  - pattern: 'nothing/**'\n    reason: none\n")
    result = Headrace(str(tmp_path)).check_file("app/shell/legacy.py")
    assert _types(result) == ["dependency", "naming", "test_presence", "unused_import"]


def test_the_exempted_checks_leave_notes_and_the_others_run(tmp_path):
    _project(tmp_path, _entry("frozen", "[naming, unused_import]"))
    result = Headrace(str(tmp_path)).check_file("app/shell/legacy.py")
    assert _types(result) == ["dependency", "test_presence"]
    assert result.skipped_checks[-2:] == ["naming (file exempt from this check: frozen)",
                                          "unused_import (file exempt from this check: frozen)"]
    assert result.risk_level != "not_checked"
    assert not result.summary.startswith("⏭️")


def test_the_verdict_is_that_of_the_remaining_checks(tmp_path):
    _project(tmp_path, _entry("frozen", "[dependency]"))
    guard = Headrace(str(tmp_path))
    result = guard.check_file("app/shell/legacy.py")
    assert "dependency" not in _types(result)
    assert result.go_ahead is True, "the dependency error of the file is not reported"
    from headrace.core import decide
    assert (result.risk_score, result.go_ahead, result.risk_level) == decide(result.violations)


def test_dependency_exemption_is_one_sided(tmp_path):
    _project(tmp_path, _entry("frozen", "[dependency]"))
    guard = Headrace(str(tmp_path))
    assert not any(v.type == "dependency" for v in guard.check_file("app/shell/legacy.py").violations)
    assert any(v.type == "dependency" for v in guard.check_file("app/core/run.py").violations), \
        "an import of the exempt file by another file is judged as before"


def test_the_union_of_two_entries_with_the_first_reason_of_each_check(tmp_path):
    _project(tmp_path, _entry("first", "[naming]") + _entry("second", "[naming, test_presence]"))
    result = Headrace(str(tmp_path)).check_file("app/shell/legacy.py")
    assert _types(result) == ["dependency", "unused_import"]
    assert result.skipped_checks[-2:] == ["naming (file exempt from this check: first)",
                                          "test_presence (file exempt from this check: second)"]


def test_an_entry_without_checks_makes_the_union_every_check(tmp_path):
    _project(tmp_path, _entry("only names", "[naming]") + _entry("everything"))
    result = Headrace(str(tmp_path)).check_file("app/shell/legacy.py")
    assert result.violations == []
    assert result.risk_level == "not_checked"
    assert result.skipped_checks == ["file exempt: everything"]
    assert result.summary == "⏭️ exempt from checks: app/shell/legacy.py (everything)"


def test_entries_that_name_every_check_together_exempt_fully(tmp_path):
    from headrace.config_exemptions import EXEMPTIBLE_CHECKS
    half = len(EXEMPTIBLE_CHECKS) // 2
    _project(tmp_path, _entry("one", f"[{', '.join(EXEMPTIBLE_CHECKS[:half])}]")
             + _entry("two", f"[{', '.join(EXEMPTIBLE_CHECKS[half:])}]"))
    result = Headrace(str(tmp_path)).check_file("app/shell/legacy.py")
    assert result.risk_level == "not_checked"
    assert result.skipped_checks == ["file exempt: one"]


def test_a_full_exemption_behaves_as_today(tmp_path):
    _project(tmp_path, _entry("frozen"))
    result = Headrace(str(tmp_path)).check_file("app/shell/legacy.py")
    assert (result.violations, result.skipped_checks, result.risk_level) == ([], ["file exempt: frozen"],
                                                                             "not_checked")


def test_new_code_and_bytes_and_the_preview_list_the_notes(tmp_path):
    _project(tmp_path, _entry("frozen", "[naming]"))
    guard = Headrace(str(tmp_path))
    note = "naming (file exempt from this check: frozen)"
    for result in (guard.check_new_code("app/shell/other.py", BAD), guard.check_bytes("app/shell/legacy.py",
                                                                                     BAD.encode())):
        assert "naming" not in _types(result) and "unused_import" in _types(result)
        assert note in result.skipped_checks
    assert note in guard.skipped_checks("app/shell/other.py", BAD)


def test_an_exempted_check_leaves_no_note_of_its_own(tmp_path):
    rules_layers = "layers:\n  - name: core\n    pattern: app/core/**\n    forbidden_dependencies: []\n"
    rules = tmp_path / ".headrace" / "rules.yaml"
    for exemption in ("  - pattern: 'nothing/**'\n    reason: none\n", _entry("frozen", "[dependency]")):
        _project(tmp_path, exemption)
        rules.write_text(rules.read_text(encoding="utf-8").replace(LAYERS, rules_layers), encoding="utf-8")
        if "nothing" in exemption:
            notes = Headrace(str(tmp_path)).check_file("app/shell/legacy.py").skipped_checks
            assert "layer dependencies (the file matches no layer)" in notes
    guard = Headrace(str(tmp_path))
    notes = guard.check_file("app/shell/legacy.py").skipped_checks
    assert not any(note.startswith("layer dependencies") for note in notes)
    assert notes[-1] == "dependency (file exempt from this check: frozen)"
    assert guard.skipped_checks("app/shell/legacy.py", BAD) == notes


def _cli(argv, monkeypatch, capsys, cwd):
    monkeypatch.chdir(cwd)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    return code, capsys.readouterr()


def test_directory_mode_counts_a_partly_exempt_file_as_checked(tmp_path, monkeypatch, capsys):
    _project(tmp_path, _entry("frozen", "[naming, test_presence]"))
    _, out = _cli(["check", ".", "--format", "json"], monkeypatch, capsys, tmp_path)
    data = json.loads(out.out)
    entry = next(f for f in data["files"] if f["file"] == "app/shell/legacy.py")
    assert entry["risk_level"] != "not_checked"
    assert "naming (file exempt from this check: frozen)" in entry["skipped_checks"]
    assert not any(v["file"] == "app/shell/legacy.py" and v["type"] in ("naming", "test_presence")
                   for v in data["violations"])
    _, text = _cli(["check", "."], monkeypatch, capsys, tmp_path)
    assert "not checked" not in text.out


def test_an_exempted_check_does_not_run(tmp_path, monkeypatch):
    from headrace.core_findings import BUILT_IN_EXEMPTIBLE  # every check of the built-in engine but the last: a file
    # exempt from each of them is exempt from every check, whether or not a second opinion is named (answer 40)
    _project(tmp_path, _entry("frozen", f"[{', '.join(BUILT_IN_EXEMPTIBLE[:-1])}]"))
    guard = Headrace(str(tmp_path))
    core = guard._checker
    naming, dependency, duplication = core._checkers_for("python")

    def refuse(*args, **kwargs):
        raise AssertionError("an exempted check ran")
    for owner, name in ((naming, "check"), (dependency, "check"), (duplication, "check"), (core, "_check_size"),
                        (core, "_check_content"), (core.pattern_checker, "check"), (core.unused_imports_checker, "check"),
                        (core.test_checker, "check")):
        monkeypatch.setattr(owner, name, refuse)
    result = guard.check_file("app/shell/legacy.py")
    assert result.violations == [] and result.risk_level != "not_checked"


def test_a_file_that_does_not_parse_keeps_its_parse_error_and_drops_the_exempted_findings(tmp_path):
    _project(tmp_path, _entry("frozen", "[test_presence, size]"))
    (tmp_path / "app" / "shell" / "legacy.py").write_text("def broken(:\n" + "x = 1\n" * 600, encoding="utf-8")
    result = Headrace(str(tmp_path)).check_file("app/shell/legacy.py")
    assert _types(result) == ["parse_error"]
    assert result.skipped_checks[-2:] == ["size (file exempt from this check: frozen)",
                                          "test_presence (file exempt from this check: frozen)"]


# ---------- rework RW9 of 2026-11-20: the own notes of every exemptible check give way ----------

def test_every_exemptible_check_says_which_notes_are_its_own():
    """A check added to EXEMPTIBLE_CHECKS must say which skipped_checks notes are its own (an empty tuple for a check
    that gives none), so its notes cannot be forgotten"""
    from headrace.config_exemptions import CHECK_NOTE_PREFIXES, EXEMPTIBLE_CHECKS
    assert tuple(CHECK_NOTE_PREFIXES) == EXEMPTIBLE_CHECKS


def test_each_check_s_own_notes_give_way_to_its_exemption_note():
    from headrace.checkers.r_globals import CAP_NOTE, OPAQUE_NOTE
    from headrace.config_exemptions import CHECK_NOTE_PREFIXES, EXEMPTIBLE_CHECKS, exempt_notes
    from headrace.skip_notes import GENERATED_FILE_SKIPS, NO_LAYER_NOTE
    from headrace.core_cycles import NO_LAYERS_NOTE as NO_LAYERS_NOTE_OF_CYCLES
    from headrace.core_second_opinion_reasons import NOTE as OPINION_NOTE
    # one real note of each check that gives notes of its own, from the producers' texts
    naming_note, file_note, length_note, test_note = GENERATED_FILE_SKIPS
    own = {"naming": naming_note, "dependency": NO_LAYER_NOTE, "size": length_note,
           "duplication": "duplicate detection (not checked for c)", "duplicate_content": "duplicate bodies for Go (x)",
           "pattern": "forbidden patterns (not checked for c)", "test_presence": test_note,
           "implicit_global": OPAQUE_NOTE.format(line=1, call="load"), "dependency_cycle": NO_LAYERS_NOTE_OF_CYCLES,
           "second_opinion": OPINION_NOTE.format(name="reviewer", reason="the command was not found")}
    assert {check for check in EXEMPTIBLE_CHECKS if CHECK_NOTE_PREFIXES[check]} == set(own)
    for check in EXEMPTIBLE_CHECKS:
        more = {"implicit_global": [CAP_NOTE], "size": [file_note]}.get(check, [])  # a check's other own notes
        notes = [own[check]] + more if check in own else []
        kept = exempt_notes({check: "frozen"}, ["file under review"] + notes)
        assert kept == ["file under review", f"{check} (file exempt from this check: frozen)"], check


def test_an_r_script_exempt_from_implicit_globals_lists_only_the_exemption_note(tmp_path):
    rules = ("r:\n  implicit_globals: {enabled: true}\nexemptions:\n  - pattern: scripts/a.R\n    reason: legacy loader\n"
             "    checks: [implicit_global]\n")
    files = {".headrace/rules.yaml": rules, "scripts/a.R": 'load("data.RData")\nprint(helper_value)\n',
             "scripts/b.R": "helper_value <- 1\n"}
    for rel, text in files.items():
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    notes = Headrace(str(tmp_path), language="r").check_file("scripts/a.R").skipped_checks
    assert not any(note.startswith("implicit globals") for note in notes), notes
    assert notes[-1] == "implicit_global (file exempt from this check: legacy loader)"
