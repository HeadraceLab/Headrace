"""The lead's ruling R1 of 2026-11-29 (design-init-proposals-refresh-20261129.md, sections 7 and 9): beside a rules
file it keeps, `headrace init --template <a language's standard template>` whose template is placed in its family's
rules writes that family's file whatever makes the family one of the project's (its files, a marker, the kept file's
language key, its scan.detect_by_files); an existing family file is left with today's line; where the kept file holds
a languages.<family> entry, and with --single-file, nothing is written and one note names the template, says why and
gives the ways to get it; exit 0. The probes k1 to k8 of out/design-init-refresh-20261129/scripts/
probe_kept_template.sh are the cases; after each, rules_problems(root) is empty. Each test names the mutant it kills.

generate_rules and the MCP tool share the placement (config_infer_families.template_placement) and return the
template's rules under languages in every case; they write nothing, so the note is init's alone."""
import sys

import pytest
import yaml

from headrace import Headrace, cli
from headrace.cli_init_families import family_file_rules  # a family's rules but its size limits (design D)
from headrace.config_lint import rules_problems
from headrace.tools.refactor_tools import GenerateRulesTool
from test_cli_init_families import CPP, PYTHON, _family_files, _write
from test_cli_init_families import controlled_path  # noqa: F401  (autouse: init's last lines do not depend on the host)

PY = {"app/a.py": "def run():\n    return 1\n"}
GO = {"svc/go.mod": "module example.com/svc\n\ngo 1.22\n", "svc/f.go": "package svc\n\nfunc F() int { return 1 }\n"}
NAMED = {".headrace/rules.yaml": "language: [python, go]\n"}
UNNAMED = {".headrace/rules.yaml": "size:\n  max_file_lines: 400\n"}
ENTRY = {".headrace/rules.yaml": "language: [python, go]\nlanguages:\n  go:\n    naming:\n      functions: camelCase\n"}
CREATED = "created .headrace/rules.go.yaml"
FIRST = "# Headrace rules of the family go, created by headrace init from the template go_standard: the template's rules in full"
NOTE_ENTRY = ("note: the template go_standard was not written: .headrace/rules.yaml, which init keeps, holds languages.go, "
              "which a family file .headrace/rules.go.yaml would leave unread; to get it, write the template's rules into "
              "languages.go by hand{force}")
NOTE_SINGLE = ("note: the template go_standard was not written: with --single-file its rules belong in a languages "
               "section of .headrace/rules.yaml, which init keeps; to get it, run headrace init --template go_standard "
               "without --single-file, which writes .headrace/rules.go.yaml{force}, or write languages.go by hand")
FORCE_ENTRY = ", or run headrace init --template go_standard --force, which replaces .headrace/rules.yaml"
FORCE_SINGLE = ", or with --force, which replaces .headrace/rules.yaml"


def _run(monkeypatch, capsys, root, *flags):
    monkeypatch.setattr(sys, "argv", ["headrace", "init", str(root), "--no-enforcement", "--template", "go_standard",
                                      *flags])
    capsys.readouterr()
    code = cli.main()
    captured = capsys.readouterr()
    return code, captured.out.splitlines(), captured.err


