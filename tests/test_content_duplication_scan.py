"""Design tests B-5 and B-13: the check-time records equal the scan's, and a scan followed by a check reports a copy,
in all twelve languages

Without the tree-sitter extra only Python functions have a measured range: the other languages then record nothing on
either side and list the body check's note, which these tests assert instead of skipping.
"""
import pytest

from headrace import Headrace, tree_sitter_parser
from headrace.checkers.duplication import DuplicationChecker
from headrace.content_hash import MAX_CONTENT_HASHES

RULES = "duplication:\n  content:\n    min_lines: 4\n    min_tokens: 20\n"

# language -> (extension, file head, function template, file tail); two functions per file, which differ in their
# names and in a number only, so they have one body
SOURCES = {
    "python": (".py", "", "def f{i}(a, b):\n    c = a.items[{i}] + b.count * 2\n    d = call(c, key=a)\n"
                          "    if c > d:\n        return {{'k': c, 'v': [d, 1, 2]}}\n    return d\n\n\n", ""),
    "javascript": (".js", "", "function f{i}(a, b) {{\n  const c = a.items[{i}] + b.count * 2;\n"
                              "  const d = call(c, {{ key: a }});\n  if (c > d) {{\n    return `x${{c}}`;\n  }}\n"
                              "  return d;\n}}\n", ""),
    "typescript": (".ts", "", "function f{i}(a: A, b: B): number {{\n  const c = a.items[{i}] + b.count * 2;\n"
                              "  const d = call(c, {{ key: a }});\n  if (c > d) {{\n    return c;\n  }}\n"
                              "  return d;\n}}\n", ""),
    "go": (".go", "package app\n\n", "func F{i}(a A, b B) int {{\n\tc := a.Items[{i}] + b.Count*2\n"
                                     "\td := call(c, Opt{{Key: a}})\n\tif c > d {{\n\t\treturn c\n\t}}\n"
                                     "\treturn d\n}}\n\n", ""),
    "java": (".java", "public class {cls} {{\n", "    int f{i}(A a, B b) {{\n        int c = a.items[{i}] + b.count * 2;\n"
                                                 "        int d = call(c, a);\n        if (c > d) {{\n"
                                                 "            return new ArrayList<>(c).size();\n        }}\n"
                                                 "        return d;\n    }}\n", "}}\n"),
    "kotlin": (".kt", "package app\n\n", "fun f{i}(a: A, b: B): Int {{\n    val c = a.items[{i}] + b.count * 2\n"
                                         "    val d = call(c, a)\n    if (c > d) {{\n        return listOf(c).size\n"
                                         "    }}\n    return d\n}}\n\n", ""),
    "rust": (".rs", "", "pub fn f{i}(a: &A, b: &B) -> i32 {{\n    let c = a.items[{i}] + b.count * 2;\n"
                        "    let d = call(c, a);\n    if c > d {{\n        assert_eq!(c, d);\n    }}\n    d\n}}\n\n", ""),
    "php": (".php", "<?php\n\n", "function f{i}($a, $b) {{\n    $c = $a->items[{i}] + $b->count * 2;\n"
                                 "    $d = call($c, $a);\n    if ($c > $d) {{\n        return 'x';\n    }}\n"
                                 "    return $d;\n}}\n\n", ""),
    "csharp": (".cs", "namespace App;\n\npublic class {cls}\n{{\n", "    public int F{i}(A a, B b)\n    {{\n"
                                                                  "        var c = a.Items[{i}] + b.Count * 2;\n"
                                                                  "        var d = Call(c, key: a);\n"
                                                                  "        if (c > d)\n        {{\n"
                                                                  "            return new List<int>(c).Count;\n"
                                                                  "        }}\n        return d;\n    }}\n", "}}\n"),
    "swift": (".swift", "", "func f{i}(a: A, b: B) -> Int {{\n    let c = a.items[{i}] + b.count * 2\n"
                            "    let d = call(c, key: a)\n    if c > d {{\n        return \"x\\(c)\".count\n    }}\n"
                            "    return d\n}}\n\n", ""),
    "cpp": (".cpp", "", "int f{i}(const A& a, B* b) {{\n    int c = a.items[{i}] + b->count * 2;\n    int d = call(c, a);\n"
                        "    if (c > d) {{\n        return std::make_unique<C>(c)->size();\n    }}\n    return d;\n}}\n\n", ""),
    "r": (".R", "", "f{i} <- function(a, b) {{\n  c <- a$items[[{i}]] + b$count * 2\n  d <- call_it(c, key = a)\n"
                    "  if (c > d) {{\n    return(list(k = c))\n  }}\n  d\n}}\n\n", ""),
}


