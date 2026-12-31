"""Step D4 of rules per language (the designer's third reply, notes 2 and 3; rows R3-03 and R3-04):
enforcement_status names the families that have rules of their own, only when some do; a trend snapshot records the
limits of each family whose rules set some (by_family, as the baseline records them), present only then, and the
trend output adds one short note when the field is present. For every other project both are main's, byte for byte."""
import json

import pytest

from headrace import Headrace, trend
from headrace.tools.enforcement_tools import EnforcementStatusTool

PY = {"pyproject.toml": "[project]\nname = 'p'\n", "app/main.py": "def run():\n    return 1\n"}
GO = {"svc/go.mod": "module x/svc\n\ngo 1.21\n", "svc/main.go": "package main\n\nfunc Main() {}\n"}
# The keys of enforcement_status and of a snapshot as main 8e0761d6 gives them (enforcement_status.get_status,
# trend.build_snapshot), in their order
MAIN_STATUS_KEYS = ["enabled", "project_path", "rules_count", "rules", "config_path"]
MAIN_SNAPSHOT_KEYS = ["timestamp", "files", "languages", "largest_file_lines", "largest_file", "files_over_limit",
                      "functions", "functions_over_limit", "cycles", "max_file_lines", "max_function_lines"]


def _write(root, *parts):
    for files in parts:
        for rel, text in files.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text, encoding="utf-8")
    return root


WITH_RULES = {".headrace/rules.yaml": "languages:\n  js: {naming: {files: kebab-case}}\n",
              ".headrace/rules.go.yaml": "size: {max_file_lines: 400}\n"}


def test_enforcement_status_names_the_families_with_rules_of_their_own(tmp_path):
    root = _write(tmp_path / "p", PY, GO, WITH_RULES)
    status = EnforcementStatusTool().execute_tool(Headrace(str(root)), {})
    assert status["families"] == {"js": ".headrace/rules.yaml: languages.js", "go": ".headrace/rules.go.yaml"}
    assert list(status)[:len(MAIN_STATUS_KEYS)] == MAIN_STATUS_KEYS


@pytest.mark.parametrize("files", [{}, {".headrace/rules.yaml": "size: {max_file_lines: 300}\n"},
                                   {".headrace/rules.go.yaml": "size: {max_class_methods: 9}\n"}],
                         ids=["no-rules-file", "shared-file", "no-source"])
def test_without_family_rules_enforcement_status_is_main_s(tmp_path, files):
    """main's keys, with the additive key deviations (Q9) where the shared file sets a key away from its default, and
    rules_problems (answer 11) where rules check warns: a family file whose key has no effect for its family, and
    size_limits (design A) where the families read have limits that differ (Python's and Go's built-ins)"""
    root = _write(tmp_path / "p", PY, GO, files)
    deviations = ["deviations"] if ".headrace/rules.yaml" in files else []
    problems = ["rules_problems"] if ".headrace/rules.go.yaml" in files else []
    assert list(EnforcementStatusTool().execute_tool(Headrace(str(root)), {})) == (MAIN_STATUS_KEYS + problems
                                                                                  + ["size_limits"] + deviations)


def test_a_snapshot_records_the_limits_of_each_family_with_limits_as_the_baseline_does(tmp_path):
    from headrace.cli_baseline import _limits_now
    root = _write(tmp_path / "p", PY, GO, WITH_RULES)
    guard = Headrace(str(root), baseline=False)
    guard.project_map
    snapshot = trend.read_history(root)[-1]
    assert snapshot["by_family"] == _limits_now(guard)["by_family"]
    assert list(snapshot["by_family"]) == ["go"]  # js has rules of its own, but no limit
    assert list(snapshot)[:len(MAIN_SNAPSHOT_KEYS)] == MAIN_SNAPSHOT_KEYS
    text = trend.format_trend(trend.trend_report(root))
    assert text.splitlines()[-1] == ("Counts of files and functions over limit are measured against each file's "
                                     "family limits (the family go has limits of its own).")


@pytest.mark.parametrize("files", [{}, {".headrace/rules.yaml": "languages:\n  js: {naming: {files: kebab-case}}\n"}],
                         ids=["no-family-rules", "rules-without-limits"])
def test_without_family_limits_the_snapshot_and_the_trend_are_main_s(tmp_path, files):
    """A project of one family read (Python), whose limits are the project's: no by_family (design A lists a family
    whose built-in limits differ, as Go's would)"""
    root = _write(tmp_path / "p", PY, files)
    Headrace(str(root), baseline=False).project_map
    snapshot = trend.read_history(root)[-1]
    assert list(snapshot) == MAIN_SNAPSHOT_KEYS
    lines = trend.format_trend(trend.trend_report(root)).splitlines()
    assert lines[-1].startswith("Change over 1 snapshot: ") and len(lines) == 4  # header, one row, blank, change


