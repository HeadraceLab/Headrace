"""The second parse of a C# file with its preprocessor directive lines blanked (ts_directives).

- A preprocessor directive inside an expression (an #if in the middle of a condition, between the arms of a switch
  expression) gives the C# grammar errors that span lines, so the function that holds it is unread. When the first
  report leaves a declared function of a C# file unread and the file has a directive line (by mask_source: an #if
  inside a string or a comment is none), the copy of the source with each directive line replaced by spaces (same
  offsets, same line numbers) is parsed once more, through the same worker path, time limit and trust rule.
- The merge goes one way: a measurement of the first parse is kept as it is; an unread function takes the second
  parse's measurement when it has one. The unread count, the reason and the warning follow from the merged result.
- No second parse when nothing is unread, without a directive line, after a failed first parse, for a file over the
  size limit, or for another language. A second parse that fails leaves the first result as it is.
- A second-parse record is used only when every conditional group (#if ... #endif) with a directive line inside the
  record's lines lies wholly inside them and each of its branches is balanced in braces: blanking runs the branches
  together, so a group whose branches open or close the function's braces would give a wrong length.
"""
import os
import uuid

import pytest

from headrace import tree_sitter_parser
from headrace.scanning import ProjectScanning
from headrace.tree_sitter_parser import declared_function_report
from headrace.ts_directives import blank_directives
from headrace.ts_languages import TSFileResult
from headrace.ts_worker import TIMED_OUT, WORKER_FAILED, TreeSitterFailure

import _cache_tokens

# The smallest example (proofs/deps/worse_if_in_expression.cs): F is unread with tree-sitter-c-sharp 0.24.0
IF_IN_CONDITION = """class A
{
    void E() { }
    void F(object o)
    {
        if (o != null
#if X
            && o != this
#endif
            )
        {
            E();
        }
    }
}
"""
# G is unread with tree-sitter-c-sharp 0.23.5 and 0.24.0
IF_IN_SWITCH = """class A
{
    int G(int k)
    {
        return k switch
        {
            1 => 10,
#if X
            2 => 20,
#endif
            _ => 0,
        };
    }
    void H() { }
}
"""
# Unbalanced branches: each #if branch opens a function, one closing brace is shared
SHARED_BODY = """class C
{
#if A
    void F(int a) {
#else
    void F(long a) {
#endif
        x();
    }
    void G() { }
}
"""
SHARED_IF = """class C
{
    void H()
    {
#if A
        if (x) {
#else
        if (y) {
#endif
            z();
        }
    }
}
"""
# Each branch opens a different function and closes it in a group of its own: the copy reads without errors
CROSSED = """class C
{
#if A
    void F() {
#else
    void G() {
#endif
        x();
#if A
    }
#else
    }
#endif
    void K(object o) { if (o != null
#if X
      && o != this
#endif
      ) { } }
}
"""
IN_STRING_AND_COMMENT = '''class A
{
    string S = @"
#if X
";
    /*
#if Y
    */
    void F() { }
}
'''


@pytest.fixture
def grammar(monkeypatch):
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)
    pytest.importorskip("tree_sitter")
    pytest.importorskip("tree_sitter_c_sharp")
    if "c_sharp" not in tree_sitter_parser.get_tree_sitter_parser().get_supported_languages():
        pytest.skip("the tree-sitter grammar for C# cannot be loaded")
    return tree_sitter_parser.get_tree_sitter_parser()


class _Counting:
    """The real parser, counting its parses; second, when given, answers every parse after the first"""

    def __init__(self, inner, second=None):
        self.inner, self.second, self.contents = inner, second, []

    def __getattr__(self, name):
        return getattr(self.inner, name)

    def parse_file(self, path, content):
        self.contents.append(content)
        if self.second is not None and len(self.contents) > 1:
            return self.second(path, content)
        return self.inner.parse_file(path, content)


class _Fake:
    """A parser stand-in whose first parse gives no record (or raises the failure) and whose later parses give the
    records it was made with"""

    def __init__(self, language="c_sharp", records=(), failure=None):
        self.language, self.records, self.failure, self.contents = language, list(records), failure, []

    def supports_file(self, path):
        return True

    def parse_file(self, path, content):
        self.contents.append(content)
        if self.failure:
            raise TreeSitterFailure(self.failure)
        records = self.records if len(self.contents) > 1 else []
        return TSFileResult(path=path, language=self.language, functions=[dict(r) for r in records])


