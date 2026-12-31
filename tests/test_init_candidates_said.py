"""The candidates of a template as headrace init writes and says them (stream init-candidates, milestone 3; the brief's
tests 1 and 6; the lead's rulings C3, D-f and D-g of 2026-11-30): on copies of the two examples, init --template writes
the candidates that cover a finding, the comment above exemptions, the note after `created` and the review step that
counts the proposal; the count it prints is the test_presence findings that disappear between the first check after
--no-proposals and the first check after init. Beside vendored code: one exemptions list (the vendored entries first),
one comment that names both counts, two notes, a file rules check accepts without a warning, schema-valid, no anchor.
Each test names the mutant it kills."""
import json
import re
import shutil
from _size_block import without_rules_check_fallback  # the fallback sentence of rules check (design D)
from pathlib import Path

import pytest
import yaml

from conformance.schema_subset import errors
from headrace.config_schema import rules_schema
from proposal_projects import write
from test_cli_init_families import controlled_path  # noqa: F401  (autouse: init's last lines do not depend on the host)
from test_init_proposals_trial import run
from test_init_proposals_written_file import OFF, USUAL_INFO, _anchors

# A template writes the places its framework uses, which a project may not have: rules check says such a glob in an
# info line (the lead's ruling of 03:10), which is no problem of the written file
NAMES_NOTHING_INFO = re.compile(r"info: \S+ '.*' names nothing in the project: ")
# The info of rules check for each family whose size limits init writes under languages (design D, announced)
FAMILY_INFO = re.compile(r"info: family .+?: rules from \.headrace/rules\.yaml: languages\.\S+; the view: rules check "
                         r"--families$")
# The off line of methods per class rules check gives for a language of the seven the project reads (the designer's
# 11f, mcp-15-width; init writes no max_class_methods), pinned per template: laravel's project is PHP
OFF_LINES = {"laravel": [OFF.format("PHP")]}

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
SAID = re.compile(r"note: proposed exemptions from test_presence for the candidates of the template \w+: "
                  r"(\d+) findings? ")
CASES = {
    "django": ("2 test_presence findings lie in 2 files in places the template django names as candidates; these "
               "entries take every file in those places (3 files today) out of test_presence.",
               "note: proposed exemptions from test_presence for the candidates of the template django: 2 findings "
               "in 2 files (**/migrations/**, manage.py)", 7, 5),
    "laravel": ("2 test_presence findings lie in 2 files in places the template laravel names as candidates; these "
                "entries take every file in those places (2 files today) out of test_presence.",
                "note: proposed exemptions from test_presence for the candidates of the template laravel: 2 findings "
                "in 2 files (database/**, app/Providers/**)", 5, 3),
}
# A vendored file of the example's language, with one finding (no test file)
VENDORED_FILE = {"django": ("lib/third_party/dep/vendored.py", "VALUE = 1\n"),
                 "laravel": ("lib/third_party/Vendored.php", "<?php\n\nclass Vendored\n{\n}\n")}
PREFIX = "Proposed by headrace init from this project: "
VENDORED = ("1 finding lies in 1 file below a directory named third_party; this file skips every check (to leave it "
            "out of the scan too, write a pattern as a ! entry of scope).")


def _copy(template, root):
    shutil.copytree(EXAMPLES / template / "project", root, ignore=shutil.ignore_patterns(".headrace", "__pycache__"))
    return root


def _comment_above(text, key):
    """The comment lines right above the line `key:`, joined into one paragraph"""
    lines = text.splitlines()
    index = lines.index(f"{key}:")
    above = []
    while index and lines[index - 1].startswith("# "):
        index -= 1
        above.insert(0, lines[index][2:])
    return " ".join(above)


def _first_check(monkeypatch, capsys, root):
    _, out = run(monkeypatch, capsys, "check", str(root), "--format", "json")
    result = json.loads(out)
    return result["summary"], sum(1 for item in result["violations"] if item["type"] == "test_presence")


