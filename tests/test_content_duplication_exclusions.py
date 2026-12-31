"""The function body check, B-3: exclusions (sizes, ignore, names, test code, vendored, generated and
declaration files) and the wiring of the check.

Split out of tests/test_content_duplication.py.
"""
import ast

import pytest

from headrace.content_hash import python_ranges

from _content_duplication import PY, JS, py_code, py_entry, entry, check, messages, CPP


# ---------- B-3 exclusions and wiring ----------

def test_below_min_lines_on_either_side_takes_no_part():
    long_copy = py_code("copy").replace("    total = 0\n", "    total = 0\n\n\n\n")  # 14 lines, the same body
    assert len(check("src/a.py", py_code("total_size"), [py_entry("src/b.py", long_copy)])) == 1
    assert check("src/a.py", py_code("total_size"), [py_entry("src/b.py", long_copy)], {"min_lines": 12}) == []
    assert check("src/b.py", long_copy, [py_entry("src/a.py", py_code("total_size"))], {"min_lines": 12}) == []
    assert len(check("src/b.py", long_copy, [py_entry("src/a.py", py_code("total_size"))], {"min_lines": 11})) == 1


def test_below_min_tokens_takes_no_part():
    files = [py_entry("src/b.py", py_code("copy"))]
    assert len(check("src/a.py", py_code("total_size"), files, {"min_tokens": 52})) == 1
    assert check("src/a.py", py_code("total_size"), files, {"min_tokens": 53}) == []


def cpp_case(checked_name, partner_name):
    checked = CPP.format(name=checked_name.split("::")[-1] if "::" in checked_name else checked_name)
    partner = CPP.format(name=partner_name.split("::")[-1])
    files = [entry("src/b.cc", partner, "cpp", [(partner_name, 1, 11)])]
    return checked, files


@pytest.mark.parametrize("pattern", ["draw", "app::Widget::draw", "app::*::draw", "d*"])
def test_ignore_matches_the_recorded_name_or_its_short_name(pattern):
    code, files = cpp_case("app::Widget::draw", "app::Gadget::render")
    ranges = [("app::Widget::draw", 1, 11)]
    assert len(check("src/a.cc", code, files, language="cpp", ranges=ranges)) == 1
    assert check("src/a.cc", code, files, {"ignore": [pattern]}, language="cpp", ranges=ranges) == []
    # The pattern leaves the partner out too: the other side reports nothing
    back = [entry("src/a.cc", code, "cpp", ranges)]
    assert check("src/b.cc", CPP.format(name="render"), back, {"ignore": [pattern]}, language="cpp",
                 ranges=[("app::Gadget::render", 1, 11)]) == []


def test_ignore_matches_test_and_destructor_names():
    code = CPP.format(name="~Widget")
    files = [entry("src/b.cc", CPP.format(name="~Gadget"), "cpp", [("Gadget::~Gadget", 1, 11)])]
    assert len(check("src/a.cc", code, files, language="cpp", ranges=[("Widget::~Widget", 1, 11)])) == 1
    assert check("src/a.cc", code, files, {"ignore": ["~Widget", "~Gadget"]}, language="cpp",
                 ranges=[("Widget::~Widget", 1, 11)]) == []
    files = [entry("src/b.cc", CPP.format(name="Name"), "cpp", [("Suite.Name", 1, 11)])]
    assert len(check("src/a.cc", CPP.format(name="Run"), files, language="cpp", ranges=[("Run", 1, 11)])) == 1
    for pattern in ("Name", "Suite.Name"):
        assert check("src/a.cc", CPP.format(name="Run"), files, {"ignore": [pattern]}, language="cpp",
                     ranges=[("Run", 1, 11)]) == []


def test_ignore_is_case_sensitive_except_for_php():
    code, files = cpp_case("app::Widget::draw", "app::Gadget::render")
    assert len(check("src/a.cc", code, files, {"ignore": ["DRAW"]}, language="cpp",
                     ranges=[("app::Widget::draw", 1, 11)])) == 1
    php = ("<?php\nfunction draw($items, $limit) {\n    $total = 0;\n    foreach ($items as $item) {\n"
           "        if ($item->hidden) { continue; }\n        $total += $item->size * 2;\n"
           "        if ($total > $limit) { return $total; }\n        log_it($item, $total);\n    }\n"
           "    return $total;\n}\n")
    files = [entry("src/b.php", php.replace("draw(", "paint("), "php", [("paint", 2, 10)])]
    assert len(check("src/a.php", php, files, language="php", ranges=[("draw", 2, 10)])) == 1
    assert check("src/a.php", php, files, {"ignore": ["DRAW", "PAINT"]}, language="php",
                 ranges=[("draw", 2, 10)]) == []


def test_two_functions_of_one_name_in_one_file_never_pair():
    code = ("class Local:\n" + PY.format(name="upload").replace("\n", "\n    ").rstrip() + "\n\n"
            "class Remote:\n" + PY.format(name="upload").replace("\n", "\n    ").rstrip() + "\n")
    code = code.replace("class Local:\ndef", "class Local:\n    def").replace("class Remote:\ndef",
                                                                              "class Remote:\n    def")
    assert check("src/a.py", code, []) == []
    found = check("src/a.py", code, [py_entry("src/b.py", py_code("upload"))])
    assert messages(found) == [
        "function 'upload' (lines 2-12, 11 lines) has the same body as 'upload' in src/b.py:1",
        "function 'upload' (lines 15-25, 11 lines) has the same body as 'upload' in src/b.py:1",
    ]
    # The other file's copy pairs with both
    assert messages(check("src/b.py", py_code("upload"), [py_entry("src/a.py", code)])) == [
        "function 'upload' (lines 1-11, 11 lines) has the same body as 'upload' in src/a.py:2, 'upload' in "
        "src/a.py:15"]