def _declared(code):
    from headrace.csharp_symbols import csharp_symbols
    return [(f.name, f.line) for f in csharp_symbols(code).functions]


def _report(code, parser):
    return declared_function_report("a.cs", code, _declared(code), parser)


def _record(name, line, length):
    return {"name": name, "type": "function", "line": line, "end_line": line + length - 1, "length": length}


def test_the_smallest_example_is_measured(grammar):
    assert _report(IF_IN_CONDITION, grammar) == ({("E", 3): (1, 0, 1), ("F", 4): (11, 0, 11)}, None, 0)


def test_a_switch_expression_with_an_if_between_its_arms_is_measured(grammar):
    parser = _Counting(grammar)
    assert _report(IF_IN_SWITCH, parser) == ({("G", 3): (11, 0, 11), ("H", 14): (1, 0, 1)}, None, 0)
    assert len(parser.contents) == 2 and parser.contents[1] == blank_directives(IF_IN_SWITCH)


def test_a_measurement_of_the_first_parse_is_kept(grammar):
    def longer(path, content):  # every record of the second parse five lines longer
        result = grammar.parse_file(path, content)
        result.functions = [dict(r, length=r["length"] + 5, end_line=r["end_line"] + 5) for r in result.functions]
        return result
    parser = _Counting(grammar, second=longer)
    details, reason, unread = _report(IF_IN_SWITCH, parser)
    assert len(parser.contents) == 2
    assert (details, reason, unread) == ({("G", 3): (16, 0, 16), ("H", 14): (1, 0, 1)}, None, 0)


def test_the_copy_keeps_offsets_and_lines():
    copy = blank_directives(IF_IN_SWITCH)
    assert len(copy) == len(IF_IN_SWITCH) and copy.count("\n") == IF_IN_SWITCH.count("\n")
    assert "#" not in copy and copy.replace(" ", "") == IF_IN_SWITCH.replace("#if X", "").replace(
        "#endif", "").replace(" ", "")
    wide = "class A {\n#region été\n}\n"
    assert len(blank_directives(wide).encode("utf-8")) == len(wide.encode("utf-8"))


def test_an_if_inside_a_verbatim_string_or_a_comment_is_not_blanked():
    assert blank_directives(IN_STRING_AND_COMMENT) == IN_STRING_AND_COMMENT
    parser = _Fake()  # every declared function unread
    assert _report(IN_STRING_AND_COMMENT, parser)[1:] == (tree_sitter_parser.UNREADABLE, 1)
    assert len(parser.contents) == 1


def test_an_unread_csharp_function_with_a_directive_line_is_parsed_again():
    parser = _Fake()
    assert _report(IF_IN_SWITCH, parser) == ({}, tree_sitter_parser.UNREADABLE, 2)
    assert parser.contents == [IF_IN_SWITCH, blank_directives(IF_IN_SWITCH)]


def test_no_second_parse_when_nothing_is_unread(grammar):
    code = "class A\n{\n#if X\n    void E() { }\n#endif\n}\n"
    parser = _Counting(grammar)
    assert _report(code, parser) == ({("E", 4): (1, 0, 1)}, None, 0) and len(parser.contents) == 1


def test_no_second_parse_without_a_directive_line():
    parser = _Fake()
    code = IF_IN_SWITCH.replace("#if X\n", "\n").replace("#endif\n", "\n")
    assert _report(code, parser)[1:] == (tree_sitter_parser.UNREADABLE, 2) and len(parser.contents) == 1


def test_no_second_parse_after_a_failed_first_parse():
    parser = _Fake(failure=TIMED_OUT)
    assert _report(IF_IN_SWITCH, parser) == ({}, TIMED_OUT, 0) and len(parser.contents) == 1


def test_no_second_parse_over_the_size_limit(monkeypatch):
    monkeypatch.setenv("HEADRACE_TREE_SITTER_MAX_KB", "0.05")
    parser = _Fake()
    assert _report(IF_IN_SWITCH, parser) == ({}, tree_sitter_parser.TOO_LARGE, 0) and parser.contents == []


def test_no_second_parse_for_another_language():
    parser = _Fake(language="swift")
    code = "func g() {\n#if X\n    a()\n#endif\n}\n"
    report = declared_function_report("a.swift", code, [("g", 1)], parser)
    assert report == ({}, tree_sitter_parser.UNREADABLE, 1) and len(parser.contents) == 1


