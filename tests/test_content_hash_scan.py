"""The normalised body hashes in the scan entries (content-level duplicates design, section 4; tests A-9 and A-10 of
section 11): every language records the functions it measures, files that take no part record nothing, tests carry
their mark, a parse error clears the fields, the fields survive the caches, lone-CR files agree, and entries
cached before the hashes were recorded are parsed again."""
import ast
import os
import time
from pathlib import Path

import pytest

from headrace import content_hash, scanning, tree_sitter_parser
from headrace.content_hash import function_hashes, python_ranges
from headrace.scanner import FileInfo, ProjectScanner

import _cache_tokens

STATEMENTS = 6


def _python():
    body = "".join(f"    value_{i} = source.items[{i}] + other.count * {i}\n" for i in range(STATEMENTS))
    return "def compute(source, other):\n" + body + "    return value_0\n"


def _braced(head, statement, tail="}\n"):
    return head + "\n" + "".join(statement.format(i=i) + "\n" for i in range(STATEMENTS)) + tail


# One function per language, file name, function name and code; the function starts on line 1 (2 for PHP)
SAMPLES = {
    "python": ("a.py", "compute", _python()),
    "javascript": ("a.js", "compute", _braced("function compute(source, other) {",
                                               "  const value{i} = source.items[{i}] + other.count * {i};")),
    "typescript": ("a.ts", "compute", _braced("function compute(source: Source, other: Other): number {",
                                               "  const value{i} = source.items[{i}] + other.count * {i};",
                                               "  return 1;\n}\n")),
    "go": ("a.go", "compute", "package a\n\n" + _braced("func compute(source Source, other Other) int {",
                                                      "\tvalue{i} := source.Items[{i}] + other.Count*{i}",
                                                      "\treturn value0\n}\n")),
    "java": ("A.java", "compute", "class A {\n" + _braced("int compute(Source source, Other other) {",
                                                          "    int value{i} = source.items[{i}] + other.count * {i};",
                                                          "    return value0;\n}\n") + "}\n"),
    "kotlin": ("a.kt", "compute", _braced("fun compute(source: Source, other: Other): Int {",
                                          "    val value{i} = source.items[{i}] + other.count * {i}",
                                          "    return value0\n}\n")),
    "rust": ("src/lib.rs", "compute", _braced("fn compute(source: &Source, other: &Other) -> i32 {",
                                              "    let value{i} = source.items[{i}] + other.count * {i};",
                                              "    value0\n}\n")),
    "php": ("a.php", "compute", "<?php\n" + _braced("function compute($source, $other) {",
                                                   "    $value{i} = $source->items[{i}] + $other->count * {i};",
                                                   "    return $value0;\n}\n")),
    "csharp": ("A.cs", "Compute", "class A {\n" + _braced("int Compute(Source source, Other other) {",
                                                          "    var value{i} = source.Items[{i}] + other.Count * {i};",
                                                          "    return value0;\n}\n") + "}\n"),
    "swift": ("a.swift", "compute", _braced("func compute(source: Source, other: Other) -> Int {",
                                            "    let value{i} = source.items[{i}] + other.count * {i}",
                                            "    return value0\n}\n")),
    "cpp": ("a.cc", "compute", _braced("int compute(const Source& source, Other* other) {",
                                       "    int value{i} = source.items[{i}] + other->count * {i};",
                                       "    return value0;\n}\n")),
}
GRAMMARS = {"javascript": "javascript", "typescript": "typescript", "go": "go", "java": "java", "kotlin": "kotlin",
            "rust": "rust", "php": "php", "csharp": "c_sharp", "swift": "swift", "cpp": "cpp"}


@pytest.fixture(autouse=True)
def _default_limit(monkeypatch):
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)


def _grammar(language):
    if language == "python":
        return
    pytest.importorskip("tree_sitter")
    if GRAMMARS[language] not in tree_sitter_parser.get_tree_sitter_parser().get_supported_languages():
        pytest.skip(f"the tree-sitter grammar for {language} is not installed")


def _write(root: Path, rel: str, code: str, newline: str = "\n") -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(code.replace("\n", newline).encode("utf-8"))


def _entries(root: Path, language: str, use_tree_sitter: bool = True) -> dict:
    scanner = ProjectScanner(root, language, gitignore=None)
    scanner._use_tree_sitter = use_tree_sitter and scanner._use_tree_sitter
    return {entry["path"]: entry for entry in scanner.scan()["files"]}


def _entry(root: Path, language: str, rel: str, code: str, newline: str = "\n", use_tree_sitter: bool = True):
    _write(root, rel, code, newline)
    return _entries(root, language, use_tree_sitter)[rel]


