"""The designer's Windows run of 2026-11-30 (twelve steps PASS on Windows 11 10.0.26100, Python 3.12.16, PowerShell
5.1, headrace 0.1.2): every sentence of the documents about the second opinion on Windows says what was run there and
holds (the time limit ends the program at about 3 s and leaves no process; the memory limit is not applied and the
result says nothing of it; a `.bat` or `.cmd` program, a trailing dot or blank included, is refused and never run; a
bare name is looked up on the search path only; a program on another drive gives `not_found` with no traceback;
`safe_write` refuses the program in its three spellings and writes another file), and his sentence on how an entry of
`HEADRACE_EXTERNAL_COMMANDS` is compared stands word for word. What the run did not show (the processes a program
started, the Windows spellings of a path outside the scope) stays "built and has not yet been run on Windows": no
sentence claims more than the run showed. Before the run (the designer's note on reading 25) every such sentence said
it had not been run there."""
import re
from pathlib import Path

import _changelog

ROOT = Path(__file__).resolve().parent.parent
NOT_RUN = "not yet been run on Windows"
RUN = "run on Windows 11 with Python 3.12 and PowerShell 5.1 on 2026-11-30"


def _flat(text: str) -> str:
    return " ".join(text.split())


def _units(text: str) -> list:
    """sentences and the clauses a semicolon separates"""
    return [unit for unit in re.split(r"(?<=[.;])\s+", _flat(text)) if unit]


def _section_18() -> str:
    text = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
    return text[text.index("## 18. A second opinion"):]


def _readme_rows() -> list:
    lines = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8").splitlines()
    return [line for line in lines if line.startswith("| `HEADRACE_SECOND_OPINION") or line.startswith("| `HEADRACE_EXTERNAL")]


def _changelog_entries() -> list:
    unreleased = _changelog.section("internal 0.1.3")
    return [line for line in unreleased.splitlines() if line.startswith("- ") and (
        "second opinion" in line.lower() or "A file outside the scope passes when it is checked alone" in line)]


def _windows_units() -> list:
    texts = [_section_18(), *_readme_rows(), *_changelog_entries()]
    return [unit for text in texts for unit in _units(text) if "Windows" in unit]


def _limits(joint: str) -> str:
    """The limits the second opinion applies on Windows, as the one list of the program words them (windows-tree, L3)"""
    from headrace.core_second_opinion_run import WINDOWS_LIMITS
    return joint.join(WINDOWS_LIMITS)


def test_there_are_windows_sentences_to_hold():
    assert len(_windows_units()) >= 4, _windows_units()


def test_every_windows_sentence_of_the_second_opinion_says_whether_it_was_run():
    assert [unit for unit in _windows_units() if RUN not in unit and NOT_RUN not in unit
            and unit not in _flat(DESIGNERS_SENTENCE)] == []


def _paragraph() -> str:
    section = _flat(_section_18())
    start = section.index("On Windows, " + RUN)
    return section[start:section.index("A process the program starts", start)]


def test_config_md_says_what_was_run_on_windows():
    paragraph = _paragraph()
    for words in ("the time limit applies, with no memory reading",
                  "a program past a time limit of 2 seconds was ended at about 3 s and no process of it was left",
                  "a program past a memory limit of 64 MB ran to its answer, and the result says nothing of the limit",
                  "a program that is a `.bat` or `.cmd` file, a trailing dot or blank included, is refused and never run",
                  "a bare name is looked up on the host's search path only, never in the current directory first",
                  "a program on another drive that is not there gives `not_found`, with no traceback",
                  "`safe_write` refuses to write the program in the three spellings tried (`tools/opinion/run.py`, "
                  "`tools\\opinion\\run.py`, `TOOLS/OPINION/RUN.PY`) and writes another file"):
        assert words in paragraph, words


def test_what_the_run_did_not_show_stays_not_run():
    """windows-tree: the processes a program started are ended with it on Windows too, built and not yet run there"""
    sentence = _flat(_section_18())
    assert ("That on Windows the " + _limits(" and the ") + " end the program with the processes it started, through "
            "the Job Object it is created in") in sentence
    assert "with `taskkill /T /F` as the fallback where the system gives no job" in sentence
    assert ("which reaches the processes still below the program, is built and has " + NOT_RUN) in sentence
    assert "That on Windows the processes the program started are not ended with it" not in sentence


DESIGNERS_SENTENCE = ("On Windows an entry of `HEADRACE_EXTERNAL_COMMANDS` is compared after the path is normalised: "
                      "letter case, the slash and a trailing separator do not matter, so `C:\\so`, `c:\\so`, `C:/so` "
                      "and `C:\\so` with a trailing `\\` all enable the same project.")
# The designer's sentence, its examples one level deep: his two-level paths (the project of his run) are what
# tests/test_release_hygiene.py::test_no_machine_paths refuses as a machine path (a question for the lead)


