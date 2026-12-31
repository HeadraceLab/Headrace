"""The record of a cut (design K3, "a reader's cut is recorded once and named in the result", Shape B; its first
commit, the interface): one record, result_notes.Cut, of a check that ran on less than the file holds; two ways in (a
reader of a file's own content keeps its cuts on the scan entry, FileInfo.cuts; a step of a check hands one to the
collector in hand, result_notes.cut); one way out (CheckResult.skips, beside the strings of skipped_checks, which stay
as they are: a cut's note is the string).

What is held here: a cut keeps every field through a scan entry, the parallel scan's threads and both disk scan caches;
the note of a cut of a budget is, word for word, the sentence the one function that says a budget reached says today
(budgets.say_over_budget, and NotUsed for another file too heavy to walk), for each row of budgets.TABLE; the collector
keeps the record beside its note; a check's result gives the records of the cuts named in it, from the file's scan entry
and from the steps of the check, and the exemption gate of make_result takes a dropped cut's note out of skipped_checks
with its record.
"""
import json
import os
import time

import pytest

from headrace import budgets
from headrace.budgets import NotUsed, QualifiedWeight, Where, over_budget_words, say_over_budget
from headrace.core import CheckResult, CoreChecker
from headrace.file_info import FileInfo
from headrace.guard import Headrace
from headrace.result_notes import CAUSES, ENTRY_FIELDS, Cut, check_in_hand, cut, cuts_in_hand, hand, notes_in_hand
from headrace.scanner import ProjectScanner
from headrace.scanning import ProjectScanning

# A cut with every field a scan entry keeps set to a value other than its default (files stands on no entry)
EVERY_FIELD = Cut(cause="budget", rule="rust use trees",
                  words="the use tree at line 3 expands to more than 20000 characters, the limit of a statement",
                  consequence="it records no import, as a statement longer than that limit does",
                  checks=("dependency", "dependency_cycle"), file="src/lib.rs", source="src/other.rs",
                  covers="src/gen", at=3, limit=20000, measure=20001)


def _write(root, files):
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        os.utime(path, (time.time() - 3600, time.time() - 3600))  # older than the racy window: the caches keep it
    return root


def _entry(project_map, rel):
    return next(entry for entry in project_map["files"] if entry["path"] == rel)


def _with_a_cut_on(monkeypatch, rel, record):
    """The reader of rel's content (the scan's extraction) keeps record on its entry, as a reader that cuts does"""
    original = ProjectScanner._extract_symbols

    def extracted(self, info, content):
        original(self, info, content)
        if info.path == rel:
            info.cuts = [record.as_entry()]
    monkeypatch.setattr(ProjectScanner, "_extract_symbols", extracted)


# ---------- the record and its two ways in ----------

def test_a_cut_round_trips_through_a_scan_entry_and_its_json_with_every_field():
    entry = FileInfo(path="src/lib.rs", cuts=[EVERY_FIELD.as_entry()]).to_entry()
    restored = ProjectScanning._info_from_cache("src/lib.rs", json.loads(json.dumps(entry)))
    assert restored.cut_records() == (EVERY_FIELD,)
    assert [Cut.from_entry(values) for values in json.loads(json.dumps(entry)).get("cuts", [])] == [EVERY_FIELD]
    assert all(getattr(EVERY_FIELD, name) != default for name, default in Cut._field_defaults.items()
               if name in ENTRY_FIELDS)


def test_an_entry_without_a_cut_has_no_key_for_it():
    """No output moves: a file none of whose readers cut keeps the entry it had"""
    assert "cuts" not in FileInfo(path="a.py").to_entry()
    assert "cuts" not in FileInfo(path="a.py", cuts=[]).to_entry()
    assert FileInfo(path="a.py").cut_records() == ()


def test_a_cut_on_a_scan_entry_survives_the_scan_s_threads_and_both_disk_caches(tmp_path, monkeypatch):
    """The parallel scan's worker turns a file's FileInfo into the entry its thread hands back and its disk cache keeps;
    the incremental record keeps the entry for the next process. Once the reader no longer cuts, the cut can only come
    from the caches"""
    root = _write(tmp_path / "p", {"app/__init__.py": "", "app/alpha.py": "import os\n"})
    _with_a_cut_on(monkeypatch, "app/alpha.py", EVERY_FIELD)
    scanning = ProjectScanning(root, languages="python", gitignore=None)
    threads = _entry(scanning.scan_parallel(), "app/alpha.py")
    recorded = _entry(Headrace(str(root)).project_map, "app/alpha.py")
    monkeypatch.undo()
    again = ProjectScanning(root, languages="python", gitignore=None)
    cached = _entry(again.scan_parallel(), "app/alpha.py")
    assert again._parallel._stats.cache_hits == 2  # both files from the parallel scan's disk cache
    warm = _entry(Headrace(str(root)).project_map, "app/alpha.py")  # a new process: the warm start from the record
    for found in (threads, recorded, cached, warm):
        assert [Cut.from_entry(values) for values in found.get("cuts", [])] == [EVERY_FIELD]