def source(language, cls, numbers):
    extension, head, template, tail = SOURCES[language]
    return (head.format(cls=cls) + "".join(template.format(i=i) for i in numbers)
            + tail.format(cls=cls))


def path_of(language, stem):
    return f"src/{stem}{SOURCES[language][0]}"


def measurable(language):
    """Whether this environment measures the language's functions (Python and R always, R by Headrace's own reader; the
    others with tree-sitter)"""
    if language in ("python", "r"):
        return True
    return tree_sitter_parser.function_lengths_unavailable(path_of(language, "A"), source(language, "A", (0,))) is None


def project(tmp_path, language, files):
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text(RULES, encoding="utf-8")
    for rel, text in files.items():
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return Headrace(str(tmp_path), language=language)


def check_time_records(language, rel, code):
    # the thresholds of RULES, which the scan hashes at (decisions, Addendum 6)
    result = DuplicationChecker(language, {"content": {"min_lines": 4, "min_tokens": 20}})._content_records(
        code, rel, None, None, None)
    return [] if result is None else result.records


# ---------- B-5 ----------

@pytest.mark.parametrize("language", list(SOURCES))
def test_check_time_records_equal_the_scans(tmp_path, language):
    files = {path_of(language, "A"): source(language, "A", (0, 1)), path_of(language, "B"): source(language, "B", (2,))}
    guard = project(tmp_path, language, files)
    entries = {entry["path"]: entry for entry in guard.scan_project()["files"]}
    for rel, code in files.items():
        scanned = entries[rel].get("content_hashes") or []
        assert check_time_records(language, rel, code) == scanned, rel
        assert bool(scanned) is measurable(language), rel


DOCUMENTED = '''def {name}(a, b):
    """{doc}"""
    c = a.items[0] + b.count * 2
    d = call(c, key=a)
    if c > d:
        return {{'k': c, 'v': [d, 1, 2]}}
    return d
'''


def test_check_time_records_leave_python_docstrings_out_as_the_scan_does(tmp_path):
    code = DOCUMENTED.format(name="load", doc="Load the items of a, as many as b counts")
    guard = project(tmp_path, "python", {"src/a.py": code})
    scanned = next(entry for entry in guard.scan_project()["files"] if entry["path"] == "src/a.py")["content_hashes"]
    assert len(scanned) == 1 and check_time_records("python", "src/a.py", code) == scanned


def test_two_functions_that_differ_in_their_docstrings_alone_pair_at_check_time():
    code = (DOCUMENTED.format(name="load", doc="Load the items")
            + "\n\n" + DOCUMENTED.format(name="fetch", doc="Fetch the items\n\n    of a, the long way round"))
    found = DuplicationChecker("python", {"content": {"min_lines": 4, "min_tokens": 20}}).check_content(
        code, {"files": []}, "src/a.py")
    assert [v.message.split(" has the same body as ")[1] for v in found] == ["'fetch' in src/a.py:10",
                                                                             "'load' in src/a.py:1"]


def test_a_file_over_the_record_bound_is_cut_at_the_same_record_on_both_sides(tmp_path):
    count = MAX_CONTENT_HASHES + 1
    code = "".join(f"def f{i}(a, b):\n    c = a.items[{i}] + b.count\n    d = call(c, key=a)\n"
                   f"    return [c, d, a, b]\n\n" for i in range(count))
    guard = project(tmp_path, "python", {"src/many.py": code})
    entry = next(item for item in guard.scan_project()["files"] if item["path"] == "src/many.py")
    records = check_time_records("python", "src/many.py", code)
    assert len(records) == MAX_CONTENT_HASHES and records == entry["content_hashes"]
    assert entry["content_hashes_truncated"] is True and records[-1][0] == f"f{MAX_CONTENT_HASHES - 1}"


# ---------- B-13 ----------

@pytest.mark.parametrize("language", list(SOURCES))
def test_a_scan_then_a_check_reports_the_copy(tmp_path, language):
    files = {path_of(language, "A"): source(language, "A", (0,)), path_of(language, "B"): source(language, "B", (7,))}
    guard = project(tmp_path, language, files)
    guard.scan_project()
    result = guard.check_file(path_of(language, "A"))
    found = [v.message for v in result.violations if v.type == "duplicate_content"]
    if measurable(language):
        assert len(found) == 1 and f"in {path_of(language, 'B')}:" in found[0], found
        assert {v.severity for v in result.violations if v.type == "duplicate_content"} == {"info"}
        assert not [note for note in result.skipped_checks if note.startswith("duplicate bodies")]
    else:
        assert found == []
        assert [note for note in result.skipped_checks if note.startswith("duplicate bodies for ")], language
