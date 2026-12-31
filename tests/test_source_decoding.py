"""Source is decoded as its language reads it (line R-F, part D, finding C05a-1; the designer's answer of 2026-12-12,
line 150, and the rulings of `repair/rf1`).

For every language but Python a source file is read by its byte-order mark (UTF-8, UTF-16, UTF-32), else as UTF-8;
bytes that are not UTF-8 are harmless in comments and strings; a file with an undecodable byte or a NUL left in code
cannot be decoded as its language reads it and is a `parse_error` (an error, 30 points, exemptible with
`enforcement.ignore_patterns`), not the `file` error and not a lenient pass. Every test names what it kills."""

import codecs

import pytest

from headrace import Headrace
from headrace.cli_commands import check_staged_content


def code_problem(*args):
    from headrace.source_decoding import code_problem as problem
    return problem(*args)


def read_source(*args):
    """The one function, imported at the call (so that the end-to-end tests fail by their assertions where it is missing)"""
    from headrace.source_decoding import read_source as read
    return read(*args)

RULES = """layers:
  - name: views
    pattern: "src/Views/**"
    forbidden_dependencies: [repositories]
  - name: repositories
    pattern: "src/Repositories/**"
    forbidden_dependencies: []
"""
DB = "namespace App.Repositories\n{\n    public class Db\n    {\n        public static int Value() => 1;\n    }\n}\n"
PAGE = ("using App.Repositories;\n\nnamespace App.Views\n{\n    public class Page\n    {\n"
        "        public int Show() => Db.Value();\n    }\n}\n")
MARKS = (("utf-8", codecs.BOM_UTF8), ("utf-16-le", codecs.BOM_UTF16_LE), ("utf-16-be", codecs.BOM_UTF16_BE),
         ("utf-32-le", codecs.BOM_UTF32_LE), ("utf-32-be", codecs.BOM_UTF32_BE))