def test_a_parse_error_clears_the_cuts_of_the_entry(tmp_path, monkeypatch):
    """A file the scan cannot parse keeps no symbol and no cut: its parse_error speaks for it"""
    (tmp_path / "a.php").write_text("<?php\n", encoding="utf-8")

    def broken(self, info, content):
        info.cuts = [EVERY_FIELD.as_entry()]
        raise ValueError("boom")
    monkeypatch.setattr(ProjectScanner, "_extract_symbols", broken)
    info = ProjectScanner(tmp_path, "php", gitignore=None).parse_path("a.php")
    assert info.parse_error and info.cuts is None


def test_a_cut_s_cause_is_one_of_a_closed_list_and_its_checks_a_tuple():
    assert CAUSES == ("budget", "not_read", "step_not_run", "error", "role", "not_as_language", "stated")
    with pytest.raises(ValueError, match="cause"):
        Cut(cause="budgets", rule="rust use trees", words="the use tree")
    with pytest.raises(ValueError, match="words"):
        Cut(cause="budget", rule="rust use trees", words="")
    made = Cut(cause="budget", rule="rust use trees", words="w", checks=["dependency"])
    assert made.checks == ("dependency",) and hash(made) == hash(made._replace(checks=("dependency",)))


def test_a_cut_handed_in_a_check_is_named_once_and_given_with_its_record():
    other = EVERY_FIELD._replace(file="src/b.rs", source="")
    assert cut(EVERY_FIELD) is False  # no check in hand: nothing carries it
    with check_in_hand():
        assert cut(EVERY_FIELD) and cut(EVERY_FIELD)
        with check_in_hand():
            assert cut(other)
            assert cuts_in_hand() == (other,)  # an inner check gives its own
        # the inner one's given to the outer one when it ended; both in the one order of the notes (src/b.rs shown
        # before src/other.rs, EVERY_FIELD's source)
        assert notes_in_hand() == (other.note(), EVERY_FIELD.note())
        assert cuts_in_hand() == (other, EVERY_FIELD)
    assert cuts_in_hand() == ()


def test_a_kept_thing_hands_its_cuts_with_their_notes_and_an_inner_check_starts_with_them():
    with check_in_hand():
        assert hand(("a kept note", EVERY_FIELD))
        with check_in_hand():
            assert cuts_in_hand() == (EVERY_FIELD,)
            assert notes_in_hand() == tuple(sorted(("a kept note", EVERY_FIELD.note())))
        assert cuts_in_hand() == (EVERY_FIELD,)


# ---------- the note of a cut of a budget: today's sentence, row by row ----------

_NAMES_WHERE = Where("a namespace or class path", "the namespace and class paths")
_DEFINITIONS = "its definitions are not used to tell the project's own functions from the dangerous calls"
_CAP = 1048576  # the read cap of a Swift manifest and of a pnpm-workspace.yaml (repository_files.FILE_KINDS)
# What the reader of local values says a check is left with where its reach ends (local_values._NOT_KNOWN)
_LOCAL_VALUE_NOT_KNOWN = ("what the name holds there is not known, and a call on it is judged as one on a name of "
                          "unknown value")
# What the C++ and Swift walks say a check is left with past the #if that passes the row "#if depth"; the C++ walk says
# the second where an #include lies past the limit
_CPP_GATES_CUT = ("it and every other #if past the limit are not followed: a declaration under any of them is never "
                  "compared by name for duplicates")
_CPP_GATES_CUT_INCLUDE = ("it and every other #if past the limit are not followed: a declaration under any of them is "
                          "never compared by name for duplicates, and an include cycle through an include under any of "
                          "them may not be found")
_QUALIFIED_CUT = ("a declaration there is recorded with at most the outermost 64 namespace and class segments and its "
                  "own name")
_SWIFT_GATES_CUT = ("it and every other #if past the limit are not followed: a type declared under any of them is "
                    "never compared by name for duplicates")
