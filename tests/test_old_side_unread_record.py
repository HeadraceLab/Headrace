"""What a group of which it cannot be determined whether it is new holds for its record (core_cycles.Undetermined; ledger row
N-439): every file that its sentence names or only counts, and the file of the new side on which a result stands that is made
for the record alone."""
import pytest

from headrace import Headrace
from headrace.core_cycles import UNDETERMINED, CommitChange, Judged, undetermined_record
from headrace.file_info import UnreadOld

from old_side_unread import fn, put

FILES = {"lib/b.py": fn("two"), "lib/c.py": fn("three")}
# what the change does to lib/a.py, which could not be read -> (the renames, the files of the new side beside FILES, where a result
# of a group of files stands, and one of a group of layers)
CHANGES = {"leaves it": ({}, {"lib/a.py": fn("one")}, "lib/a.py", "lib/a.py"), "deletes it": ({}, {}, "lib/b.py", None),
           "renames it": ({"lib/a.py": "lib/z.py"}, {"lib/z.py": fn("one")}, "lib/b.py", None)}


def _made(tmp_path, change, layers, members):
    renames, more, *_ = CHANGES[change]
    guard = Headrace(str(put(tmp_path, {".headrace/rules.yaml": "language: python\n", **FILES, **more})))
    return guard._checker._undetermined(
        frozenset(members), layers, Judged(UNDETERMINED, ("lib/a.py",)), {"lib/a.py": UnreadOld("SyntaxError: x", False, None)},
        guard.project_map, CommitChange(frozenset(more), renames, ""))


def test_an_unread_file_that_is_no_member_of_the_group_is_among_the_files(tmp_path):
    """Input 4 of the order: the old cycle went through lib/a.py, the new one does not; the sentence names all three"""
    made = _made(tmp_path, "deletes it", False, ("lib/b.py", "lib/c.py"))
    assert made.files() == ("lib/a.py", "lib/b.py", "lib/c.py")
    assert undetermined_record("a rule", "a sentence", "", [made]).files == made.files()


def test_of_a_group_of_layers_the_files_are_the_unread_ones(tmp_path):
    assert _made(tmp_path, "leaves it", True, ("one", "two")).files() == ("lib/a.py",)


@pytest.mark.parametrize("change", CHANGES)
def test_a_result_for_the_record_alone_stands_on_a_file_that_is_there(tmp_path, change):
    """The unread file has its old name in the record, which the new side may not hold"""
    *_, of_files, of_layers = CHANGES[change]
    assert _made(tmp_path, change, False, ("lib/b.py", "lib/c.py")).lone == of_files
    assert _made(tmp_path, change, True, ("one", "two")).lone == of_layers