def test_a_history_without_the_field_is_read_as_before_and_one_with_it_as_well(tmp_path):
    root = _write(tmp_path / "p", PY)
    old = trend.build_snapshot({"files": []}, now=0)
    new = {**trend.build_snapshot({"files": []}, now=60), "by_family": {"go": {"max_file_lines": 400}}}
    trend.append_snapshot(root, old)
    trend.append_snapshot(root, new)
    assert [json.dumps(s, sort_keys=True) for s in trend.read_history(root)] == [
        json.dumps(old, sort_keys=True), json.dumps(new, sort_keys=True)]


# The note of a history that records the limits of families, before the families it names (the designer's Part B 7)
NOTE = "Counts of files and functions over limit are measured against each file's family limits"


def _shown(*families_per_snapshot):
    """A report of snapshots, each with by_family for the families given (none: no field)"""
    snapshots = []
    for index, families in enumerate(families_per_snapshot):
        snapshot = trend.build_snapshot({"files": []}, now=index * 60)
        snapshots.append({**snapshot, **({"by_family": {f: {"max_file_lines": 9} for f in families}} if families
                                         else {})})
    return {"snapshots": snapshots, "total": len(snapshots), "change": {}}


@pytest.mark.parametrize("shown, note", [
    ([["go"], ["go"]], f"{NOTE} (the family go has limits of its own)."),
    ([["cpp"], [], ["go"]], f"{NOTE} (the families go and cpp have limits of their own)."),
    ([["go"], []], f"{NOTE} (the family go has limits of its own)."),
], ids=["all-carry-it", "some-carry-it-two-families", "the-newest-does-not"])
def test_the_note_names_the_families_of_every_shown_snapshot_that_carries_the_field(shown, note):
    """Review of D4, item 5: one note, true for any mix of snapshots, the families of all of them (R3-17's names), in
    the designer's words (Part B 7). Mutant: the families of the newest snapshot only"""
    lines = trend.format_trend(_shown(*shown)).splitlines()
    assert lines[-1] == note and sum(line.startswith(NOTE) for line in lines) == 1


def test_without_the_field_the_trend_text_is_main_s():
    text = trend.format_trend(_shown([], []))
    assert NOTE not in text and text.splitlines()[-1].startswith("Change over 2 snapshots: ")


# ---------- The designer's Part B 6 (D4 point 8): a family with rules of its own that the project does not read ----

NOT_READ = "not read in this project"
UNREAD = {".headrace/rules.yaml": "languages:\n  js: {naming: {files: kebab-case}}\n",
          ".headrace/rules.go.yaml": "size: {max_file_lines: 400}\n",
          ".headrace/rules.cpp.yaml": "naming: {functions: snake_case}\n"}


def test_enforcement_status_marks_the_families_with_rules_the_project_does_not_read(tmp_path):
    """js is checked but has no file here, cpp is not checked at all, go is read: the marks follow the one set of the
    families read, the set the baseline and the snapshot record (config_family.project_families). Additive: families
    keeps its shape and still names every family with rules of its own. Mutant: no mark, or the families checked"""
    from headrace.config_family import project_families
    root = _write(tmp_path / "p", PY, GO, UNREAD)
    guard = Headrace(str(root))
    status = EnforcementStatusTool().execute_tool(guard, {})
    assert status["families"] == {"js": ".headrace/rules.yaml: languages.js", "go": ".headrace/rules.go.yaml",
                                  "cpp": ".headrace/rules.cpp.yaml"}
    assert status["family_notes"] == {"js": NOT_READ, "cpp": NOT_READ}
    assert list(status["family_notes"]) == [family for family in status["families"]
                                            if family not in project_families(guard)]
    assert list(status) == MAIN_STATUS_KEYS + ["families", "family_notes", "size_limits", "deviations"]  # A


def test_without_a_family_the_project_does_not_read_enforcement_status_carries_no_mark(tmp_path):
    root = _write(tmp_path / "p", PY, GO, {".headrace/rules.go.yaml": "size: {max_file_lines: 400}\n",
                                           ".headrace/rules.yaml": "languages:\n  python: {size: {max_file_lines: 300}}\n"})
    status = EnforcementStatusTool().execute_tool(Headrace(str(root)), {})
    assert list(status) == MAIN_STATUS_KEYS + ["families", "size_limits", "deviations"]  # size_limits: design A
    assert status["families"] == {"python": ".headrace/rules.yaml: languages.python", "go": ".headrace/rules.go.yaml"}


def test_the_documents_name_the_mark():
    from pathlib import Path
    top = Path(__file__).resolve().parents[1]
    readme, config, log = ((top / name).read_text(encoding="utf-8") for name in ("docs/GUIDE.md", "CONFIG.md",
                                                                                 "docs/CHANGELOG.md"))
    assert "with `family_notes`, which marks each of them that the project does not read as `not read in this " \
           "project`" in readme
    assert ("and marks under `family_notes` each of them that the project does not read (the families it reads, among "
            "which a baseline and a size trend snapshot record those whose rules set a limit or whose limits differ: a "
            "family whose files are "
            "checked and that has a file in the project) as `not read in this project`") in config
    assert "and marks under `family_notes` each of them that the project does not read as `not read in this " \
           "project`, only when there is such a family;" in log