@pytest.mark.parametrize("second", [
    lambda path, content: (_ for _ in ()).throw(TreeSitterFailure(TIMED_OUT)),
    lambda path, content: (_ for _ in ()).throw(TreeSitterFailure(WORKER_FAILED)),
    lambda path, content: None,
], ids=["timed-out", "worker-failed", "no-result"])
def test_a_failed_second_parse_leaves_the_first_result(grammar, second):
    parser = _Counting(grammar, second=second)
    assert _report(IF_IN_SWITCH, parser) == ({("H", 14): (1, 0, 1)}, tree_sitter_parser.UNREADABLE, 1)
    assert len(parser.contents) == 2


@pytest.mark.parametrize("code, right", [
    (SHARED_BODY, {("F", 4): 6, ("F", 6): 4, ("G", 10): 1}),
    (SHARED_IF, {("H", 3): 10}),
    (CROSSED, {("F", 4): 7, ("G", 6): 7, ("K", 14): 5}),
])
def test_unbalanced_branches_are_never_measured_wrongly(grammar, code, right):
    details, _, _ = _report(code, grammar)
    for key, value in details.items():
        assert value[0] == right[key], key


def test_crossed_groups_leave_their_functions_unread(grammar):
    """The copy of CROSSED reads without errors: the directive rule, not the grammar, refuses F and G"""
    assert _report(CROSSED, grammar) == ({("K", 14): (5, 0, 5)}, tree_sitter_parser.UNREADABLE, 2)


@pytest.mark.parametrize("code, record, kept", [
    # the group lies wholly inside the record and its branch holds no brace
    (IF_IN_SWITCH, _record("G", 3, 11), True),
    # the record ends inside the group
    (IF_IN_SWITCH, _record("G", 3, 6), False),
    # the record starts inside the group
    ("class A\n{\n#if X\n    void G() {\n#endif\n    }\n}\n", _record("G", 4, 3), False),
    # a branch of the group inside the record opens a brace it does not close
    ("class A\n{\n    void G() {\n#if X\n        if (a) {\n#endif\n        }\n    }\n}\n", _record("G", 3, 6), False),
    # the record holds only the #else line of a group
    ("class A\n{\n#if X\n    void G() {\n#else\n    }\n#endif\n}\n", _record("G", 4, 3), False),
    # an #if without its #endif
    ("class A\n{\n    void G() {\n#if X\n        a();\n    }\n}\n", _record("G", 3, 4), False),
    # an #endif without its #if
    ("class A\n{\n    void G() {\n        a();\n#endif\n    }\n}\n", _record("G", 3, 4), False),
    # an #elif is a branch: the #if branch opens a brace, the #elif branch closes it
    ("class A\n{\n    void G() {\n#if X\n        if (a) {\n#elif Y\n        }\n#endif\n    }\n}\n",
     _record("G", 3, 7), False),
    # a branch that closes a brace before it opens one
    ("class A\n{\n    void G() {\n        if (a) {\n#if X\n        } else {\n#endif\n        }\n    }\n}\n",
     _record("G", 3, 7), False),
    # a group enclosing the record
    ("class A\n{\n#if X\n    void G() {\n    }\n#endif\n}\n", _record("G", 4, 2), True),
])
def test_the_directive_rule(code, record, kept):
    parser = _Fake(records=[record])
    details = declared_function_report("a.cs", code, [("G", record["line"])], parser)[0]
    assert len(parser.contents) == 2 and (("G", record["line"]) in details) == kept


def test_the_caches_hold_the_merged_result(tmp_path, grammar):
    root = tmp_path / "proj"
    (root / ".headrace").mkdir(parents=True)
    (root / "App.csproj").write_text('<Project Sdk="Microsoft.NET.Sdk"></Project>\n', encoding="utf-8")
    # a content of this test alone: the scan's caches of other tests do not hold it
    (root / "A.cs").write_text(IF_IN_SWITCH + f"// {uuid.uuid4()}\n", encoding="utf-8")
    os.utime(root / "A.cs", (1_000_000_000, 1_000_000_000))  # well in the past: reused from the caches
    parses = []
    real = grammar.parse_file  # on the scan's parser itself: an earlier test may leave one on the instance
    own = vars(grammar).get("parse_file")
    grammar.parse_file = lambda *a: parses.append(a) or real(*a)
    try:
        for run in range(2):
            project_map = ProjectScanning(root, "csharp", gitignore=None).project_map
            entry = next(e for e in project_map["files"] if e["path"] == "A.cs")
            assert entry["function_lines"] == {"G": 11, "H": 1} and not entry.get("warning")
            assert len(parses) == 2, run  # the cold run parses twice, the warm run not at all
    finally:
        if own is None:
            del grammar.parse_file
        else:
            grammar.parse_file = own
    entry = next(e for e in ProjectScanning(root, "csharp", gitignore=None).scan_parallel()["files"]
                 if e["path"] == "A.cs")
    assert entry["function_lines"] == {"G": 11, "H": 1} and not entry.get("warning")