# What the readers of Python's masked text say of code its lexer reads no further (python_syntax.ROADS; design K13, L1)
_PATTERNS_UNMASKED = ("its custom patterns read its lines unmasked, so a pattern may find the text of a string or a "
                      "comment")
_BODIES_UNMASKED = ("its masked code is its code unmasked, so its duplicate body fingerprints take the text of its "
                    "strings and comments as code")

# (row, kind, the file shown, what is not used, at, held, the sentence said today)
SAID_BY_SAY_OVER_BUDGET = (
    ("rust use trees", "", "src/lib.rs", "it records no import, as a statement longer than that limit does", 3, None,
     "src/lib.rs: the use tree at line 3 expands to more than 20000 characters, the limit of a statement; it records "
     "no import, as a statement longer than that limit does"),
    # a statement itself past that limit (the designer's row to close under his answer 9 (c) of 2026-12-22)
    ("rust statements", "", "src/m0.rs", "it records no import", 1, None,
     "src/m0.rs: the statement at line 1 is longer than 20000 characters, the limit of a statement; it records no "
     "import"),
    ("swift bound arrays", "", "Package.swift", "its targets are not used to resolve Swift imports", None, _CAP,
     "Package.swift: its bound arrays, given to each target that names them, come to more than 1048576 characters, "
     "the size limit of the manifest; its targets are not used to resolve Swift imports"),
    ("xcode model", "", "App.xcodeproj/project.pbxproj", "its targets are not used to resolve Swift imports", None,
     None, "App.xcodeproj/project.pbxproj: it lists more files, exclusions and dependencies than it has bytes, or its "
     "paths and names come to more than 16 characters for each byte of the file; its targets are not used to resolve "
     "Swift imports"),
    ("yaml aliases", "pnpm-workspace.yaml", "pnpm-workspace.yaml",
     "its workspace packages are not used to resolve JS/TS imports", None, _CAP,
     "pnpm-workspace.yaml: its aliases, each replaced by what it names, give it more than 1048576 characters of "
     "content, the size limit of the file; its workspace packages are not used to resolve JS/TS imports"),
    ("yaml aliases", "rules file", ".headrace/rules.yaml", "it cannot be loaded", None, _CAP,
     ".headrace/rules.yaml: its aliases, each replaced by what it names, give it more than 1048576 characters of "
     "content, the size limit of the file; it cannot be loaded"),
    # line K16 Qt (C10-1): a PHP use statement past the limit of a statement, in the form of the Rust row
    ("php statements", "", "src/a.php", "it records no import", 3, None,
     "src/a.php: the statement at line 3 is longer than 20000 characters, the limit of a statement; it records no "
     "import"),
    # line K16 Qt (14-7, C08-8): the #if of a C++ or Swift file that passes the limit of #if nesting (the walk says it)
    ("#if depth", "cpp", "src/a.cpp", _CPP_GATES_CUT, 66, None,
     f"src/a.cpp: the #if at line 66 is nested more than 64 deep, the limit of #if nesting; {_CPP_GATES_CUT}"),
    ("#if depth", "cpp", "src/a.h", _CPP_GATES_CUT_INCLUDE, 66, None,
     f"src/a.h: the #if at line 66 is nested more than 64 deep, the limit of #if nesting; {_CPP_GATES_CUT_INCLUDE}"),
    ("#if depth", "swift", "Sources/App/A.swift", _SWIFT_GATES_CUT, 66, None,
     "Sources/App/A.swift: the #if at line 66 is nested more than 64 deep, the limit of #if nesting; "
     f"{_SWIFT_GATES_CUT}"),
    # line K16 Qt (N-89, the lead's ruling 2): a C++ namespace or class past the segments of a qualified name
    ("qualified segments", "cpp", "src/a.cpp", _QUALIFIED_CUT, 65, None,
     "src/a.cpp: the namespace or class at line 65 is nested more than 64 segments deep, the limit of a qualified "
     f"name; {_QUALIFIED_CUT}"),
    # design K10, Line 0: the reach of a local value (checkers/dangerous_calls/local_values says it, the file's own)
    ("local values", "statements", "src/main.rs", _LOCAL_VALUE_NOT_KNOWN, 70, None,
     "src/main.rs: the scope of a name at line 70 reaches more than 64 statements from it, the reach of a local "
     f"value; {_LOCAL_VALUE_NOT_KNOWN}"),
    ("local values", "characters", "src/main.rs", _LOCAL_VALUE_NOT_KNOWN, 9, None,
     "src/main.rs: the scope of a name at line 9 reaches more than 4096 characters from it, the reach of a local "
     f"value; {_LOCAL_VALUE_NOT_KNOWN}"),
    # K1 line B, the view of a side of git: the bounds of a side's walk that are the package's own, of one lookup, of
    # one tree and of the trees a view reads in a run (the record is carried by the limit, file_view.Untold.cut;
    # tests/test_views_conform.py holds it on a real repository)
    ("steps of a side's walk", "", ".headrace/rules.yaml", "what HEAD holds there is not told", None, None,
     ".headrace/rules.yaml: more than 4096 steps on the way; what HEAD holds there is not told"),
    ("tree objects of a side", "", "vendor", "what HEAD holds there is not told", None, None,
     "vendor: a directory of more than 4194304 bytes in git on the way; what HEAD holds there is not told"),
    ("trees a side reads", "", "vendor", "what HEAD holds there is not told", None, None,
     "vendor: more than 67108864 bytes of directories read from git; what HEAD holds there is not told"),
    # design K13, line L1: the nesting of Python's f-strings and t-strings (python_syntax says it, the file's own)
    ("python string nesting", "custom patterns", "src/a.py", _PATTERNS_UNMASKED, 2, None,
     "src/a.py: an f-string or t-string at line 2 is nested more than 149 deep, the limit of Python 3.14's tokenizer; "
     f"{_PATTERNS_UNMASKED}"),
    ("python string nesting", "masked code", "src/a.py", _BODIES_UNMASKED, 2, None,
     "src/a.py: an f-string or t-string at line 2 is nested more than 149 deep, the limit of Python 3.14's tokenizer; "
     f"{_BODIES_UNMASKED}"),
)


