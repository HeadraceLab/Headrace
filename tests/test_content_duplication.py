"""Design tests B-1 to B-4: the duplicate body check over hand-built scan entries (design section 5)

The entries are built with content_hash.function_hashes, as the scan builds them; the checked file's records are
worked out by DuplicationChecker.check_content from its code. Languages other than Python get their ranges passed in,
so these tests need no tree-sitter.
"""
import pytest

from headrace.checkers.duplication import DuplicationChecker

from _content_duplication import (PY, PY_RENAMED, PY_OTHER, JS, GO, SUGGESTION, py_code, py_entry, ranges_of, entry,
                                  check, messages, CPP)


# ---------- B-1 pairing ----------

def test_a_copy_in_another_file_is_reported_with_its_place():
    found = check("src/a.py", py_code("total_size"), [py_entry("src/b.py", py_code("sum_sizes", template=PY_RENAMED))])
    assert len(found) == 1
    violation = found[0]
    assert violation.type == "duplicate_content" and violation.severity == "info"
    assert violation.line == 1 and violation.file == "src/a.py"
    assert violation.message == ("function 'total_size' (lines 1-11, 11 lines) has the same body as 'sum_sizes' in "
                                 "src/b.py:1")
    assert violation.suggestion == SUGGESTION


def test_the_finding_is_symmetric():
    a, b = py_code("total_size"), py_code("helper", "sum_sizes", template=PY_RENAMED)
    assert messages(check("src/b.py", b, [py_entry("src/a.py", a)])) == [
        "function 'helper' (lines 1-11, 11 lines) has the same body as 'total_size' in src/a.py:1, 'sum_sizes' in "
        "src/b.py:13",
        "function 'sum_sizes' (lines 13-23, 11 lines) has the same body as 'total_size' in src/a.py:1, 'helper' in "
        "src/b.py:1",
    ]
    assert messages(check("src/a.py", a, [py_entry("src/b.py", b)])) == [
        "function 'total_size' (lines 1-11, 11 lines) has the same body as 'helper' in src/b.py:1, 'sum_sizes' in "
        "src/b.py:13"]


def test_partners_are_sorted_by_path_and_line_and_the_rest_are_counted():
    files = [py_entry(path, py_code("other", "copy")) for path in ("src/e.py", "src/c.py", "lib/z.py")]
    found = check("src/a.py", py_code("total_size"), files)
    assert messages(found) == [
        "function 'total_size' (lines 1-11, 11 lines) has the same body as 'other' in lib/z.py:1, 'copy' in "
        "lib/z.py:13, 'other' in src/c.py:1 and others (6 in all)"]


def test_three_partners_are_listed_without_a_tail():
    files = [py_entry(path, py_code("copy")) for path in ("src/b.py", "src/c.py", "src/d.py")]
    assert messages(check("src/a.py", py_code("total_size"), files)) == [
        "function 'total_size' (lines 1-11, 11 lines) has the same body as 'copy' in src/b.py:1, 'copy' in "
        "src/c.py:1, 'copy' in src/d.py:1"]


def test_two_functions_of_one_file_pair():
    code = py_code("total_size", "unrelated", "sum_sizes", template=PY) .replace(
        PY.format(name="unrelated"), PY_OTHER.format(name="unrelated"))
    found = check("src/a.py", code, [])
    assert [(violation.line, violation.message) for violation in found] == [
        (1, "function 'total_size' (lines 1-11, 11 lines) has the same body as 'sum_sizes' in src/a.py:24"),
        (24, "function 'sum_sizes' (lines 24-34, 11 lines) has the same body as 'total_size' in src/a.py:1"),
    ]


def test_different_bodies_do_not_pair():
    assert check("src/a.py", py_code("total_size"), [py_entry("src/b.py", py_code("f", template=PY_OTHER))]) == []