GO_RULES = {".headrace/rules.go.yaml": "size: {max_file_lines: 400}\n"}


@pytest.mark.parametrize("left_out", [
    {".headrace/rules.yaml": "scope: ['app/**']\n"},
    {".gitignore": "svc/\n", ".headrace/rules.yaml": "language: [python, go]\n"},
], ids=["outside-scope", "ignored-by-gitignore"])
def test_a_family_whose_files_the_project_does_not_check_is_marked_and_the_baseline_leaves_it_out(tmp_path, left_out):
    """Review of items 5 and 6, M1: the Go files lie under svc/, outside scope or ignored by .gitignore (go named a
    project language by the rules file, since the detection does not see an ignored go.mod), so the project does not
    check them: go is marked, and the limits a baseline records leave go out as well. Mutant (walk-no-scope): the
    families of a walk of every source file on disk, scope and .gitignore ignored"""
    from headrace import cli_baseline
    root = _write(tmp_path / "p", PY, GO, GO_RULES, left_out)
    guard = Headrace(str(root))
    status = EnforcementStatusTool().execute_tool(guard, {})
    assert status["families"] == {"go": ".headrace/rules.go.yaml"}
    assert status["family_notes"] == {"go": NOT_READ}
    assert "go" not in (cli_baseline._limits_now(guard).get("by_family") or {})


def test_the_documents_of_init_force_single_file_say_what_it_refuses():
    """Review of items 5 and 6, L1 and L2: init refuses beside every family file that is a source, whether or not a
    section of its family is written (the case where the sections could conflict with the file); a file is no source
    when it sets no key family rules may hold that has an effect for the family's files (layers alone is none)"""
    from pathlib import Path
    top = Path(__file__).resolve().parents[1]
    config, api, log = ((top / name).read_text(encoding="utf-8") for name in ("CONFIG.md", "docs/API.md",
                                                                             "docs/CHANGELOG.md"))
    assert "above says), the case where its sections could conflict with the file, is refused" in config
    assert "the one case where its sections would conflict" not in config
    words = "(empty, unreadable, or without a key family rules may hold that has an effect for the family's files)"
    assert words in api and words in log
    assert "without a key that has an effect for the family)" not in api + log


JS_RULES = {".headrace/rules.yaml": "languages:\n  js: {naming: {files: kebab-case}}\n"}
FAMILY_SETS = {
    "no-scope": (PY, GO, GO_RULES, JS_RULES),
    "cpp-not-checked": (PY, GO, UNREAD),
    "outside-scope": (PY, GO, GO_RULES, {".headrace/rules.yaml": "scope: ['app/**']\n"}),
    "ignored-by-gitignore": (PY, GO, GO_RULES, {".gitignore": "svc/\n", ".headrace/rules.yaml": "language: [python, go]\n"}),
    "js-file-exempt": (PY, GO, GO_RULES, {"web/ui.js": "export const a = 1;\n", ".headrace/rules.yaml":
                       "exemptions:\n  - {pattern: 'web/**', reason: generated}\nlanguages:\n  js: {naming: {files: kebab-case}}\n"}),
    "js-checked-without-a-file": (PY, GO, JS_RULES),
    "python-rules-in-a-go-project": (GO, {".headrace/rules.yaml": "languages:\n  python: {size: {max_file_lines: 300}}\n"}),
}


@pytest.mark.parametrize("parts", list(FAMILY_SETS.values()), ids=list(FAMILY_SETS))
def test_the_walk_of_the_instructions_gives_the_families_the_scan_reads(tmp_path, parts):
    """Review of items 5 and 6, L4: the families read that family_notes compares with are those of the walk the
    server's instructions use (config_infer_families.walked_families: no parse, no write), the same set as the
    families the baseline and the snapshot record (config_family.project_families), in each case of the review's
    section (e)"""
    from headrace.config_family import project_families
    from headrace.config_infer_families import walked_families
    root = _write(tmp_path / "p", *parts)
    walked = set(walked_families(Headrace(str(root))))
    assert walked == set(project_families(Headrace(str(root))))


def test_enforcement_status_neither_scans_nor_writes_to_mark_the_families(tmp_path):
    """Review of items 5 and 6, L4 (the lead's ruling: prefer no scan): the mark comes from the walk of the server's
    instructions, so the tool writes nothing into the project (no scan cache, no size trend snapshot), as on main.
    Mutant: the families of the scan (config_family.project_families), which writes .headrace/cache"""
    root = _write(tmp_path / "p", PY, GO, UNREAD)
    status = EnforcementStatusTool().execute_tool(Headrace(str(root)), {})
    assert status["family_notes"] == {"js": NOT_READ, "cpp": NOT_READ}
    assert not (root / ".headrace" / "cache").exists()