# ---------- A-9 scan entries ----------

@pytest.mark.parametrize("language", sorted(SAMPLES))
def test_every_language_records_its_measured_functions(tmp_path, language):
    _grammar(language)
    rel, name, code = SAMPLES[language]
    entry = _entry(tmp_path, language, rel, code)
    records = entry.get("content_hashes")
    assert records and [record[0] for record in records] == [name], (language, entry)
    record = records[0]
    lines = entry["function_lines"][name]
    assert record[2] == lines >= 8 and record[3] >= 40 and len(record[4]) == 32
    expected = function_hashes(code, language, [(name, record[1], lines)]).records
    assert records == expected
    assert "content_hashes_truncated" not in entry


def test_the_same_body_hashes_alike_across_files_of_a_family(tmp_path):
    _grammar("typescript")
    _write(tmp_path, "a.js", SAMPLES["javascript"][2])
    _write(tmp_path, "b.js", SAMPLES["javascript"][2].replace("compute", "calculate").replace("source", "input"))
    entries = _entries(tmp_path, "javascript")
    assert entries["a.js"]["content_hashes"][0][3:] == entries["b.js"]["content_hashes"][0][3:]


@pytest.mark.parametrize("language", sorted(set(SAMPLES) - {"python"}))
def test_without_tree_sitter_only_python_records(tmp_path, language):
    rel, _, code = SAMPLES[language]
    assert "content_hashes" not in _entry(tmp_path, language, rel, code, use_tree_sitter=False)
    python = _entry(tmp_path, "python", "p.py", SAMPLES["python"][2], use_tree_sitter=False)
    assert python["content_hashes"][0][0] == "compute"


def test_python_records_leave_the_docstring_out_of_the_tokens(tmp_path):
    code = _python().replace("):\n", '):\n    """Compute it.\n\n    At length.\n    """\n', 1)
    entry = _entry(tmp_path, "python", "a.py", code)
    plain = _entry(tmp_path / "b", "python", "a.py", _python())
    assert entry["content_hashes"][0][2] == plain["content_hashes"][0][2] + 4
    assert entry["content_hashes"][0][3:] == plain["content_hashes"][0][3:]


@pytest.mark.parametrize("rel", ["examples/a.py", "benchmarks/a.py", "pkg/fuzz/a.py", "samples/a.py"])
def test_files_below_the_directories_that_take_no_part_record_nothing(tmp_path, rel):
    entry = _entry(tmp_path, "python", rel, _python())
    assert "content_hashes" not in entry and entry["function_lines"]["compute"] > 0


def test_generated_and_vendored_files_record_nothing(tmp_path):
    _grammar("csharp")
    _grammar("cpp")
    code = SAMPLES["csharp"][2]
    assert "content_hashes" not in _entry(tmp_path, "csharp", "Gen.g.cs", code)
    assert _entry(tmp_path / "plain", "csharp", "Gen.cs", code)["content_hashes"]
    cpp = SAMPLES["cpp"][2]
    entry = _entry(tmp_path / "cpp", "cpp", "third_party/lib/a.cc", cpp)
    assert entry["vendored"] is True and "content_hashes" not in entry
    assert _entry(tmp_path / "cpp2", "cpp", "src/a.cc", cpp)["content_hashes"]


def test_rust_and_cpp_tests_carry_the_test_mark(tmp_path):
    _grammar("rust")
    _grammar("cpp")
    rust = SAMPLES["rust"][2]
    code = rust + "\n#[test]\n" + rust.replace("compute", "checks") + "\n#[cfg(test)]\nmod tests {\n" + \
        rust.replace("compute", "inner") + "}\n"
    records = _entry(tmp_path, "rust", "src/lib.rs", code)["content_hashes"]
    assert [(record[0], record[5:]) for record in records] == [("compute", []), ("checks", ["test"]),
                                                              ("inner", ["test"])]
    body = "".join(f"    int value{i} = source.items[{i}] + other->count * {i};\n" for i in range(STATEMENTS))
    cpp = SAMPLES["cpp"][2] + "TEST(Suite, Works) {\n" + body + "    EXPECT_EQ(value0, 1);\n}\n"
    records = _entry(tmp_path / "c", "cpp", "src/a.cc", cpp)["content_hashes"]
    assert [(record[0], record[5:]) for record in records] == [("compute", []), ("Suite.Works", ["test"])]