def test_the_checked_files_own_entry_is_not_a_partner():
    stale = py_entry("src/a.py", py_code("old_name"))
    assert check("src/a.py", py_code("total_size"), [stale]) == []
    # The stale entry of the checked file holds a copy of a function that is gone now: nothing is reported
    assert check("src/a.py", py_code("g", template=PY_OTHER), [stale, py_entry("src/b.py", py_code("copy"))]) == []


@pytest.mark.parametrize("junk", [
    "not a list",
    [["f", "x", None]],
    [["f", 1, 11]],
    [["f", 1, 11, 52, "zz" * 16]],
    [["f", 1, 11, 52, "AB" * 16]],
    [["f", 1, 11, 52, "ab" * 15]],
    [["f", True, 11, 52, "ab" * 16]],
    [["f", 1, 11, 52.0, "ab" * 16]],
    [[3, 1, 11, 52, "ab" * 16]],
    [["f", 1, 11, 52, "ab" * 16, "tests"]],
    [["f", 1, 11, 52, "ab" * 16, "test", "x"]],
    [None, 5, {"f": 1}],
])
def test_junk_records_are_skipped_without_error(junk):
    good = py_entry("src/b.py", py_code("copy"))
    digest = good["content_hashes"][0][4]
    junk = [[*item[:4], digest, *item[5:]] if isinstance(item, list) and len(item) >= 5 and item[4] == "ab" * 16
            else item for item in junk] if isinstance(junk, list) else junk
    files = [{"path": "src/j.py", "content_hashes": junk}, good, "not an entry", {"path": None}]
    found = check("src/a.py", py_code("total_size"), files)
    assert messages(found) == ["function 'total_size' (lines 1-11, 11 lines) has the same body as 'copy' in src/b.py:1"]


def test_a_valid_record_with_the_test_mark_is_read():
    good = py_entry("src/b.py", py_code("copy"))
    record = good["content_hashes"][0]
    files = [{"path": "src/r.rs", "content_hashes": [record + ["test"]]}]
    assert check("src/a.py", py_code("total_size"), files) == []  # another family
    files = [{"path": "src/c.py", "content_hashes": [record + ["test"]]}]
    assert check("src/a.py", py_code("total_size"), files) == []  # a test function
    found = check("tests/test_a.py", py_code("total_size"), files, {"include_tests": True})
    assert messages(found) == ["function 'total_size' (lines 1-11, 11 lines) has the same body as 'copy' in "
                               "src/c.py:1"]


# ---------- B-2 family ----------

def test_python_never_pairs_with_javascript():
    good = py_entry("src/b.py", py_code("copy"))
    disguised = {"path": "web/b.js", "language": "javascript", "content_hashes": good["content_hashes"]}
    assert check("src/a.py", py_code("total_size"), [disguised]) == []
    js = JS.format(name="totalSize")
    js_entry = entry("web/b.js", js, "javascript", [("totalSize", 1, 11)])
    assert check("src/a.py", py_code("total_size"), [js_entry]) == []
    assert check("web/a.js", js, [good], language="javascript", ranges=[("totalSize", 1, 11)]) == []


def test_javascript_pairs_with_typescript():
    js, ts = JS.format(name="totalSize"), JS.format(name="sumSizes")
    found = check("web/a.js", js, [entry("web/b.ts", ts, "typescript", [("sumSizes", 1, 11)])],
                  language="javascript", ranges=[("totalSize", 1, 11)])
    assert messages(found) == ["function 'totalSize' (lines 1-11, 11 lines) has the same body as 'sumSizes' in "
                               "web/b.ts:1"]
    found = check("web/b.ts", ts, [entry("web/a.js", js, "javascript", [("totalSize", 1, 11)])],
                  language="typescript", ranges=[("sumSizes", 1, 11)])
    assert messages(found) == ["function 'sumSizes' (lines 1-11, 11 lines) has the same body as 'totalSize' in "
                               "web/a.js:1"]


