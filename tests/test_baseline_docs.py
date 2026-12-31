"""Baseline, decisions "Batch 3, A10" points 6 and 8: the texts of the design that the documents quote are the
program's texts (each built here from the source and looked for in the documents), and GUIDE's pre-commit context
says the baseline is read from the working tree."""
from pathlib import Path

import pytest

from headrace.baseline import (INSTRUCTIONS, JUDGED_AS, MISSING_NOTE, OTHER_ENVIRONMENT, UNUSABLE_NOTE, UPDATE_HINT,
                             group_header, known_line, known_tail, tag)
from headrace.checkers.base import Violation
from headrace.cli_baseline import (CREATED, LEFT_UNCHANGED, OTHER_LIMITS, PARSE_ERRORS_LEFT_OUT, SWITCHED_OFF,
                                 UNCHECKED_LEFT_OUT, UNTOUCHED, UPDATED)
from headrace.cli_baseline_neighbours import KEPT_NEIGHBOURS
from headrace.cli_baseline_moves import (MOVED_NEEDS_A_MODE, MOVED_NEW_HAS_ENTRIES, MOVED_NEW_MISSING, MOVED_NO_ENTRIES,
                                       MOVED_OLD_EXISTS, moved_line)

ROOT = Path(__file__).resolve().parents[1]
CONFIG = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
README = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")


def _marked(mark, was=None):
    v = Violation(type="size", severity="warning", message="m")
    v.baseline = mark
    if was is not None:
        v.was = was
    return v


@pytest.mark.parametrize("text", [
    known_tail([_marked("known")] * 25),
    "[baseline]" if tag(_marked("known")) == "[baseline]" else None,
    tag(_marked("worsened", 55)),
    INSTRUCTIONS.format(file="", known="25 known findings"),  # the default file is not named (answer 2 of 2026-12-12)
    UNUSABLE_NOTE.format(shown=".headrace/baseline.json", reason="not valid JSON"),
    CREATED.format(file=".headrace/baseline.json", summary="2693 findings in 912 files"),
    LEFT_UNCHANGED.format(file=".headrace/baseline.json"),
    UPDATED.format(file=".headrace/baseline.json", removed=3, lowered=1, new=2, worsened=1),
    OTHER_LIMITS,
    known_line([_marked("known")] * 25),
    MISSING_NOTE.format(shown="debt/known.json"),
    OTHER_ENVIRONMENT.format(how="without"),
    UNTOUCHED.format(count="1 file", verb="it was", files="a.py"),
    PARSE_ERRORS_LEFT_OUT.format(count="1 parse error", files="tests/broken.py"),
    UNCHECKED_LEFT_OUT.format(count="1 file or path error", files="pkg/locked.py"),
    group_header("❌", "a.py", [_marked("known")], "error"),
    "   ℹ️ a.py: 25 known findings from the baseline not counted",
    # The design of the identities: a moved file at the gates and in the command, the entries kept for an unread
    # neighbour, and the answers to a misused --moved
    JUDGED_AS.format(file="binding/form_mapping_moved.go", old="binding/form_mapping.go"),
    UPDATE_HINT.format(gone="1 file with entries", exist="exists", fresh="1 file", have="has"),
    moved_line([("binding/form_mapping.go", "binding/form_mapping_moved.go", "same content")]),
    moved_line([("src/a.py", "src/b.py", "git")]),
    KEPT_NEIGHBOURS.format(entries="2 entries", files="1 file", broken="src/views/bad_view.rs",
                           listed="src/views/other_view.rs", were="they were"),
    MOVED_NEEDS_A_MODE,
    MOVED_NO_ENTRIES.format(old="src/a.py", new="src/b.py", file=".headrace/baseline.json"),
    MOVED_NEW_MISSING.format(old="src/a.py", new="src/b.py"),
    MOVED_NEW_HAS_ENTRIES.format(old="src/a.py", new="src/b.py", file=".headrace/baseline.json"),  # review L2
    MOVED_OLD_EXISTS.format(old="src/a.py", new="src/b.py"),
    "error: --moved names a path outside the project: ../outside.py",  # review L1
    "format version 5, this Headrace reads versions 2, 3 and 4",
    SWITCHED_OFF,  # the designer's confirmation of 2026-12-12: a switched-off key makes the command write nothing
])
def test_each_quoted_text_is_the_programs(text):
    assert text and f"`{text}`" in CONFIG


def test_the_pre_commit_line_is_the_programs():
    source = (ROOT / "src" / "headrace" / "cli_commands.py").read_text(encoding="utf-8")
    # the noun of two words is given with its plural (the rule of number refuses it otherwise: plural-helper's L1)
    assert ('print(visible(f"   ℹ️ {file_path}: {count_noun(known, \'known finding\', plural=\'known findings\')} '
            'from the baseline not counted"))') in source


def test_readme_says_the_pre_commit_check_reads_the_baseline_from_the_working_tree():
    line = next(line for line in README.splitlines() if line.startswith("- **pre-commit context**"))
    assert line.endswith("comes from the working tree, and so does the baseline (`.headrace/baseline.json`).")