def _kept(root, files):
    return (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8") == files[".headrace/rules.yaml"]


def _api_and_tool(root):
    """generate_rules' and the MCP tool's families under languages: the template's rules for go in every case"""
    rules = Headrace(str(root)).generate_rules(template="go_standard")
    tool = GenerateRulesTool().execute_tool(Headrace(str(root)), {"template": "go_standard"})
    return (sorted(family_file_rules(rules.get("languages") or {})), sorted(family_file_rules(tool.get("languages") or {})),
            rules["languages"]["go"])


# ---------- the family file is written (k1, k3, detect_by_files) ----------

@pytest.mark.parametrize("files", [(PY, GO, NAMED), (PY, GO, UNNAMED),
                                   (PY, {"lib/f.go": GO["svc/f.go"]},
                                    {".headrace/rules.yaml": "scan:\n  detect_by_files: true\n"})],
                         ids=["k1-named-with-files", "k3-marker-and-files", "detect-by-files"])
def test_a_family_with_files_beside_a_kept_file_gets_the_template_s_family_file(tmp_path, monkeypatch, capsys, files):
    """k1, k3: the family has files (k1 named too, k3 by its go.mod below the root), and a family the kept file's
    scan.detect_by_files finds. Mutant: only a family the language key names alone gets the file (main)"""
    root = _write(tmp_path / "p", *files)
    code, out, err = _run(monkeypatch, capsys, root)
    assert (code, err) == (0, "") and _family_files(root) == ["rules.go.yaml"] and CREATED in out
    assert _kept(root, files[-1])
    text = (root / ".headrace" / "rules.go.yaml").read_text(encoding="utf-8")
    assert text.splitlines()[0] == FIRST and yaml.safe_load(text)["naming"]["functions"] == "MixedCaps"
    assert not [line for line in out if "was not written" in line]
    assert rules_problems(root) == []
    api, tool, go = _api_and_tool(root)
    assert api == tool == ["go"] and go["naming"]["functions"] == "MixedCaps"


def test_only_the_template_s_family_file_is_written_beside_a_kept_file(tmp_path, monkeypatch, capsys):
    """The family files of inferred differences stay tied to a written rules file: a C++ family whose own snake_case
    names differ gets no file beside the kept one. Mutant: every family of generate_rules' languages written"""
    from headrace.cli_init import _init_rules_parts
    root = _write(tmp_path / "p", PYTHON, GO, CPP, UNNAMED)
    assert sorted(family_file_rules(_init_rules_parts(root, "go_standard")[1])) == ["cpp", "go"]
    code, out, err = _run(monkeypatch, capsys, root)
    assert (code, err) == (0, "") and _family_files(root) == ["rules.go.yaml"]
    assert rules_problems(root) == []


# ---------- as today (k2, k7) ----------

def test_a_named_family_without_files_is_written_as_today_and_a_second_run_keeps_it(tmp_path, monkeypatch, capsys):
    """k2 then k7. Mutants: the family file overwritten on the second run; the note on either run"""
    root = _write(tmp_path / "p", PY, NAMED)
    code, out, err = _run(monkeypatch, capsys, root)
    assert (code, err) == (0, "") and CREATED in out and _family_files(root) == ["rules.go.yaml"]
    assert rules_problems(root) == []
    (root / ".headrace" / "rules.go.yaml").write_text("naming:\n  functions: MixedCaps\n", encoding="utf-8")
    code, out, err = _run(monkeypatch, capsys, root)
    assert (code, err) == (0, "")
    assert ".headrace/rules.go.yaml exists, left unchanged (use --force to overwrite)" in out
    assert (root / ".headrace" / "rules.go.yaml").read_text(encoding="utf-8") == "naming:\n  functions: MixedCaps\n"
    assert not [line for line in out if "was not written" in line] and _kept(root, NAMED)
    assert rules_problems(root) == []


def test_an_existing_family_file_beside_a_family_with_files_is_left_with_today_s_line(tmp_path, monkeypatch, capsys):
    """k1 with the family file there already. Mutant: the file overwritten"""
    root = _write(tmp_path / "p", PY, GO, NAMED, {".headrace/rules.go.yaml": "naming:\n  functions: MixedCaps\n"})
    code, out, err = _run(monkeypatch, capsys, root)
    assert (code, err) == (0, "")
    assert ".headrace/rules.go.yaml exists, left unchanged (use --force to overwrite)" in out
    assert (root / ".headrace" / "rules.go.yaml").read_text(encoding="utf-8") == "naming:\n  functions: MixedCaps\n"


# ---------- the note, nothing written (k4, k5, k8) ----------

@pytest.mark.parametrize("go, force", [((), ""), ((GO,), FORCE_ENTRY)], ids=["k4-no-go-file", "k4-with-go-files"])
def test_a_languages_entry_of_the_family_gets_the_note_and_no_family_file(tmp_path, monkeypatch, capsys, go, force):
    """k4: a family file would put the project's own entry out of use (rules check: an error). --force is a way only
    where the family is the project's without the key (under --force the key does not count). Mutants: the file
    written (main); no note; --force offered where it is refused"""
    root = _write(tmp_path / "p", PY, *go, ENTRY)
    code, out, err = _run(monkeypatch, capsys, root)
    assert (code, err) == (0, "") and _family_files(root) == [] and _kept(root, ENTRY)
    assert [line for line in out if "was not written" in line] == [NOTE_ENTRY.format(force=force)]
    assert rules_problems(root) == []


@pytest.mark.parametrize("files, force", [((PY, GO, NAMED), FORCE_SINGLE), ((PY, NAMED), "")],
                         ids=["k5-with-go-files", "k8-no-go-file"])
def test_single_file_beside_a_kept_file_gets_the_note_and_nothing_written(tmp_path, monkeypatch, capsys, files, force):
    """k5, k8: the section would belong to the kept file. Mutants: silence (main); a family file written"""
    root = _write(tmp_path / "p", *files)
    code, out, err = _run(monkeypatch, capsys, root, "--single-file")
    assert (code, err) == (0, "") and _family_files(root) == [] and _kept(root, files[-1])
    assert [line for line in out if "was not written" in line] == [NOTE_SINGLE.format(force=force)]
    assert rules_problems(root) == []


def test_single_file_beside_a_languages_entry_gives_the_entry_s_note(tmp_path, monkeypatch, capsys):
    """Both reasons: running without --single-file would write the family file beside the entry, so the note gives
    the entry's ways. Mutant: the single-file note, which offers a way into the error state"""
    root = _write(tmp_path / "p", PY, ENTRY)
    code, out, err = _run(monkeypatch, capsys, root, "--single-file")
    assert (code, err) == (0, "") and _family_files(root) == []
    assert [line for line in out if "was not written" in line] == [NOTE_ENTRY.format(force="")]


@pytest.mark.parametrize("cases", ["k1", "k4", "k8"])
def test_the_api_and_the_tool_return_the_template_s_rules_and_write_nothing(tmp_path, cases):
    """What generate_rules and the MCP tool do in the cases: the template's rules under languages, nothing written,
    no note (the note is about a file init does not write). Mutant: a family file written by the API"""
    files = {"k1": (PY, GO, NAMED), "k4": (PY, ENTRY), "k8": (PY, NAMED)}[cases]
    root = _write(tmp_path / "p", *files)
    api, tool, go = _api_and_tool(root)
    assert api == tool == ["go"] and go["naming"]["functions"] == "MixedCaps" and _family_files(root) == []
    notes = Headrace(str(root)).generate_rules(template="go_standard")["notes"]
    assert not [note for note in notes if "was not written" in note]


# ---------- the review's M1 and L1, as the lead ruled them (2026-11-29) ----------

REFUSED = ("error: the template go_standard writes the rules of the family go, which is not one of this project's "
           "languages (python): use python_standard, or name go in the language key of the rules file")


def test_a_kept_language_key_that_leaves_the_family_out_refuses_the_template(tmp_path, monkeypatch, capsys):
    """M1: where the kept file has a language key, the project's families for the template check are those it names,
    not the files in the tree: Go files beside `language: python` are refused as answer 35 refuses a foreign template.
    Mutant: the families by their files (a rules.go.yaml nothing reads)"""
    files = {".headrace/rules.yaml": "language: python\n"}
    root = _write(tmp_path / "p", PY, GO, files)
    code, out, err = _run(monkeypatch, capsys, root)
    assert (code, err.splitlines()) == (2, [REFUSED]) and _family_files(root) == [] and _kept(root, files)
    assert not [line for line in out if line.startswith("created")]


def test_a_kept_language_key_that_names_the_family_still_gets_its_file(tmp_path, monkeypatch, capsys):
    """M1's other side: `language: [go, python]` with Go files writes rules.go.yaml as before, and a kept file without
    the key keeps the families by their files (k3). Mutant: every kept language key refuses"""
    root = _write(tmp_path / "p", PY, GO, {".headrace/rules.yaml": "language: [go, python]\n"})
    code, _, err = _run(monkeypatch, capsys, root)
    assert (code, err) == (0, "") and rules_problems(root) == []


@pytest.mark.parametrize("flags", [(), ("--single-file",)], ids=["plain", "single-file"])
def test_an_existing_family_file_beside_a_languages_entry_gets_today_s_line(tmp_path, monkeypatch, capsys, flags):
    """L1: where the family file exists, its "exists, left unchanged" line is printed whatever else holds; the notes
    are for a file that would have to be created. Mutant: the entry's (or single-file's) note in its place"""
    existing = "naming:\n  functions: MixedCaps\n"
    root = _write(tmp_path / "p", PY, GO, ENTRY, {".headrace/rules.go.yaml": existing})
    code, out, err = _run(monkeypatch, capsys, root, *flags)
    assert (code, err) == (0, "")
    assert ".headrace/rules.go.yaml exists, left unchanged (use --force to overwrite)" in out
    assert not [line for line in out if "was not written" in line]
    assert (root / ".headrace" / "rules.go.yaml").read_text(encoding="utf-8") == existing