def test_go_files_of_one_directory_pair():
    a, b = GO.format(name="TotalSize"), GO.format(name="sumSizes")
    found = check("pkg/a.go", a, [entry("pkg/b.go", b, "go", [("sumSizes", 1, 15)])], language="go",
                  ranges=[("TotalSize", 1, 15)])
    assert messages(found) == ["function 'TotalSize' (lines 1-15, 15 lines) has the same body as 'sumSizes' in "
                               "pkg/b.go:1"]


def test_kotlin_pairs_with_java_in_one_family():
    java = ("int totalSize(List<Item> items, int limit) {\n  int total = 0;\n  Set<String> seen = new HashSet<>();\n"
            "  for (Item item : items) {\n    if (seen.contains(item.key)) { continue; }\n    seen.add(item.key);\n"
            "    total += item.size * 2;\n    if (total > limit) { return total; }\n  }\n  return total;\n}\n")
    partner = entry("src/main/java/B.java", java.replace("totalSize", "sumSizes"), "java", [("sumSizes", 1, 11)])
    found = check("src/main/java/A.java", java, [partner], language="java", ranges=[("totalSize", 1, 11)])
    assert len(found) == 1
    partner["path"] = "src/main/kotlin/B.kt"
    assert len(check("src/main/java/A.java", java, [partner], language="java", ranges=[("totalSize", 1, 11)])) == 1


# ---------- B-4 cap ----------

def twelve():
    names = [f"copy_{index:02d}" for index in range(12)]
    return py_code(*names), [py_entry("src/b.py", py_code("partner"))]


def test_twelve_paired_functions_give_ten_findings_with_a_tail():
    code, files = twelve()
    found = check("src/a.py", code, files)
    assert len(found) == 10
    assert [violation.line for violation in found] == [1 + index * 12 for index in range(10)]
    assert found[0].message == ("function 'copy_00' (lines 1-11, 11 lines) has the same body as 'copy_01' in "
                                "src/a.py:13, 'copy_02' in src/a.py:25, 'copy_03' in src/a.py:37 and others "
                                "(12 in all)")
    assert found[9].message.endswith(" and others (12 in all) (2 more functions of this file have the same body as "
                                     "others)")
    assert not any("more functions" in violation.message for violation in found[:9])


def test_max_findings_sets_the_cap():
    code, files = twelve()
    found = check("src/a.py", code, files, {"max_findings": 3})
    assert len(found) == 3
    assert found[2].message.endswith("(9 more functions of this file have the same body as others)")
    found = check("src/a.py", code, files, {"max_findings": 12})
    assert len(found) == 12 and not any("more functions" in violation.message for violation in found)


def test_a_single_more_function_reads_in_the_singular():
    code, files = twelve()
    found = check("src/a.py", code, files, {"max_findings": 11})
    assert found[-1].message.endswith("(1 more function of this file has the same body as others)")


@pytest.mark.parametrize("record, valid", [
    (["f", 1, 11, 52, "0123456789abcdef" * 2], True),
    (("f", 1, 11, 52, "0123456789abcdef" * 2, "test"), True),
    (["f", 1, 11, 52, "0123456789ABCDEF" * 2], False),
    (["f", 1, 11, 52, "0123456789abcdeg" * 2], False),
    (["f", 1, 11, 52, "0123456789abcdef" * 2 + "\n"], False),
    (["f", 1, 11, 52, "0123456789abcdef"], False),
    (["f", 1, 11, 52, "0123456789abcdef" * 2, "Test"], False),
    (["f", 1, False, 52, "0123456789abcdef" * 2], False),
    ({"f": 1}, False),
])
def test_the_record_form_is_validated(record, valid):
    from headrace.checkers.duplication import _valid_content_record
    assert _valid_content_record(record) is valid


