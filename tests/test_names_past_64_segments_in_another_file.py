"""A stated limit (ledger row N-322; the mend is a line of its own, after K16 Qt): a C++ name keeps the outermost 64
namespace and class segments, so another file's result can report a pair of names that is none, or miss one, and it names
no limit there. CONFIG.md section 5 states it.

Pins of today's answers, as on main: they turn with that line."""
from pathlib import Path

from test_php_statement_and_if_depth_said import _guard, _write

OUTER = range(64)


def _nested_in(names, body: str) -> str:
    return "".join(f"namespace {name} {{\n" for name in names) + body + "}\n" * len(names)


def _duplicates(root, first: str, second: str):
    """(the duplicate findings of src/b.cpp, the limits its result names)"""
    result = _guard(_write(root, {"src/a.cpp": first, "src/b.cpp": second}), "cpp").check_file("src/b.cpp")
    return [v.message for v in result.violations if v.type == "duplication"], [cut.rule for cut in result.skips]


def test_a_name_past_the_limit_can_be_paired_with_another_name(tmp_path):
    """n0::...::n63::x::f of a.cpp is kept as n0::...::n63::f, the name of b.cpp's own function"""
    outer = [f"n{level}" for level in OUTER]
    found, limits = _duplicates(tmp_path / "p", _nested_in(outer + ["x"], "void f(int a) { }\n"),
                                _nested_in(outer, "void f(int a) { }\n"))
    assert len(found) == 1 and "src/a.cpp" in found[0] and limits == []


def test_one_name_written_two_ways_past_the_limit_can_be_missed(tmp_path):
    """n0::...::n65::f in both files: nested namespaces keep 64 segments, qualifiers written before a name are all kept"""
    outer = [f"n{level}" for level in OUTER]
    found, limits = _duplicates(tmp_path / "p", _nested_in(outer + ["n64", "n65"], "void f(int a) { }\n"),
                                _nested_in(outer, "void n64::n65::f(int a) { }\n"))
    assert found == [] and limits == []


def test_config_states_the_limit():
    config = (Path(__file__).resolve().parents[1] / "CONFIG.md").read_text(encoding="utf-8")
    assert ("A name keeps the outermost 64 namespace and class segments, so for names nested deeper the result of another "
            "file can report a pair that is none, or miss one, and it names no limit there; the result of the file that "
            "nests them names it.") in config
