"""A byte order mark before the first line of content given as a string, read as the language's reader reads it (queue
row PD-2; the lead's ruling C of 2026-12-06 on the one-time proof of each choice of Python's reader).

Python's reader decodes the source with its mark, as the interpreter does; every other reader drops the mark first
(`CoreChecker._prepared_source`), so that a directive on line 1 (`#if`, `#pragma`, `//go:build`) is read as one, as
`check_file` and `check_bytes` read the same bytes from disk (they decode utf-8-sig). The test names the mutant it
kills."""

import pytest

from headrace import Headrace

BOM = "\ufeff"
BODY = "".join(f"        x += {i};\n" for i in range(60))
# A C# file whose first line is a directive: the method inside it is longer than max_function_lines
CSHARP = "#if DEBUG\nclass Holder\n{\n    int Measure()\n    {\n        int x = 0;\n" + BODY + "        return x;\n    }\n}\n#endif\n"


@pytest.fixture
def guard(tmp_path):
    root = tmp_path / "shop"
    (root / "src").mkdir(parents=True)
    (root / "Shop.csproj").write_text("<Project Sdk=\"Microsoft.NET.Sdk\"></Project>\n", encoding="utf-8")
    return Headrace(str(root))


def test_content_with_a_mark_is_read_as_the_same_content_without_it(guard):
    """Mutant: _prepared_source drops the mark for Python alone (the other readers keep it, so a C# directive on line 1
    after a mark is not read as one and the file's findings differ from those of the same file on disk)"""
    with_mark = guard.check_new_code("src/Holder.cs", BOM + CSHARP)
    without = guard.check_new_code("src/Holder.cs", CSHARP)
    assert sorted((v.type, v.line, v.message) for v in with_mark.violations) == \
        sorted((v.type, v.line, v.message) for v in without.violations)
    assert with_mark.skipped_checks == without.skipped_checks


def test_check_file_reads_the_mark_on_disk_as_check_new_code_reads_it(guard, tmp_path):
    """The bytes on disk with the mark (check_file decodes utf-8-sig) and the string with the mark agree"""
    (tmp_path / "shop" / "src" / "Holder.cs").write_bytes((BOM + CSHARP).encode("utf-8"))
    on_disk = guard.check_file("src/Holder.cs")
    given = guard.check_new_code("src/Holder.cs", BOM + CSHARP)
    assert sorted((v.type, v.line, v.message) for v in on_disk.violations) == \
        sorted((v.type, v.line, v.message) for v in given.violations)