def test_a_cpp_test_file_by_its_content_takes_no_part_and_is_read_once(monkeypatch):
    import headrace.cpp_symbols as cpp
    calls = []
    real = cpp.cpp_symbols
    monkeypatch.setattr(cpp, "cpp_symbols", lambda code: calls.append(1) or real(code))
    head = "#include <gtest/gtest.h>\n"
    code = head + CPP.format(name="draw")
    files = [entry("src/b.cc", CPP.format(name="render"), "cpp", [("render", 1, 11)])]
    checker = DuplicationChecker("cpp", {"content": {}})
    assert checker.check_content(code, {"files": files}, "src/a.cc", ranges=[("draw", 2, 11)]) == []
    assert len(calls) == 1
    calls.clear()
    checker = DuplicationChecker("cpp", {"content": {"include_tests": True}})
    assert checker.check_content(code, {"files": files}, "src/a.cc", ranges=[("draw", 2, 11)]) == []
    calls.clear()
    plain = DuplicationChecker("cpp", {"content": {}})
    assert len(plain.check_content(CPP.format(name="draw"), {"files": files}, "src/a.cc",
                                   ranges=[("draw", 1, 11)])) == 1
    assert len(calls) == 1


# ---------- review pins (rework R3) ----------

RUST = ("fn {name}(items: &[Item], limit: u32) -> u32 {{\n    let mut total = 0;\n    for item in items {{\n"
        "        if item.hidden {{ continue; }}\n        total += item.size * 2;\n"
        "        if total > limit {{ return total; }}\n        log(item, total);\n    }}\n    total\n}}\n")


def test_test_functions_of_a_source_file_do_not_pair_with_each_other_by_default():
    code = RUST.format(name="first") + "\n" + RUST.format(name="second")
    ranges, tests = [("first", 1, 10), ("second", 12, 10)], frozenset({("first", 1), ("second", 12)})
    assert check("src/lib.rs", code, [], language="rust", ranges=ranges, tests=tests) == []
    assert len(check("src/lib.rs", code, [], language="rust", ranges=ranges)) == 2
    assert len(check("src/lib.rs", code, [], {"include_tests": True}, language="rust", ranges=ranges,
                     tests=tests)) == 2


def test_a_group_with_one_frequent_name_lists_every_other_name():
    names = ["a", "a", "a", "b", "c", "d"]
    code = py_code(*names)
    found = check("src/a.py", code, [], ranges=ranges_of(code, names, 11))
    partners = [v.message.split(" has the same body as ")[1] for v in found]
    assert partners[:3] == ["'b' in src/a.py:37, 'c' in src/a.py:49, 'd' in src/a.py:61"] * 3
    assert partners[3:] == ["'a' in src/a.py:1, 'a' in src/a.py:13, 'a' in src/a.py:25 and others (5 in all)"] * 3


PHP = ("function {name}($items, $limit) {{\n    $total = 0;\n    foreach ($items as $item) {{\n"
       "        if ($item->hidden) {{ continue; }}\n        $total += $item->size * 2;\n"
       "        if ($total > $limit) {{ return $total; }}\n        log($item, $total);\n    }}\n"
       "    return $total;\n}}\n")


def test_a_file_of_the_composer_autoload_dev_paths_is_test_code_for_the_body_check():
    from headrace.php_packages import build_package_model, parse_manifest
    model = build_package_model({"": parse_manifest('{"autoload": {"psr-4": {"App\\\\": "src/"}}, '
                                                    '"autoload-dev": {"psr-4": {"App\\\\Dev\\\\": "devtools/"}}}')})
    code = "<?php\n" + PHP.format(name="total")
    ranges = [("total", 2, 10)]
    partner = entry("devtools/Copy.php", "<?php\n" + PHP.format(name="sum"), "php", [("sum", 2, 10)])
    plain = dict(partner, path="lib/Copy.php")

    def found(path, files, content=None):
        return DuplicationChecker("php", {"content": content or {}}).check_content(
            code, {"php_packages": model, "files": files}, path, ranges=ranges)

    assert found("src/A.php", [partner]) == []
    assert found("devtools/A.php", [plain]) == []
    assert len(found("src/A.php", [plain])) == 1
    assert len(found("devtools/A.php", [partner], {"include_tests": True})) == 1