def test_a_parse_error_clears_both_fields(tmp_path):
    entry = _entry(tmp_path, "python", "a.py", _python() + "def broken(:\n")
    assert entry.get("parse_error") and "content_hashes" not in entry
    info = FileInfo(path="a.py", content_hashes=[["f", 1, 9, 50, "0" * 32]], content_hashes_truncated=True)
    assert info.to_entry()["content_hashes_truncated"] is True


def test_the_truncated_mark_round_trips_through_the_caches(tmp_path):
    count = content_hash.MAX_CONTENT_HASHES + 1
    code = "".join(_python().replace("compute", f"compute_{i}") for i in range(count))
    _write(tmp_path, "a.py", code)
    first = scanning.ProjectScanning(tmp_path, "python", gitignore=None).project_map["files"][0]
    assert first["content_hashes_truncated"] is True and len(first["content_hashes"]) == count - 1
    second = scanning.ProjectScanning(tmp_path, "python", gitignore=None).project_map["files"][0]
    assert second == first
    parallel = scanning.ProjectScanning(tmp_path, "python", gitignore=None).scan_parallel()["files"][0]
    assert parallel["content_hashes"] == first["content_hashes"]
    assert parallel["content_hashes_truncated"] is True


@pytest.mark.parametrize("language", ["rust", "java", "kotlin", "php", "csharp", "swift", "cpp", "javascript",
                                      "typescript", "python"])
def test_lone_cr_ranges_agree(tmp_path, language):
    _grammar(language)
    rel, _, code = SAMPLES[language]
    code = code.replace("{\n", "{ // note\n", 1) if language != "python" else code.replace(":\n", ":  # note\n", 1)
    lf = _entry(tmp_path / "lf", language, rel, code)["content_hashes"]
    cr = _entry(tmp_path / "cr", language, rel, code, newline="\r")["content_hashes"]
    assert lf and cr == lf


def test_an_earlier_format_entry_loads_as_none():
    entry = FileInfo(path="a.py", function_lines={"f": 9}).to_entry()
    assert "content_hashes" not in entry and "content_hashes_truncated" not in entry
    info = scanning.ProjectScanning._info_from_cache("a.py", entry)
    assert info.content_hashes is None and info.content_hashes_truncated is None
    stored = FileInfo(path="a.py", content_hashes=[["f", 1, 9, 50, "0" * 32, "test"]]).to_entry()
    assert scanning.ProjectScanning._info_from_cache("a.py", stored).content_hashes == [["f", 1, 9, 50, "0" * 32,
                                                                                        "test"]]


def test_the_scan_records_what_python_ranges_gives():
    code = _python()
    ranges, docstrings = python_ranges(ast.parse(code))
    assert ranges == [("compute", 1, STATEMENTS + 2)]


# ---------- A-10 cache ----------


def _old_file(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    past = time.time() - 3600
    os.utime(path, (past, past))


def test_entries_cached_before_the_hashes_are_parsed_again(tmp_path):
    """An entry cached by a scan without content hashes (an earlier program) is parsed again, in both
    caches"""
    _old_file(tmp_path / "a.py", _python())
    original = FileInfo.to_entry

    def earlier(self):
        entry = original(self)
        entry.pop("content_hashes", None)
        entry.pop("content_hashes_truncated", None)
        return entry

    with pytest.MonkeyPatch.context() as mp:
        _cache_tokens.another_program(mp)
        mp.setattr(FileInfo, "to_entry", earlier)
        assert "content_hashes" not in scanning.ProjectScanning(tmp_path, "python", gitignore=None).project_map[
            "files"][0]
        scanning.ProjectScanning(tmp_path, "python", gitignore=None).scan_parallel()
    for project_map in (scanning.ProjectScanning(tmp_path, "python", gitignore=None).project_map,
                        scanning.ProjectScanning(tmp_path, "python", gitignore=None).scan_parallel()):
        assert project_map["files"][0]["content_hashes"][0][0] == "compute"


# ---------- Addendum 5, performance: the scan hands its masked text over ----------

@pytest.mark.parametrize("language", ["go", "java", "kotlin", "rust", "php", "csharp", "swift"])
def test_the_scan_masks_a_file_once_for_its_symbols_and_its_hashes(tmp_path, monkeypatch, language):
    """The languages whose symbols the scan reads from mask_source(content, language) hand that text to
    function_hashes, which then masks nothing again; the records are those of function_hashes over the code"""
    _grammar(language)
    rel, name, code = SAMPLES[language]
    expected = _entry(tmp_path / "plain", language, rel, code)["content_hashes"]

    def refuse(*args, **kwargs):
        raise AssertionError("masked again")

    monkeypatch.setattr(content_hash, "_masked_lines", refuse)
    assert _entry(tmp_path / "once", language, rel, code)["content_hashes"] == expected