@pytest.mark.parametrize("row, kind, shown, consequence, at, held, sentence", SAID_BY_SAY_OVER_BUDGET,
                         ids=[f"{row[0]}:{row[1]}" for row in SAID_BY_SAY_OVER_BUDGET])
def test_the_note_of_a_budget_cut_is_the_sentence_say_over_budget_says(row, kind, shown, consequence, at, held,
                                                                       sentence):
    with check_in_hand():
        say_over_budget(shown, row, consequence, kind=kind, at=at, held=held)
        assert notes_in_hand() == (sentence,)
    record = Cut(cause="budget", rule=row, words=over_budget_words(row, kind, at, held), consequence=consequence,
                 file=shown, at=at, limit=budgets.limit(row, kind, held))
    assert record.note() == sentence
    # the file shown is the source when the cut's file is another one (a manifest read for the checks of a file)
    assert record._replace(file="Sources/App/main.swift", source=shown).note() == sentence


def _heavy(words):
    def walk(text):
        raise budgets.NameTooHeavy(words)
    return walk


def _refused_by_qualified_weight():
    def walk(text):
        QualifiedWeight(10, _NAMES_WHERE).add("a" * 200, "::")
    return walk


# (row, kind, the walk of the other file, measure, the sentence said today); the other file is src/other.cpp, the
# file in hand src/main.cpp
SAID_BY_NOT_USED = (
    ("names", "segments", _heavy(over_budget_words("names", "segments", where=_NAMES_WHERE)), None,
     "src/other.cpp: code too complex: a name in a namespace or class path has more than 256 segments (parsing memory "
     f"grows with the square of the number of segments); {_DEFINITIONS}"),
    ("names", "name", _heavy(over_budget_words("names", "name", measure=3 * 1024 * 1024, where=_NAMES_WHERE)),
     3 * 1024 * 1024,
     "src/other.cpp: code too complex: the name in a namespace or class path is estimated, in the worst case, to take "
     f"3 MB of memory, not below the built-in budget of 1 MB; {_DEFINITIONS}"),
    ("names", "file", _heavy(over_budget_words("names", "file", measure=20 * 1024 * 1024, where=_NAMES_WHERE)),
     20 * 1024 * 1024,
     "src/other.cpp: code too complex: the names in the namespace and class paths are estimated, in the worst case, "
     f"to take 20 MB of memory in total, not below the built-in budget of 16 MB; {_DEFINITIONS}"),
    ("qualified names", "", _refused_by_qualified_weight(), 200,
     "src/other.cpp: code too complex: the qualified names of the file come to more than 16 characters for each byte "
     f"of the file (200 characters); {_DEFINITIONS}"),
)


@pytest.mark.parametrize("row, kind, walk, measure, sentence", SAID_BY_NOT_USED,
                         ids=[f"{row[0]}:{row[1]}" for row in SAID_BY_NOT_USED])