def test_a_timed_out_second_parse_costs_one_time_limit_over_repeated_requests(grammar):
    """The worker remembers a failed parse under (path, content) and forgets the path's entries when a parse of the
    path succeeds: the copy has a path of its own, so the first parse's success does not forget its failure"""
    import json

    from headrace.ts_worker import TreeSitterWorker
    worker, timed = TreeSitterWorker(), []
    real, copy = worker._request, blank_directives(IF_IN_SWITCH)

    def request(slot, data, timeout, limit, cap):  # the copy's parse times out, at once (cap: the answer's limit)
        if json.loads(data)["content"] == copy:
            timed.append(1)
            raise TreeSitterFailure(TIMED_OUT, "tree-sitter exceeded the time limit")
        return real(slot, data, timeout, limit, cap)

    worker._request = request
    parser = tree_sitter_parser.TreeSitterParser()
    parser._worker = worker
    try:
        for _ in range(3):
            assert _report(IF_IN_SWITCH, parser) == ({("H", 14): (1, 0, 1)}, tree_sitter_parser.UNREADABLE, 1)
    finally:
        worker.shutdown()
    assert len(timed) == 1


def test_the_changelog_says_what_the_second_parse_changes():
    """The second parse changes the lengths, unread counts and warnings C# entries hold"""
    from pathlib import Path

    changelog = (Path(__file__).resolve().parents[1] / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    entry = next(line for line in changelog.splitlines() if line.startswith("- C# function length with tree-sitter: a"))
    assert "on the 1,212 C# files of our test corpora, tree-sitter-c-sharp 0.24.0" in entry
    assert entry.endswith("The scan cache formats moved on, so the first scan after the upgrade parses every file "
                          "again.")


def test_the_readme_and_config_describe_the_second_parse():
    """The pinned sentences beside those of tests/test_csharp_docs.py (whose size is pinned)"""
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    readme, config = ((root / name).read_text(encoding="utf-8") for name in ("docs/GUIDE.md", "CONFIG.md"))
    assert ("a declaration whose alternative heads or bodies sit in different `#if` branches, or that an `#if` group "
            "crosses at its start or end, stays unread.") in readme
    assert ("When some functions of a C# file are unread and the file has preprocessor directive lines, the file is "
            "parsed a second time with each directive line blanked, and an unread function that parse reads gets its "
            "length, unless an `#if` group has a directive line inside the function without lying wholly inside it or "
            "has a branch whose braces do not balance; the lengths of the first parse stay as they are.") in config

def test_a_cache_written_before_the_second_parse_is_not_reused(tmp_path, grammar):
    """A cache an earlier program wrote holds the C# entries of the first parse alone (G unread, the warning)"""
    root = tmp_path / "proj"
    (root / ".headrace").mkdir(parents=True)
    (root / "App.csproj").write_text('<Project Sdk="Microsoft.NET.Sdk"></Project>\n', encoding="utf-8")
    (root / "A.cs").write_text(IF_IN_SWITCH + f"// {uuid.uuid4()}\n", encoding="utf-8")
    os.utime(root / "A.cs", (1_000_000_000, 1_000_000_000))
    with pytest.MonkeyPatch.context() as mp:
        _cache_tokens.another_program(mp)
        mp.setattr(tree_sitter_parser, "directive_details", lambda *a: {})
        for project_map in (ProjectScanning(root, "csharp", gitignore=None).project_map,
                            ProjectScanning(root, "csharp", gitignore=None).scan_parallel()):
            entry = next(e for e in project_map["files"] if e["path"] == "A.cs")
            assert entry["function_lines"] == {"G": 0, "H": 1} and entry.get("warning")  # G unread
    for project_map in (ProjectScanning(root, "csharp", gitignore=None).project_map,
                        ProjectScanning(root, "csharp", gitignore=None).scan_parallel()):
        entry = next(e for e in project_map["files"] if e["path"] == "A.cs")
        assert entry["function_lines"] == {"G": 11, "H": 1} and not entry.get("warning")
