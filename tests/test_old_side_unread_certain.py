"""The certain old side (core_cycles.OldSide.certain_edges; ledger row N-439): the graph as it was read without the imports whose
being there depends on what an unread file holds. In C++ an include that reaches an unread header may be none, since code that
is no test passes over a header that is test code by what it holds. In the graph of the files such an include lies on no cycle;
in that of the layers it can close one: of such a group it cannot be determined whether it is old, and the answer is marked
(core_cycles.Judged.counted_old)."""
import pytest

from headrace import core_cycles

from test_old_side_unread_rule import CMAKE, GTEST, INTO, _bad, _sides, scanned

ONE_TWO = frozenset(("one", "two"))


def test_a_cycle_of_layers_that_hangs_on_an_unread_header(tmp_path):
    """one/x.hpp includes two/util.hpp, which may have been test code: then one never depended on two"""
    files, layers = _sides(tmp_path, "cpp", {**INTO, "two/util.hpp": _bad(GTEST)}, "two/util.hpp")
    assert layers.in_doubt(ONE_TWO) and ("one", "two") not in layers.certain_edges and ("two", "one") in layers.certain_edges
    judged = layers.judged(ONE_TWO)
    assert (judged.outcome, judged.unread) == (core_cycles.UNDETERMINED, ("two/util.hpp",))
    assert judged.counted_old is True
    assert ("one/x.hpp", "two/util.hpp") in files.edges and ("one/x.hpp", "two/util.hpp") not in files.certain_edges


@pytest.mark.parametrize("also", [{"one/y.hpp": '#include "z.hpp"\n'}, {"tests/t.hpp": '#include "util.hpp"\n'}], ids=["another import", "a test"])
def test_a_dependency_that_another_import_gives_is_certain(tmp_path, also):
    """one/y.hpp includes two/z.hpp, which was read. An include of a file that is test code by its path sees every header"""
    files, layers = _sides(tmp_path, "cpp", {**INTO, **also, "two/util.hpp": _bad(GTEST)}, "two/util.hpp")
    if "one/y.hpp" in also:
        assert not layers.in_doubt(ONE_TWO) and layers.judged(ONE_TWO) == core_cycles.Judged(core_cycles.OLD)
    else:
        assert ("tests/t.hpp", "two/util.hpp") in files.certain_edges and layers.in_doubt(ONE_TWO)


def test_a_file_cycle_through_a_header_that_was_read_stays_old_beside_an_unread_one_of_its_name(tmp_path):
    group = frozenset(("one/x.hpp", "one/util.hpp"))
    files, _ = _sides(tmp_path, "cpp", {**CMAKE, "one/x.hpp": '#include "util.hpp"\n', "one/util.hpp": '#include "x.hpp"\n',
                                        "a/util.hpp": _bad(GTEST)}, "a/util.hpp")
    assert files.judged(group) == core_cycles.Judged(core_cycles.OLD) and not files.in_doubt(group)


def test_the_index_of_the_layers_is_not_that_of_the_files_where_there_is_a_scope(tmp_path):
    """The layer checker resolves over every C++ file of the project, so its index knows a header outside the scope"""
    for name, scope, known in (("without", "", True), ("with", "\nscope: ['one/**', 'two/z.hpp']", False)):
        guard, scan, _ = scanned(tmp_path / name, "cpp" + scope, {**INTO, "two/util.hpp": "struct U {};\n"})
        checker = guard._checker
        assert "two/util.hpp" in checker.dep_checker.include_index(scan).files
        assert ("two/util.hpp" in checker._include_index(scan, False).files) == known