def _project(tmp_path, rules: str = RULES):
    root = tmp_path / "app"
    (root / ".headrace").mkdir(parents=True)
    (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    (root / "App.csproj").write_text("<Project Sdk=\"Microsoft.NET.Sdk\"></Project>\n", encoding="utf-8")
    (root / "src" / "Repositories").mkdir(parents=True)
    (root / "src" / "Views").mkdir(parents=True)
    (root / "src" / "Repositories" / "Db.cs").write_text(DB, encoding="utf-8")
    return root


def _check(tmp_path, data: bytes, rules: str = RULES):
    root = _project(tmp_path, rules)
    (root / "src" / "Views" / "Page.cs").write_bytes(data)
    return Headrace(str(root)).check_file("src/Views/Page.cs")


def _types(result):
    return [v.type for v in result.violations]


def _parse_error(result):
    found = [v for v in result.violations if v.type == "parse_error"]
    assert len(found) == 1, _types(result)
    return found[0]


@pytest.mark.parametrize("codec, mark", MARKS, ids=[codec for codec, _ in MARKS])
def test_a_file_with_a_mark_is_read_by_its_mark(codec, mark):
    """Kills: the mark ignored (UTF-8 read leniently), and the UTF-32 LE mark tested after the UTF-16 LE one it
    begins with (the UTF-32 LE row)"""
    source = read_source(mark + PAGE.encode(codec), "csharp")
    assert source.text == PAGE
    assert source.problem is None


def test_a_utf16_csharp_file_reaches_the_layer_check(tmp_path):
    """C05a-1: the UTF-16 file with its mark is read as C#, and its forbidden dependency is found (it passed with
    risk 0 before, read as nothing)"""
    result = _check(tmp_path, codecs.BOM_UTF16_LE + PAGE.encode("utf-16-le"))
    assert "dependency" in _types(result)
    assert "parse_error" not in _types(result)
    assert not result.go_ahead


def test_a_utf16_file_without_its_mark_cannot_be_decoded_as_csharp(tmp_path):
    """A NUL after every ASCII character, in code: a parse_error at 30 points, an error, so the file does not pass
    (kills: the file decoded leniently and checked; the `file` error at 100; the not-checked pass)"""
    result = _check(tmp_path, PAGE.encode("utf-16-le"))
    error = _parse_error(result)
    assert error.severity == "error"
    assert "cannot be decoded as C# reads it" in error.message and "NUL" in error.message
    assert "file" not in _types(result)
    assert result.score_points.get("parse_error") == 30
    assert not result.go_ahead


def test_a_nul_in_the_code_of_valid_utf8_is_a_parse_error(tmp_path):
    """Kills: the code test run only when the decode replaced a byte (a NUL in valid UTF-8 code passes)"""
    data = PAGE.replace("public int Show", "public int \x00Show").encode("utf-8")
    error = _parse_error(_check(tmp_path, data))
    assert error.line == 7


def test_an_undecodable_byte_in_code_is_a_parse_error_on_its_line(tmp_path):
    """Kills: an undecodable byte in code read as U+FFFD and checked"""
    data = PAGE.encode("utf-8").replace(b"public int Show", b"public int Sh\xe9w")
    error = _parse_error(_check(tmp_path, data))
    assert error.line == 7
    assert "not UTF-8" in error.message


def test_bytes_that_are_not_utf8_in_a_comment_or_a_string_are_harmless(tmp_path):
    """Kills: the code test run on the unmasked text (a Latin-1 comment or string would make the file a parse_error)"""
    data = (b"// caf\xe9\n" + PAGE.encode("utf-8")).replace(b"Db.Value();", b"Db.Value() + \"\xe9\x00\".Length;")
    result = _check(tmp_path, data)
    assert "parse_error" not in _types(result)
    assert "dependency" in _types(result)


def test_a_bad_byte_in_a_comment_of_a_marked_file_is_harmless(tmp_path):
    """The same rule under a mark: the UTF-8 mark with a Latin-1 comment is read and checked"""
    data = codecs.BOM_UTF8 + b"// caf\xe9\n" + PAGE.encode("utf-8")
    result = _check(tmp_path, data)
    assert "parse_error" not in _types(result)
    assert "dependency" in _types(result)


def test_enforcement_ignore_patterns_exempts_the_file(tmp_path):
    """The parse_error is exemptible (unlike the `file` error)"""
    rules = RULES + "enforcement:\n  ignore_patterns: [\"src/Views/Page.cs\"]\n"
    result = _check(tmp_path, PAGE.encode("utf-16-le"), rules)
    assert result.violations == []
    assert result.go_ahead


def test_pre_commit_gives_the_staged_bytes_the_same_parse_error(tmp_path):
    """check_staged_content (pre-commit) shares the verdict of check_file for the same bytes"""
    root = _project(tmp_path)
    result = check_staged_content(Headrace(str(root)), "src/Views/Page.cs", PAGE.encode("utf-16-le"))
    assert "NUL" in _parse_error(result).message
    assert not result.go_ahead


def test_new_code_with_a_nul_in_its_code_is_a_parse_error(tmp_path):
    """check_new_code (text, not bytes) gets the code test: what safe_write would put on disk is the file check_file
    refuses"""
    root = _project(tmp_path)
    code = PAGE.replace("public int Show", "public int \x00Show")
    result = Headrace(str(root)).check_new_code("src/Views/Page.cs", code)
    assert _parse_error(result).line == 7
    clean = Headrace(str(root)).check_new_code("src/Views/Page.cs", PAGE.replace("Db.Value()", "Db.Value() + \"\x00\""))
    assert "parse_error" not in _types(clean)


def test_the_scan_records_a_file_it_cannot_decode(tmp_path):
    """The scan reads the same way: the file is recorded with its parse_error and no symbols, not read as nothing;
    the file with its mark is read (its class is found)"""
    root = _project(tmp_path)
    (root / "src" / "Views" / "Page.cs").write_bytes(PAGE.encode("utf-16-le"))
    (root / "src" / "Views" / "Wide.cs").write_bytes(codecs.BOM_UTF16_LE + PAGE.replace("Page", "Wide")
                                                     .encode("utf-16-le"))
    files = {entry["path"]: entry for entry in Headrace(str(root)).scan_project()["files"]}
    assert "cannot be decoded as C# reads it" in files["src/Views/Page.cs"].get("parse_error", "")
    assert not files["src/Views/Page.cs"].get("classes")
    assert "parse_error" not in files["src/Views/Wide.cs"]
    assert files["src/Views/Wide.cs"]["classes"] == ["Wide"]


@pytest.mark.parametrize("code, broken", [("const a = 1;\x00\n", True), ("const a = `x\x00${b}`;\n", False),
                                          ("// \x00\nconst a = 1;\n", False)])
def test_javascript_reads_a_nul_by_its_own_masker(code, broken):
    """JavaScript's masker decides what is code (template literals and comments are not)"""
    assert (read_source(code.encode("utf-8"), "javascript").problem is not None) == broken


def test_r_reads_a_nul_by_its_own_masker():
    """R's masker decides what is code (a # comment is not)"""
    assert read_source(b"# \x00\nx <- 1\n", "r").problem is None
    assert read_source(b"x <- \x001\n", "r").problem is not None


def test_python_that_does_not_decode_as_it_declares_is_read_as_before():
    """The verdict on such a file is PEP 263's, in check_bytes: no problem is given here, and the scan's text is the
    lenient one (the declared encoding, where it decodes: tests/test_scan_reads_the_declared_encoding.py)"""
    data = b"# caf\xe9\nx = '\x00'\n"
    source = read_source(data, "python")
    assert source.problem is None
    assert source.text == data.decode("utf-8-sig", errors="replace")


def test_a_wide_file_whose_length_is_not_whole_code_units_is_a_parse_error(tmp_path):
    """A UTF-16 file with one byte too many: the last byte does not decode, and it stands in code"""
    data = codecs.BOM_UTF16_LE + PAGE.encode("utf-16-le") + b"x"
    assert "not UTF-16" in _parse_error(_check(tmp_path, data)).message
    assert read_source(codecs.BOM_UTF32_BE + "int x;".encode("utf-32-be") + b"\x00\x00", "csharp").problem is not None


@pytest.mark.parametrize("mark, codec", [(codecs.BOM_UTF16_LE, "utf-8"), (codecs.BOM_UTF16_BE, "utf-8"),
                                         (codecs.BOM_UTF16_BE, "utf-16-le"), (codecs.BOM_UTF32_LE, "utf-8")])
def test_a_mark_before_bytes_of_another_encoding_does_not_pass_in_silence(tmp_path, mark, codec):
    """The bytes after the mark are of another encoding: no unit is undecodable (UTF-8 text read as UTF-16 is a run
    of CJK characters), but the text holds no printed ASCII character, which no one of these languages' source can do; the
    file is a parse_error, not read as nothing and passed"""
    result = _check(tmp_path, mark + PAGE.encode(codec))
    assert _parse_error(result).severity == "error"
    assert not result.go_ahead


def test_nul_characters_come_from_nul_in_the_text_not_from_the_bytes_of_a_wide_encoding():
    """UTF-16 holds a zero byte in every ASCII character, and none is left as a NUL once it is decoded by its mark;
    a NUL byte in UTF-8 is a NUL character"""
    wide = read_source(codecs.BOM_UTF16_LE + PAGE.encode("utf-16-le"), "csharp")
    assert "\x00" not in wide.text and wide.problem is None
    narrow = read_source(PAGE.replace("Show()", "Show(\x00)").encode("utf-8"), "csharp")
    assert narrow.problem is not None and "NUL" in narrow.problem


@pytest.mark.parametrize("mark, codec", [(codecs.BOM_UTF16_LE, "utf-16-le"), (codecs.BOM_UTF16_BE, "utf-16-be"),
                                         (codecs.BOM_UTF32_LE, "utf-32-le"), (codecs.BOM_UTF32_BE, "utf-32-be")])
# Comments in Japanese, in Latin letters with diacritics and in Cyrillic, written as escapes (English-only sources)
@pytest.mark.parametrize("text", ["", "// \u65e5\u672c\u8a9e\u306e\u30b3\u30e1\u30f3\u30c8\n/* \u00dcn\u00efc\u00f6d\u00e9 */\n",
                                  "/// \u041a\u043e\u043c\u043c\u0435\u043d\u0442\u0430\u0440\u0438\u0439\n", "\n\n   \n\t\n"],
                         ids=["only-the-mark", "comments-in-other-scripts", "a-doc-comment", "blank-lines"])
def test_a_wide_file_whose_code_is_blank_is_no_parse_error(mark, codec, text):
    """The wide-text rule asks the decoded text (not what a masker leaves) and fires only when that text is not blank
    and holds no printed ASCII character: a file of the mark alone, or of blank lines, is blank, and a file of
    comments only holds the comment's ASCII // or /* (in any script), so none of them is refused (kills a rule that
    fires on blank text, or one that would read the comments away first)"""
    source = read_source(mark + text.encode(codec), "csharp")
    assert source.problem is None
    assert source.text == text
    assert code_problem(text, "csharp", None, "UTF-16") == (None, 0)  # the rule itself, not only read_source's


# After the independent look of 2026-12-12 (review repair-rf1-review.md)

PHP_PAGE = ("<?php\nnamespace App\\Views;\nuse App\\Repositories\\Db;\n"
            "class Page { public function show() { return Db::value(); } }\n")


@pytest.mark.parametrize("mark", [codecs.BOM_UTF16_LE, codecs.BOM_UTF32_LE], ids=["utf-16", "utf-32"])
def test_a_php_file_of_utf8_code_behind_a_wide_mark_does_not_pass(tmp_path, mark):
    """H1: PHP's masker blanks text without `<?php` as inline output, so a rule that read the masked code saw nothing
    and the file passed at risk 0 (read as UTF-8 before, its forbidden use was found): it must not pass in silence"""
    root = tmp_path / "app"
    (root / "src" / "Views").mkdir(parents=True)
    (root / "src" / "Repositories").mkdir(parents=True)
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text(RULES, encoding="utf-8")
    (root / "composer.json").write_text('{"autoload":{"psr-4":{"App\\\\":"src/"}}}', encoding="utf-8")
    (root / "src" / "Repositories" / "Db.php").write_text(
        "<?php\nnamespace App\\Repositories;\nclass Db { public static function value() { return 1; } }\n",
        encoding="utf-8")
    (root / "src" / "Views" / "Ff.php").write_bytes(mark + PHP_PAGE.encode("utf-8"))
    result = Headrace(str(root)).check_file("src/Views/Ff.php")
    assert _parse_error(result).severity == "error"
    assert not result.go_ahead


# One file per language whose masker can swallow the whole file (inline output, an unclosed comment or string, a dead
# group, JSX): UTF-8 text behind a UTF-16 mark is never read as nothing
SWALLOWED = {"php": "<?php\nuse App\\Db;\n", "r": "library(dplyr)\nx <- 1\n", "cpp": "#if 0\n#include <a>\n#endif\n",
             "javascript": "const a = <p>text</p>;\n", "typescript": "/* never closed\nimport a from 'b';\n",
             "csharp": "\"never closed\nusing A;\n", "rust": "use a::b;\n", "go": "import \"fmt\"\n",
             "java": "import a.B;\n", "kotlin": "import a.B\n", "swift": "import Foundation\n"}


@pytest.mark.parametrize("language", sorted(SWALLOWED))
def test_utf8_text_behind_a_utf16_mark_is_a_parse_error_in_every_language(language):
    source = read_source(codecs.BOM_UTF16_LE + SWALLOWED[language].encode("utf-8"), language)
    assert source.problem is not None, source


def test_the_line_of_a_javascript_problem_counts_the_lines_of_a_template():
    """M1: a literal over several lines keeps its line breaks when it is blanked (the readers' own masking)"""
    for language in ("javascript", "typescript"):
        source = read_source("const s = `a\nb\nc`;\nconst x = 1\x00;\n".encode("utf-8"), language)
        assert source.line == 4
        source = read_source("const s = 'a\\\nb';\nconst x = 1\x00;\n".encode("utf-8"), language)
        assert source.line == 3


@pytest.mark.parametrize("newline", ["\r\n", "\r"], ids=["crlf", "cr"])
def test_the_line_of_a_problem_counts_cr_line_ends(newline):
    """L2: a line ends at CR LF and at a lone CR, as count_lines reads it"""
    data = PAGE.replace("\n", newline).encode("utf-8").replace(b"public int Show", b"public int Sh\xe9w")
    assert read_source(data, "csharp").line == 7
    # Go's masker keeps a lone CR as it is (no lone_cr in its lexicon): the line is still counted at it
    go = newline.join(["package a", "", "import \"fmt\"", "", "var x = 1\x00"]).encode("utf-8")
    assert read_source(go, "go").line == 5


def test_no_byte_left_undecoded_reaches_the_callers():
    """L7: a byte that does not decode is U+FFFD in the text the callers get, never a lone surrogate"""
    for data in (b"// caf\xe9\nint x;\n", b"int caf\xe9;\n", codecs.BOM_UTF16_LE + "int x;".encode("utf-16-le") + b"x"):
        text = read_source(data, "csharp").text
        assert "\ufffd" in text and not any("\ud800" <= c <= "\udfff" for c in text)


def test_the_text_of_a_jsx_element_is_read_as_code():
    """The text of a JSX element is text to the language, but the JS/TS reader cannot tell it from code (it masks
    comments, strings, templates and regular expressions, not JSX): a bad byte there is a parse_error, as the
    documents say"""
    assert read_source("const a = <p>caf\xe9</p>;\n".encode("latin-1"), "javascript").problem is not None


def test_the_masker_of_its_own_is_a_cell_of_the_table_and_each_value_has_its_function():
    """The fact "this language's comments and literals are masked by a masker of its own, and which" is a column of
    the table holding a value (LanguageRow.masker, the masker's name; "" where the shared lexicon masks it: the
    designer's answer of 2026-12-14, "a per-dispatch column holding a value ... a reader name"), and masked_code finds
    the function by the naming convention _masked_by_<masker>. Every row that is not read by the lexicon names a
    masker (a language added to the table cannot fall through; Python's, whose ast checks read the syntax tree, names
    its one lexer since line L1 of design K13), no row read by the lexicon names one, and each value has its function"""
    import headrace.source_decoding as decoding
    from headrace.language_table import ROWS
    for row in ROWS:
        assert bool(row.masker) == (not row.lexicon), row.name
        if row.masker:
            assert callable(getattr(decoding, f"_masked_by_{row.masker}", None)), row.masker


def test_the_cells_of_the_masker_column():
    """The cells as they are written: JavaScript and TypeScript by the JS/TS masker, R and Python by their own"""
    from headrace.language_table import ROW
    assert {name: row.masker for name, row in ROW.items() if row.masker} == {
        "python": "python", "javascript": "js", "typescript": "js", "r": "r"}


def test_a_masker_the_table_names_but_the_module_lacks_fails_loudly(monkeypatch):
    """A value of the column with no function of its name is an error at the first file, not a silent fall back to
    another masker"""
    import headrace.source_decoding as decoding
    from headrace import language_table
    row = language_table.ROW["typescript"]
    monkeypatch.setitem(language_table.ROW, "typescript", row._replace(masker="nothing"))
    with pytest.raises(LookupError, match="_masked_by_nothing"):
        decoding.masked_code("let a = 1;\n", "typescript")


def test_masked_code_keeps_no_list_of_its_own():
    """source_decoding holds no dict, set, list or tuple literal of language or family names (the site keeps a naming
    convention and no list of its own: the designer's answer of 2026-12-14)"""
    import ast
    from pathlib import Path
    import headrace.source_decoding as decoding
    from headrace.languages import FAMILY_NAMES, LANGUAGE_NAMES
    names = set(LANGUAGE_NAMES) | set(FAMILY_NAMES)
    tree = ast.parse(Path(decoding.__file__).read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        items = node.keys if isinstance(node, ast.Dict) else node.elts if isinstance(
            node, (ast.Set, ast.List, ast.Tuple)) else []
        held = {item.value for item in items if isinstance(item, ast.Constant) and item.value in names}
        assert not held, (ast.dump(node)[:120], held)


def test_masked_code_blanks_by_each_family_s_own_masker():
    """The maskers the column names are the ones each language reads with: JS/TS's // comment (a # is code there), R's #
    comment (a // is code there), a document's prose outside its R chunks; the lexicon's for Go; Python's one lexer
    (a # comment blank, the code of an f-string's field kept: design K13, line L1)"""
    from headrace.source_decoding import masked_code
    for language in ("javascript", "typescript"):
        assert masked_code("a // b\n", language).rstrip() == "a"
        assert "# b" in masked_code("a # b\n", language)
    assert "// b" in masked_code("a // b\n", "r")
    assert masked_code("f <- 1 # note\n", "r").rstrip() == "f <- 1"
    assert masked_code("Prose x\n```{r}\ny <- 2\n```\n", "r", "a.Rmd").split("\n")[2] == "y <- 2"
    assert masked_code("x := 1 // note\n", "go").rstrip() == "x := 1"
    assert masked_code("x = 1  # note\n", "python") == "x = 1        \n"
    assert masked_code('x = f"a {b}"  # note\n', "python") == 'x = f"  {b}"        \n'


def test_the_test_file_check_without_code_gives_the_parse_error_of_an_undecodable_cpp_file(tmp_path):
    """The first look's L6 and the second look's M2: TestCoverageChecker.check (public, docs/API.md) reads a C++ file
    from disk when no code is given; a file that cannot be decoded as C++ reads it raised UndecodableSource out of
    the check. It is the parse_error of the check (30 points, on the problem's line: the designer's answer of
    2026-12-12, "a parse_error at 30 ... not the risk-100 file error"), not the path error of a file that could not
    be reached (100 points, "cannot access the path"), which stays for a file the one reader refuses"""
    from pathlib import Path
    from headrace.checkers.coverage import TestCoverageChecker
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.cpp").write_bytes(b"int f() {\n  return 1;\x00\n}\n")
    (tmp_path / "CMakeLists.txt").write_text("cmake_minimum_required(VERSION 3.10)\n")
    checker = TestCoverageChecker(Path(tmp_path), language="cpp", gitignore=None)
    try:
        found = checker.check("src/a.cpp")
    except ValueError as error:
        pytest.fail(f"the check raised {type(error).__name__} out of itself: {error}")
    assert [(v.type, v.severity, v.line) for v in found] == [("parse_error", "error", 2)]
    assert found[0].message == "the file cannot be decoded as C++ reads it: a NUL character in its code"


def test_masked_code_calls_the_function_the_convention_names(monkeypatch):
    """masked_code calls _masked_by_<masker> for the value of the language's row, and that function's answer is the
    masked code"""
    import headrace.source_decoding as decoding
    monkeypatch.setattr(decoding, "_masked_by_js", lambda code, path=None: "masked by the convention")
    try:
        found = decoding.masked_code("let a = 1;\n", "javascript")
    except LookupError as error:
        pytest.fail(f"the convention named no function: {error}")
    assert found == "masked by the convention"


# ---------- the second look's M3: the choices of the passed-over readers and of the check, each held ----------

def test_the_test_file_check_runs_beside_the_parse_error_of_an_undecodable_file(tmp_path):
    """A file of another language that cannot be decoded gets its parse_error AND the checks that need no syntax: its
    line count and its test-file check, as a Python file with a parse error does (core: "only the checks that need no
    syntax run"). That is right because the test-file check asks the file's name and place (and, where it reads code,
    test heads that a masked or replaced byte does not make), not the code's syntax; dropping it would let a file
    lose a finding its UTF-8 twin has by holding one bad byte, and the decode problem says nothing of the project's
    test convention (the second look's M3, its mutant 07). The NUL stands after the class, so that the C# reading of
    the file's types (which says whether a file needs a test) still sees the class"""
    data = (PAGE + "\x00\n").encode("utf-8")
    result = _check(tmp_path, data)
    twin = _check(tmp_path / "twin", PAGE.encode("utf-8"))
    assert "test_presence" in _types(twin)
    assert _types(result).count("parse_error") == 1
    assert "test_presence" in _types(result)


def _page_and_db(root, page: str):
    (root / "src" / "Views").mkdir(parents=True)
    (root / "src" / "Repositories").mkdir(parents=True)
    (root / "App.csproj").write_text("<Project Sdk=\"Microsoft.NET.Sdk\"></Project>\n", encoding="utf-8")
    (root / "src" / "Repositories" / "Db.cs").write_text(DB, encoding="utf-8")
    (root / "src" / "Views" / "Page.cs").write_text(page, encoding="utf-8")
    return root


@pytest.mark.parametrize("bad", (False, True), ids=("decodable", "undecodable"))
def test_init_s_layer_graph_passes_over_a_file_it_cannot_decode(tmp_path, bad):
    """init's layer graph (layer_graph_infer.unit_edges) reads each file as check_file reads it and passes over one
    that cannot be decoded, as over one it cannot read: its imports are not counted as edges from text the language
    does not read (the second look's M3, its mutant 05). The decodable twin gives the edge"""
    from headrace.layer_graph_infer import unit_edges
    from headrace.layer_graph_units import Unit
    page = PAGE.replace("public int Show", "public int \x00Show") if bad else PAGE
    root = _page_and_db(tmp_path / "app", page)
    guard = Headrace(str(root))
    units = [Unit("views", "src/Views/**", ("src/Views/Page.cs",)),
             Unit("repositories", "src/Repositories/**", ("src/Repositories/Db.cs",))]
    with guard.scan_snapshot() as project_map:
        edges = unit_edges(guard, units, project_map)
    assert edges == ({} if bad else {("views", "repositories"): 1})


@pytest.mark.parametrize("bad", (False, True), ids=("decodable", "undecodable"))
def test_init_s_test_name_proposal_keeps_a_file_it_cannot_decode(tmp_path, bad):
    """init's test-name proposal measures the test-file check over the files the check tests (config_proposal_names.
    _Measure); a file that cannot be decoded keeps its place there, since the check still runs its test-file check
    beside the parse_error (the second look's M3, its mutant 09)"""
    from headrace.config_proposal_names import _Measure
    page = PAGE.replace("public int Show", "public int \x00Show") if bad else PAGE
    root = _page_and_db(tmp_path / "app", page)
    assert "src/Views/Page.cs" in _Measure(Headrace(str(root)), {}).files


@pytest.mark.parametrize("bad", (False, True), ids=("decodable", "undecodable"))
def test_the_rust_lint_chain_passes_over_a_module_file_it_cannot_decode(tmp_path, bad):
    """rust_lints._file_lints gives nothing for a module file that cannot be decoded as Rust reads it (its allow lints
    are not read from text Rust does not read, so another file's findings can only stay as strict), and the lints of
    its decodable twin (the second look's M3, its mutant 06)"""
    from headrace.rust_lints import _file_lints
    text = "#![allow(dead_code)]\nfn main() {}\n"
    path = tmp_path / "lib.rs"
    path.write_bytes((text.replace("fn main", "fn \x00main") if bad else text).encode("utf-8"))
    found = _file_lints(str(tmp_path), "lib.rs")  # the form line R-E gave it: (base, the path below it)
    if bad:
        assert found is None
    else:
        assert found is not None and "dead_code" in found[0]


@pytest.mark.parametrize("language", ("javascript", "csharp", "r"))
def test_the_wide_text_rule_asks_for_a_printed_ascii_character(language):
    """The rule for text read by a UTF-16 or UTF-32 mark asks for a printed ASCII character (a letter, a digit or
    punctuation, [\\x21-\\x7e]), not for any ASCII character: a file of non-ASCII letters with a space and a line feed
    is refused, and its message says what the rule asks (the second look's L1, its mutant 01) and names the encoding
    of the mark it read, UTF-32 for a UTF-32 mark (the third look's mutant 04)"""
    source = read_source(codecs.BOM_UTF16_LE + "\u5909\u6570 \n".encode("utf-16-le"), language)
    assert source.problem == ("it holds no printed ASCII character (no ASCII letter, digit or punctuation), so the "
                              "bytes after its UTF-16 byte-order mark are not UTF-16 text")
    assert source.line == 1
    wide = read_source(codecs.BOM_UTF32_LE + "\u5909\u6570 \n".encode("utf-32-le"), language)
    assert (wide.problem, wide.line) == ("it holds no printed ASCII character (no ASCII letter, digit or punctuation), "
                                         "so the bytes after its UTF-32 byte-order mark are not UTF-32 text", 1)