@pytest.mark.parametrize("template", sorted(CASES))
def test_init_writes_and_says_the_candidates_of_the_example(template, tmp_path, monkeypatch, capsys):
    """Mutants: the comment of the vendored proposal written for the candidates; no note; the review step not counted;
    a count that is not what disappears"""
    comment, note, before, after = CASES[template]
    measured = {}
    for label, flags in (("without", ("--no-proposals",)), ("with", ())):
        root = _copy(template, tmp_path / label)
        code, out = run(monkeypatch, capsys, "init", "--template", template, str(root), *flags)
        assert code == 0
        measured[label] = out.splitlines(), (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8"), \
            _first_check(monkeypatch, capsys, root)
    lines, text, (summary, presence) = measured["with"]
    assert _comment_above(text, "exemptions") == PREFIX + comment
    assert lines[lines.index("created .headrace/rules.yaml") + 1] == note
    assert any("review the layers and the proposal in .headrace/rules.yaml" in line for line in lines)
    assert "\nexemptions:" not in measured["without"][1]
    assert (measured["without"][2][1], presence) == (before, after)
    assert measured["without"][2][0].endswith(f"0 errors, 0 warnings, {before} info")
    assert summary.endswith(f"0 errors, 0 warnings, {after} info")
    assert int(SAID.match(note).group(1)) == before - after


@pytest.mark.parametrize("template", sorted(CASES))
def test_beside_vendored_code_one_list_one_comment_two_notes(template, tmp_path, monkeypatch, capsys):
    """C3, D-f, D-g. Mutants: exemptions_comment reading its first item only; the candidates before the vendored
    entries; a list object shared (an anchor)"""
    comment, note, _, _ = CASES[template]
    root = _copy(template, tmp_path / template)
    write(root, *VENDORED_FILE[template])
    code, out = run(monkeypatch, capsys, "init", "--template", template, str(root))
    assert code == 0
    text = (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8")
    assert text.count("\nexemptions:") == 1 and _anchors(text) == []
    assert _comment_above(text, "exemptions") == PREFIX + VENDORED + " " + comment
    data = yaml.safe_load(text)
    assert [entry["reason"] for entry in data["exemptions"]] == ["vendored code"] + [
        f"no test file expected ({template})"] * 2
    assert errors(rules_schema(), data) == []
    lines = out.splitlines()
    first = lines.index("created .headrace/rules.yaml")
    assert lines[first + 1].startswith("note: proposed exemptions for vendored code: 1 finding in 1 file")
    assert lines[first + 2] == note
    assert any("review the layers and the 2 proposals in .headrace/rules.yaml" in line for line in lines)
    code, out = run(monkeypatch, capsys, "rules", "check", str(root))
    off = [line for line in out.splitlines() if line.startswith(OFF.split("{}")[0])]
    assert off == OFF_LINES.get(template, []), off
    assert code == 0 and [line for line in without_rules_check_fallback(out.splitlines()) if not (line.startswith(USUAL_INFO) or NAMES_NOTHING_INFO.match(line)
                                                                    or FAMILY_INFO.match(line) or line in off)] == [], out


@pytest.mark.parametrize("case, said", [
    ("one entry, one file", "1 test_presence finding lies in 1 file in places the template django names as "
                            "candidates; this entry takes every file in those places (1 file today) out of "
                            "test_presence."),
    ("one finding, two files", "1 test_presence finding lies in 1 file in places the template django names as "
                               "candidates; this entry takes every file in those places (2 files today) out of "
                               "test_presence."),
])
def test_the_comment_counts_the_files_with_a_finding_and_says_what_the_entries_cover(case, said, tmp_path,
                                                                                    monkeypatch, capsys):
    """The review's finding 1: one set of files per number. Mutants: the number of entries or of files said from the
    matched files; the plural whatever the number of entries"""
    root = _copy("django", tmp_path / "django")
    if case == "one entry, one file":
        shutil.rmtree(root / "shop" / "migrations")
    else:
        write(root, "test_manage.py", "import manage\n")  # manage.py has its test: only the migration is counted
    assert run(monkeypatch, capsys, "init", "--template", "django", str(root))[0] == 0
    text = (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8")
    assert _comment_above(text, "exemptions") == PREFIX + said


def test_the_scope_clause_belongs_to_vendored_code_alone(tmp_path, monkeypatch, capsys):
    """The review's note on CONFIG.md: a comment of candidates alone gives no scope clause, and CONFIG.md says the
    clause is the vendored part's. Mutant: the vendored part's clause written for the candidates"""
    root = _copy("django", tmp_path / "django")
    assert run(monkeypatch, capsys, "init", "--template", "django", str(root))[0] == 0
    assert "scope" not in _comment_above((root / ".headrace" / "rules.yaml").read_text(encoding="utf-8"), "exemptions")
    config = (EXAMPLES.parent / "CONFIG.md").read_text(encoding="utf-8")
    assert "the comment above `exemptions` adds how to leave the files out of the scan" not in config
    assert ("for vendored code the comment above `exemptions` adds how to leave those files out of the scan too"
            in config)


def test_config_md_says_that_candidates_are_places_of_any_language():
    """The lead's ruling on the review's note on languages: one clause where the candidates are described"""
    config = (EXAMPLES.parent / "CONFIG.md").read_text(encoding="utf-8")
    assert ("A candidate names a place, not a language: it covers every source file in that place, whatever its "
            "language." in config)