def test_test_files_and_test_functions_take_no_part_by_default():
    copy = py_code("copy")
    for path in ("tests/test_b.py", "src/b_test.py", "src/test_b.py"):
        assert check("src/a.py", py_code("total_size"), [py_entry(path, copy)]) == [], path
    assert check("tests/test_a.py", py_code("total_size"), [py_entry("src/b.py", copy)]) == []
    rust = ("fn total(items: &[Item], limit: u32) -> u32 {\n    let mut total = 0;\n    for item in items {\n"
            "        if item.hidden { continue; }\n        total += item.size * 2;\n"
            "        if total > limit { return total; }\n        log(item, total);\n    }\n    total\n}\n")
    marked = entry("src/b.rs", rust, "rust", [("total", 1, 10)], tests=frozenset({("total", 1)}))
    assert marked["content_hashes"][0][-1] == "test"
    assert check("src/a.rs", rust, [marked], language="rust", ranges=[("total", 1, 10)]) == []
    plain = entry("src/b.rs", rust, "rust", [("total", 1, 10)])
    assert len(check("src/a.rs", rust, [plain], language="rust", ranges=[("total", 1, 10)])) == 1
    # A function the checked file's recognizer marks as a test takes no part either
    assert check("src/a.rs", rust, [plain], language="rust", ranges=[("total", 1, 10)],
                 tests=frozenset({("total", 1)})) == []


def test_include_tests_pairs_test_functions_with_test_functions_only():
    copy = py_code("copy")
    files = [py_entry("src/b.py", copy), py_entry("tests/test_b.py", copy)]
    found = check("tests/test_a.py", py_code("total_size"), files, {"include_tests": True})
    assert messages(found) == ["function 'total_size' (lines 1-11, 11 lines) has the same body as 'copy' in "
                               "tests/test_b.py:1"]
    found = check("src/a.py", py_code("total_size"), files, {"include_tests": True})
    assert messages(found) == ["function 'total_size' (lines 1-11, 11 lines) has the same body as 'copy' in "
                               "src/b.py:1"]


def test_vendored_and_example_copies_give_no_finding_on_either_side():
    code, files = cpp_case("app::Widget::draw", "app::Gadget::render")
    files[0]["vendored"] = True
    assert check("src/a.cc", code, files, language="cpp", ranges=[("app::Widget::draw", 1, 11)]) == []
    assert check("third_party/lib/a.cc", code, [entry("src/b.cc", CPP.format(name="render"), "cpp",
                                                      [("app::Gadget::render", 1, 11)])],
                 language="cpp", ranges=[("app::Widget::draw", 1, 11)]) == []
    copy = py_code("copy")
    assert check("src/a.py", py_code("total_size"), [py_entry("examples/b.py", copy)]) == []
    assert check("examples/b.py", copy, [py_entry("src/a.py", py_code("total_size"))]) == []
    # A deeper samples directory is ordinary source (decisions, Addendum 3)
    assert len(check("src/a.py", py_code("total_size"), [py_entry("org/acme/samples/b.py", copy)])) == 1


def test_generated_and_declaration_files_take_no_part():
    copy = py_code("copy")
    assert check("src/a.py", py_code("total_size"), [py_entry("src/b.py", copy, generated=True)]) == []
    assert check("src/a.py", py_code("total_size"), [py_entry("src/b.py", copy)], generated=True) == []
    assert check("src/a.pyi", py_code("total_size"), [py_entry("src/b.py", copy)]) == []
    assert check("src/a.py", py_code("total_size"), [py_entry("src/b.pyi", copy)]) == []
    js = JS.format(name="totalSize")
    assert check("web/a.ts", js, [entry("web/b.d.ts", js, "typescript", [("totalSize", 1, 11)])],
                 language="typescript", ranges=[("totalSize", 1, 11)]) == []


@pytest.mark.parametrize("section, content, reports", [
    ({"enabled": False}, {"enabled": True}, True),
    ({"enabled": False}, {}, False),
    ({}, {"enabled": False}, False),
    ({}, {}, True),
])
def test_content_enabled_decides_whatever_the_name_check(section, content, reports):
    found = check("src/a.py", py_code("total_size"), [py_entry("src/b.py", py_code("copy"))], content, section=section)
    assert bool(found) is reports


@pytest.mark.parametrize("language, code, ranges", [
    ("python", py_code("total_size", "copy"), None),
    ("javascript", JS.format(name="totalSize") + "\n" + JS.format(name="copy"), [("totalSize", 1, 11),
                                                                                  ("copy", 13, 11)]),
])
def test_check_content_without_ranges_equals_it_with_ranges(language, code, ranges, monkeypatch):
    path = "src/a.py" if language == "python" else "web/a.js"
    if ranges is None:
        ranges, _ = python_ranges(ast.parse(code))
    else:
        from headrace.checkers import duplication
        monkeypatch.setattr(duplication, "measured_function_report",
                            lambda rel, text, lang: ([(name, line, lines, 0, None) for name, line, lines in ranges],
                                                     None, 0, frozenset()))
    with_ranges = check(path, code, [], language=language, ranges=ranges)
    without = check(path, code, [], language=language)
    assert messages(with_ranges) == messages(without) and len(without) == 2


def test_python_with_a_tree_equals_it_without():
    code = py_code("total_size", "copy")
    assert messages(check("src/a.py", code, [], tree=ast.parse(code))) == messages(check("src/a.py", code, []))


def test_a_python_file_that_does_not_parse_reports_nothing():
    assert check("src/a.py", "def broken(:\n", [py_entry("src/b.py", py_code("copy"))]) == []


def test_a_language_without_ranges_reports_nothing():
    assert check("src/a.zig", "fn main() void {}\n", [], language="zig") == []
