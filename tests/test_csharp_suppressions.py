"""The naming suppressions of the C# walk (csharp_suppressions.py), moved out of csharp_walk.py unchanged
(self-compliance design C-recognizers, the module that makes room for the cut of csharp_symbols): the #pragma warning
ranges of a file and the [SuppressMessage] and [GeneratedCode] attributes that cover an item. csharp_walk and
csharp_symbols re-export every moved name. Each docstring of a behaviour names the planted change its test fails
on."""
from typing import List, Tuple

from headrace.csharp_suppressions import _covers_naming, _Suppressions
from headrace.source_masking import mask_source, newline_offsets

from _split import assert_moved, headrace_imports

MOVED = ("NAMING_SUPPRESSION_IDS", "_SUPPRESS_ATTRIBUTE", "_PRAGMA_WARNING", "_WARNING_ID", "_NAMING_ID",
         "_Suppressions", "_covers_naming")


def _allowed_lines(code: str) -> List[int]:
    """The lines of code (1 to its last line) on which the #pragma warning ranges allow an item"""
    directives: List[Tuple[int, int]] = []
    mask_source(code, "csharp", None, directives)
    suppressions = _Suppressions(code, directives, newline_offsets(code))
    return [line for line in range(1, code.count("\n") + 2) if suppressions.allows(line)]


def test_the_names_moved_unchanged_and_csharp_walk_reexports_them():
    assert_moved("headrace.csharp_walk", "headrace.csharp_suppressions", MOVED)


def test_the_module_imports_only_source_masking_and_csharp_syntax():
    import headrace.csharp_suppressions as module
    assert headrace_imports(module.__file__) == {"source_masking", "csharp_syntax"}


def test_a_naming_id_is_disabled_up_to_its_restore():
    """Planted change: a restore line with ids leaves every disabled id in place (`disabled -= naming` dropped)"""
    code = "#pragma warning disable IDE1006\nclass a {}\n#pragma warning restore IDE1006\nclass b {}\n"
    assert _allowed_lines(code) == [1, 2]
    assert _allowed_lines("#pragma warning disable CS0168\nclass a {}\n#pragma warning disable CA1715\nclass b {}\n"
                          ) == [3, 4, 5]


def test_a_restore_of_one_id_after_a_disable_of_every_warning_keeps_the_other_ids():
    """Planted change: the restore of one id after a disable of every warning clears the whole range"""
    code = ("#pragma warning disable\nclass a {}\n#pragma warning restore CA1707\nclass b {}\n"
            "#pragma warning restore\nclass c {}\n")
    assert _allowed_lines(code) == [1, 2, 3, 4]


def test_a_range_without_restore_runs_to_the_end_of_the_file():
    """Planted change: a range still open at the end of the file is dropped"""
    assert _allowed_lines("class a {}\n#pragma warning disable CA1707\nclass b {}\n") == [2, 3, 4]


def test_an_attribute_covers_naming_with_a_naming_id_or_as_generated_code():
    """Planted change: _covers_naming reads the naming id from the masked attribute text instead of the unmasked one"""
    masked, raw = 'SuppressMessage("     ", "       ")', 'SuppressMessage("Style", "IDE1006")'
    assert _covers_naming([masked], [raw])
    assert not _covers_naming(['SuppressMessage("Style", "CA1000")'], ['SuppressMessage("Style", "CA1000")'])
    assert _covers_naming(['System.CodeDom.Compiler.GeneratedCode("t", "1")'], ["GeneratedCode"])
    assert not _covers_naming(["Obsolete"], ["Obsolete"])