def test_the_designer_s_sentence_stands_word_for_word_in_the_variable_s_row():
    section = _section_18()
    row = next(line for line in section.splitlines() if line.startswith("| Any, by its environment |"))
    assert DESIGNERS_SENTENCE in row
    assert ("`;` on Windows, " + RUN + ")") in row
    # the sentence on case is said of the systems where it holds, so the two do not contradict each other
    assert ("On Linux and macOS the directory `HEADRACE_EXTERNAL_COMMANDS` names is compared as the system reports it"
            ) in _flat(section)


def test_the_readme_row_of_the_time_limit_says_what_was_run():
    row = [row for row in _readme_rows() if row.startswith("| `HEADRACE_SECOND_OPINION_TIMEOUT`")]
    assert len(row) == 1 and ("at the limit the process is ended with the processes it started (on Windows, " + RUN +
                              ": a program past a limit of 2 seconds was ended at about 3 s and left no process; that "
                              "there the " + _limits(" and the ") + " end it with the processes it started is built "
                              "and has " + NOT_RUN + ")") in row[0], row


def test_the_old_claims_are_gone():
    config, readme = _flat(_section_18()), _flat("\n".join(_readme_rows()))
    assert "On Windows only the time limit applies" not in config
    assert "On Windows a program that is a `.bat`" not in config
    assert "For Windows the following is built and has " + NOT_RUN not in config
    assert "which is built and has " + NOT_RUN not in config
    assert "(on Windows, the one limit that applies)" not in readme
    assert "the one limit built for Windows, which has " + NOT_RUN not in readme
    entries = [_flat(entry) for entry in _changelog_entries()]
    assert all("on Windows a `.bat` or `.cmd` program is not run" not in entry for entry in entries)
    assert all("all of which has " + NOT_RUN not in entry for entry in entries)
    assert all("first, which is built and has " + NOT_RUN not in entry for entry in entries)


def test_l2_the_changelog_names_everything_run_on_windows():
    entry = _flat(next(line for line in _changelog_entries()
                       if line.startswith("- A second opinion (the designer's answer 40)")))
    assert ("what holds on Windows (of the limits the time limit, with no memory limit, the refusal of a `.bat` or `.cmd` program and "
            "the search-path rule), " + RUN + ",") in entry
    assert ("on Windows a `.bat` or `.cmd` program is refused and never run, a trailing dot or blank included, a bare "
            "name is not looked up in the current directory first, and `safe_write` refuses the program in the three "
            "spellings tried (`/`, `\\`, upper case), " + RUN + ";") in entry


def test_l3_the_q6_windows_rule_is_said_as_built_and_not_run():
    entry = next(line for line in _changelog_entries() if "A file outside the scope passes when it is checked alone" in line)
    assert "For Windows it is built, and has not yet been run on Windows, that a path whose names end in a dot" in entry
    assert "On Windows, a path whose names end in a dot" not in entry


def test_l1_the_readme_s_not_checked_level_names_the_file_outside_the_scope():
    readme = _flat((ROOT / "docs/GUIDE.md").read_text(encoding="utf-8"))
    assert ("which refuses it with that level kept, except a file outside `scope`, which no rule refuses") in readme


def test_l6_the_r19_entry_gives_no_count_of_one_environment():
    text = (ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    entry = next(line for line in text.splitlines() if line.startswith("- `headrace init` (and `generate_rules`) proposes "
                                                                       "no entry for test files below a C++ directory"))
    assert "28 of 126" not in entry and "35 of 149" not in entry and "31 of 126" not in entry


# ---------- the suite's own claim about Windows (the second look at answers-small: docs/TESTING.md:110) ----------

def test_testing_md_says_the_windows_skips_are_marked_and_the_suite_not_run_there():
    testing = _flat((ROOT / "docs" / "TESTING.md").read_text(encoding="utf-8"))
    assert ("for example cases that rely on shebangs, symlinks or POSIX modes (a directory or a file locked by a "
            "mode Windows does not have, a non-root user; a file made read-only is not one, as Windows sets its "
            "read-only attribute), which are marked to be skipped on Windows (where the suite has not yet been run; "
            "tests/test_windows_skip_marks.py holds the marks),") in testing
    assert "cases that rely on shebangs or symlinks on Windows," not in testing


# ---------- windows-tree: the process tree at a limit (the designer's Part 3 of reply 12; the review's L3) ----------

def test_the_changelog_says_the_tree_is_ended_on_windows_as_built_and_not_run():
    entry = [line for line in _changelog_entries() if "the program's whole process tree ends" in line]
    assert len(entry) == 1 and NOT_RUN in entry[0] and "`taskkill /T /F`" in entry[0], entry
    assert f"at the {_limits(' or the ')} of a second opinion" in entry[0]


def test_l3_the_limits_windows_applies_are_named_from_the_one_list():
    """CONFIG.md, the GUIDE row and the CHANGELOG name the same limits for Windows, read from WINDOWS_LIMITS; no
    sentence calls the time limit the only one"""
    from headrace.core_second_opinion_run import WINDOWS_LIMITS
    assert WINDOWS_LIMITS == ("time limit", "output cap")
    for unit in _windows_units():
        for words in ("only the time limit", "the time limit only", "the one limit", "time limit alone"):
            assert words not in unit, (words, unit)