def test_the_note_of_a_budget_cut_of_another_file_is_the_sentence_not_used_says(row, kind, walk, measure, sentence):
    with check_in_hand():
        refused = budgets.symbols_of_another_file(walk, "text", "src/other.cpp", _DEFINITIONS, checks=("pattern",))
        assert isinstance(refused, NotUsed)
        assert notes_in_hand() == (sentence,)
    record = Cut(cause="budget", rule=row, words=refused.words, consequence=refused.consequence,
                 checks=("pattern",), file="src/main.cpp", source=refused.shown, measure=measure,
                 limit=budgets.limit(row, kind))
    assert record.note() == sentence


def test_every_row_of_the_table_has_its_sentence_held_here():
    held = {row for row, *_ in SAID_BY_SAY_OVER_BUDGET} | {row for row, *_ in SAID_BY_NOT_USED}
    # a row said on the record it shortens makes no cut (budgets.OnTheRecord; tests/test_tree_sitter_record_text.py)
    assert held == {row.name for row in budgets.TABLE if not isinstance(row.checks, budgets.OnTheRecord)}


def test_a_cut_with_neither_a_file_nor_a_source_says_its_words_and_one_without_a_consequence_ends_there():
    record = Cut(cause="step_not_run", rule="commit-time cycle step", words="the commit-time cycle step did not run")
    assert record.note() == "the commit-time cycle step did not run"
    assert record._replace(file="a.py").note() == "a.py: the commit-time cycle step did not run"
    assert record._replace(consequence="no cycle is checked").note() == ("the commit-time cycle step did not run; no "
                                                                         "cycle is checked")


# ---------- the way out: the records of a result ----------

GO = {"go.mod": "module example.com/demo\n\ngo 1.21\n", "main.go": "package main\n\nfunc main() {}\n"}
GO_CUT = Cut(cause="budget", rule="names", words="code too complex: a name in an import path has more than 256 "
             "segments", consequence="its import records nothing", checks=("dependency",), file="main.go")


def test_a_check_result_has_no_cut_unless_one_is_named():
    assert CheckResult(file="a.py").skips == []


def test_the_result_of_a_file_gives_the_cuts_its_scan_entry_keeps_and_names_each_once(tmp_path, monkeypatch):
    root = _write(tmp_path / "p", GO)
    _with_a_cut_on(monkeypatch, "main.go", GO_CUT)
    result = Headrace(str(root)).check_file("main.go")
    assert result.skips == [GO_CUT]
    assert result.skipped_checks.count(GO_CUT.note()) == 1


def test_the_result_of_a_file_gives_the_cuts_its_check_s_steps_hand(tmp_path, monkeypatch):
    root = _write(tmp_path / "p", GO)
    step = GO_CUT._replace(cause="step_not_run", rule="a step", words="the step did not run")
    original = CoreChecker._run_checkers

    def run(self, *args, **kwargs):
        cut(step)
        return original(self, *args, **kwargs)
    monkeypatch.setattr(CoreChecker, "_run_checkers", run)
    for result in (Headrace(str(root)).check_file("main.go"),
                   Headrace(str(root)).check_new_code("main.go", GO["main.go"])):
        assert result.skips == [step]
        assert result.skipped_checks.count(step.note()) == 1


def test_a_result_made_outside_a_check_gives_the_cuts_kept_with_what_the_guard_holds(tmp_path):
    checker = Headrace(str(_write(tmp_path / "p", GO)))._checker
    assert checker.make_result("main.go", []).skips == []
    checker.kept_cuts = lambda: (GO_CUT,)
    checker.held_cuts = lambda: (GO_CUT, EVERY_FIELD)
    assert checker.make_result("main.go", []).skips == [GO_CUT, EVERY_FIELD]


def test_a_cut_the_exemption_gate_drops_leaves_the_result_with_its_note(tmp_path, monkeypatch):
    """The gate (CoreChecker._exempt_cuts_dropped, its rule decided in its own module) takes a cut out of the result's
    records and its note out of skipped_checks, so that the two never disagree"""
    root = _write(tmp_path / "p", GO)
    _with_a_cut_on(monkeypatch, "main.go", GO_CUT)
    monkeypatch.setattr(CoreChecker, "_exempt_cuts_dropped", lambda self, file_path, cuts: ())
    result = Headrace(str(root)).check_file("main.go")
    assert result.skips == [] and GO_CUT.note() not in result.skipped_checks
