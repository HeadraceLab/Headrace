"""The designer's Part B 10 (AZL-31's three accepted silences) and the two of ledger row C09-20: a check that reads
code whose brackets or quoting do not close says so in skipped_checks, except in the known cases, which the GUIDE's
Known limitations lists without claiming that they are all (the fifth look at K3 R4: there is a whole class of them, 6
below). The first three are pinned here against their neighbours (the same code where the note is given or withheld as
it should be); 4 and 5 in the files they name; 6 and 7 in the words of the documents alone.

1. A JavaScript file with Flow-only declarations, which tree-sitter does not read, may get a note on well-formed
   code (tree-sitter's tree holds an error node, so the count decides, and it misreads a regex after if (...)).
2. Where tree-sitter does not read the file (the extra is not installed, its grammar for the file could not be
   loaded, or the file is larger than HEADRACE_TREE_SITTER_MAX_KB), a file that may hold JSX (.jsx, .tsx, or JavaScript
   text with a closing or self-closing tag) gets no note, whatever its code: here the findings after the open comment
   are lost and the result names the analysis mode, own, in analysis_mode (tests/test_core_analysis_mode.py pins it).
   Where tree-sitter timed out or failed on the file, the count decides as in any JS/TS file.
3. In a C++ or C# file, a conditional block whose branches leave different brackets open makes the count
   uncertain: a bracket left open anywhere in the file, or a closing bracket too many after the block, gets no
   note; quoting still does.
4. Only the first structure that does not close decides the notes, so what another one hides is not said: in PHP,
   JavaScript and TypeScript, for one, the forbidden-pattern check gets no note where a closing bracket that closes
   nothing comes before a literal or comment left open (tests/test_unclosed_pattern_note_reach.py).
5. A dangerous call found only by its arguments, left open on the last line of the code with no bracket open before
   that line, gets neither a finding nor a note (tests/test_unclosed_open_call.py: Go, Kotlin and R).
6. A check whose reader needs the end of a construct that is left open can lose findings that no note names, with one
   structure only: a JS/TS require( left open and its layer finding, a Go type ( group never closed and the naming
   findings of its types.
7. A TypeScript file that tree-sitter does not read may get a note on well-formed code: a regex after if (...) that
   holds a backtick, read as a division and a template left open."""
import re
from pathlib import Path

import pytest

import _changelog
from conformance.language_samples import RULES, SAMPLES
from headrace import Headrace, tree_sitter_parser
from headrace.source_closure import unclosed_structure
from headrace.ts_worker import TIMED_OUT, TreeSitterFailure

ROOT = Path(__file__).resolve().parents[1]
UNCLOSED_WORDS = ("do not close", "does not close")
# A C# and C++ conditional block whose two branches leave different brackets open (one and two namespaces), closed
# under the opposite condition: valid in either configuration
DIFFERING_BLOCK = "#if A\nnamespace X {\n#else\nnamespace X { namespace Y {\n#endif\n}\n#if !A\n}\n#endif\n"
# A block whose second branch opens one bracket more than its first, closed once after it: the count follows the
# first branch, ends without a closer too many, and is uncertain
UNBALANCED_BRANCHES = "#if A\nvoid F(int a) {\n#else\nvoid F() { if (b) {\n#endif\n}\n"
# Flow-only declarations (tree-sitter's JavaScript and TSX grammars both read them as errors)
FLOW_HEAD = "// @flow\nopaque type Id = string;\n"
# A regex after if (...), which the count reads as a division
REGEX_AFTER_IF = "export function t(ok, s) {\n  if (ok) /\\(/.test(s);\n}"


class _NoTreeSitter:
    """Stands in for a tree-sitter parser that is not installed"""

    def is_available(self):
        return False

    def get_supported_languages(self):
        return []

    def supports_file(self, file_path):
        return False


def _project(tmp_path: Path, language: str):
    sample = SAMPLES[language]
    for rel, text in sample["files"].items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text, encoding="utf-8")
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text(
        RULES.format(language=language, views=sample["views"], repositories=sample["repositories"]), encoding="utf-8")
    return Headrace(str(tmp_path)), sample["subject"], sample["files"][sample["subject"]]


def _before_long_function(code: str, line: str) -> str:
    lines = code.split("\n")
    at = next(i for i, text in enumerate(lines) if "unction" in text and ("Bad" in text or "bad_" in text or "BAD" in text))
    return "\n".join(lines[:at] + [line] + lines[at:])


def _unclosed(guard, rel, code) -> list:
    return [str(note) for note in guard.check_new_code(rel, code).skipped_checks
            if any(words in str(note) for words in UNCLOSED_WORDS)]


def _types(guard, rel, code) -> set:
    return {violation.type for violation in guard.check_new_code(rel, code).violations}


def test_silence_1_flow_only_declarations_may_get_a_note_on_well_formed_code(tmp_path):
    """With tree-sitter, the Flow-only declarations put an error node in the tree, so the count decides and misreads
    the regex; without it, the count reads this file as it reads the same code without them (no note)"""
    guard, rel, code = _project(tmp_path, "javascript")
    plain = _before_long_function(code, REGEX_AFTER_IF)
    assert _unclosed(guard, rel, plain) == []
    notes = _unclosed(guard, rel, FLOW_HEAD + plain)
    if not tree_sitter_parser.get_tree_sitter_parser().is_available():
        assert notes == []
        return
    assert notes and all(note.startswith(("function length for ", "duplicate bodies for ")) for note in notes)


def test_silence_2_no_note_in_a_file_that_may_hold_jsx_without_tree_sitter(tmp_path, monkeypatch):
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", _NoTreeSitter())
    guard, rel, code = _project(tmp_path, "typescript")
    broken = _before_long_function(code, "/* never closed")
    lost = {"duplication", "pattern"}
    assert lost <= _types(guard, rel, code) and not lost & _types(guard, rel, broken)
    assert any(note.startswith("naming for JavaScript/TypeScript (the code's quoting does not close")
               for note in _unclosed(guard, rel, broken))
    tsx = rel.replace(".ts", ".tsx")
    assert lost <= _types(guard, tsx, code) and not lost & _types(guard, tsx, broken)
    # the findings are lost, and the result says nothing of it: no note that the code's brackets or quoting do not
    # close (the notes of the checks not made for the language, ruling Q10, are not about the loss)
    assert _unclosed(guard, tsx, broken) == []
    js = rel.replace(".ts", ".js")
    assert _unclosed(guard, js, broken) != []
    assert _unclosed(guard, js, broken + "\nexport const A = () => <br/>;\n") == []
    assert _unclosed(guard, js, broken + "\nexport const P = () => <p>x</p>;\n") == []
    assert _unclosed(guard, rel.replace(".ts", ".jsx"), broken) == []
    # the tag gate is JavaScript's: a TypeScript file whose text holds a closing tag in a string keeps its notes
    assert _unclosed(guard, rel, broken + "\nconst s = '</a>';\n") != []


def test_silence_2_no_note_in_a_file_that_may_hold_jsx_tree_sitter_does_not_read(tmp_path, monkeypatch):
    """With the real parser: a .tsx or .jsx file larger than HEADRACE_TREE_SITTER_MAX_KB is not read by tree-sitter,
    so the suffix gate applies as without the extra (and without the extra the same holds)"""
    monkeypatch.setenv("HEADRACE_TREE_SITTER_MAX_KB", "0.5")
    guard, rel, code = _project(tmp_path, "typescript")
    broken = _before_long_function(code, "/* never closed")
    assert len(broken.encode("utf-8")) > 512
    lost = {"duplication", "pattern"}
    assert _unclosed(guard, rel, broken) != []
    for suffix in (".tsx", ".jsx"):
        jsx = rel.replace(".ts", suffix)
        assert lost <= _types(guard, jsx, code) and not lost & _types(guard, jsx, broken)
        assert _unclosed(guard, jsx, broken) == []


def test_silence_2_a_file_that_may_hold_jsx_keeps_its_notes_where_tree_sitter_timed_out(tmp_path, monkeypatch):
    """A timeout (or another failure of the worker) is known only when the parse raises: the tree cannot decide and
    the count does, as in any JS/TS file (without tree-sitter the gate answers first: no note)"""
    parser = tree_sitter_parser.get_tree_sitter_parser()

    def timed_out(file_path, content):
        raise TreeSitterFailure(TIMED_OUT, counted=False)

    monkeypatch.setattr(parser, "parse_file", timed_out)
    guard, rel, code = _project(tmp_path, "typescript")
    broken = _before_long_function(code, "/* never closed")
    for suffix in (".tsx", ".jsx"):
        notes = _unclosed(guard, rel.replace(".ts", suffix), broken)
        if parser.is_available():
            assert any(note.startswith("naming for JavaScript/TypeScript (the code's quoting") for note in notes)
        else:
            assert notes == []


@pytest.mark.parametrize("language", ["csharp", "cpp"])
def test_silence_3_no_bracket_note_in_a_file_with_a_block_whose_branches_differ(tmp_path, language):
    guard, rel, code = _project(tmp_path, language)
    broken = _before_long_function(code, "if (a {")
    assert any("(the code's brackets do not close after line" in note for note in _unclosed(guard, rel, broken))
    assert _unclosed(guard, rel, DIFFERING_BLOCK + broken) == []
    assert _unclosed(guard, rel, broken + "\n" + DIFFERING_BLOCK) == []
    suffix = rel.rsplit(".", 1)[1]
    assert unclosed_structure("int a; }\nint c;\n" + DIFFERING_BLOCK, language, "a." + suffix)[:1] == ("brackets",)
    assert unclosed_structure(DIFFERING_BLOCK + "int a; }\nint c;\n", language, "a." + suffix) is None
    tail = "namespace Tail {\nclass T { }\n"
    assert _unclosed(guard, rel, code + "\n" + tail) != []
    assert _unclosed(guard, rel, code + "\n" + DIFFERING_BLOCK + tail) == []
    # a block whose branches differ and after which no closer is too many: the count ends with the opener of the
    # tail still open, and that too is not reported
    assert unclosed_structure(tail, language, "a." + suffix)[:1] == ("brackets",)
    assert unclosed_structure(UNBALANCED_BRANCHES + tail, language, "a." + suffix) is None
    assert _unclosed(guard, rel, code + "\n" + UNBALANCED_BRANCHES + tail) == []
    quoting = _unclosed(guard, rel, DIFFERING_BLOCK + _before_long_function(code, "/* never closed"))
    assert quoting and all("(the code's quoting does not close after line" in note for note in quoting)


def _known_limitation(title: str) -> str:
    text = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
    section = text.split("\n## Known limitations\n", 1)[1].split("\n## ", 1)[0]
    item = [block for block in section.split("\n- ") if block.startswith(f"**{title}**")]
    assert len(item) == 1, title
    return " ".join(item[0].split())


# A phrase of each case, as each of the three documents words it: the GUIDE item, the paragraph of docs/API.md and
# the entry of the CHANGELOG that name the three
CASE_PHRASES = ("Flow-only declarations", "on well-formed code", "where tree-sitter does not read the file",
                "its grammar for the file could not be loaded", "HEADRACE_TREE_SITTER_MAX_KB",
                "where tree-sitter timed out or failed on the file, the count decides as in any JS/TS file",
                "why tree-sitter did not measure the file",
                "branches leave different brackets open", "anywhere in the file",
                "a closing bracket too many after the block")
# The rule of which structure decides, as the GUIDE item and the paragraph of docs/API.md word it
DECIDES_PHRASES = ("where several structures of a file do not close",
                   "a closing bracket that closes nothing, or a literal or", "whichever comes first in the file")
# The later cases (4 to 7 above) as both documents word them: what is lost, and that nothing says so
LATER_CASE_PHRASES = ("a check whose reader needs the end of a construct that is left open",
                      "for the first structure that does not close, so a file can lose findings of a check that no",
                      "a JavaScript or TypeScript `require(` left open", "a Go `type (` group never closed",
                      "so may a TypeScript file that tree-sitter does not read, where a regular expression after "
                      "`if (...)` holds a backtick", "in PHP, JavaScript and TypeScript",
                      "a dangerous call left open on the last line of the code, with no bracket open before that line, "
                      "gets neither a finding nor a", "where the check finds the call only by its arguments")
# The words of case 4 that say it is a silence, in each document's own wording
README_CASE_4 = ("what the others hide is not said", "the forbidden patterns check gets no note",
                 "where no code follows the line of the one that decides, the file gets no such note at all")
API_CASE_4 = ("what a structure other than the first hides is not said where the first does not affect the check or "
              "has no code after its line")
# A count of the cases: the documents give none, since nobody knows that the list is whole
COUNTED = re.compile(r"\b(?:two|three|four|five|six|seven|eight|nine|ten|\d+) (?:known |more )*"
                     r"(?:cases|silences|exceptions)\b", re.I)
# The first words of the CHANGELOG's entry of today, and its words on the cases
ENTRY = "The note of code that does not close is given for the forbidden-pattern check"
ENTRY_PHRASES = ("they say what is known, and that there may be more",
                 "A call left open on the last line of a file, with no bracket open before that line, still gets "
                 "neither a finding nor a note", "what a structure other than the first that does not close hides",
                 "the findings of a check whose reader needs the end of a construct that is left open, where no "
                 "sentence names the check", "a sentence given on well-formed code where a regular expression after `if (...)` "
                 "holds a backtick", "that case is as before: no sentence of the forbidden patterns is given for it, a "
                 "known silence")
TITLE = "Code that does not close: known silences"
# The words that open the list of the known cases: docs/API.md of today, and the dated section of the CHANGELOG, which
# lists the three its release knew
OPENS_THE_CASES = {"docs/API.md": "what is known of both follows, and there may be more (docs/GUIDE.md, Known "
                                  "limitations): ",
                   "docs/CHANGELOG.md": "Three cases are known silences"}
# A phrase of the JSX scope and of the preprocessor scope in the rules that docs/API.md and the CHANGELOG state
# before naming the three
RULE_PHRASES = {"docs/API.md": ("its grammar for the file could not be loaded",
                                "no bracket sentence is given for a bracket left open anywhere in the file"),
                "docs/CHANGELOG.md": ("its grammar for the file could not be loaded",
                                      "but for a closing bracket too many before them")}


def _holding(path: str, words: str) -> str:
    """The line (paragraph or list item) of the document that holds words, its whitespace folded"""
    lines = [line for line in (ROOT / path).read_text(encoding="utf-8").split("\n") if words in line]
    assert len(lines) == 1, (path, words)
    return " ".join(lines[0].split())


def test_the_readme_lists_the_known_cases_and_gives_no_count():
    item = _known_limitation(TITLE)
    assert item.lower().count("where tree-sitter does not read the file") == 1
    assert "timed out or failed on it" not in item
    for words in ("in a file of a language other than Python", "A check can find less without being named",
                  "this item says what is known of both, and there may be more",
                  "may get such a note on well-formed code", "`.jsx` or `.tsx` file", "gets no such note", "names the analysis mode, `own`, in `analysis_mode`",
                  "quoting is still noted", "C++ or C# file"):
        assert words in item, words
    for words in CASE_PHRASES + DECIDES_PHRASES + LATER_CASE_PHRASES + README_CASE_4:
        assert words.lower() in item.lower(), words
    outputs = _holding("docs/GUIDE.md", "- **Skipped checks**:")
    assert TITLE in outputs and "a check can find less there without being named" in outputs
    assert COUNTED.findall(item) == COUNTED.findall(outputs) == []


def test_the_api_and_the_changelog_list_the_cases_and_point_to_the_readme():
    for path, opening in OPENS_THE_CASES.items():
        text = _holding(path, opening)
        rules, cases = text.split(opening)
        for words in CASE_PHRASES:
            assert words.lower() in cases.lower(), (path, words)
        assert "timed out or failed on it" not in text, path
        # the rules stated before the cases, with the same scopes
        for words in RULE_PHRASES[path]:
            assert words in rules, (path, words)
    opening = OPENS_THE_CASES["docs/API.md"]
    rules, cases = _holding("docs/API.md", opening).split(opening)
    for words in DECIDES_PHRASES:
        assert words.lower() in rules.lower(), words
    # asked of the list, not of the rules before it: an entry taken out of the list is missed
    for words in LATER_CASE_PHRASES + (API_CASE_4,):
        assert words.lower() in cases.lower(), words
    assert "gets no sentence where the count reads it rightly" in rules
    assert COUNTED.findall(cases) == []


def test_the_changelog_says_what_is_known_of_the_cases():
    entry = " ".join(_changelog.entry(ENTRY).split())
    for words in ENTRY_PHRASES:
        assert words in entry, words


def test_no_document_names_c_beside_cpp_and_csharp():
    for path in [ROOT / "README.md", ROOT / "CONFIG.md"] + sorted((ROOT / "docs").glob("*.md")):
        assert "a c, c++" not in path.read_text(encoding="utf-8").lower(), path


# ---------- Two limits kept by the lead's ruling of 2026-12-04 (limits file; queue rows AZL-35 and AZL-38) ----------

# The extern "C" idiom: opened in one #ifdef __cplusplus block and closed in another, so the two blocks' branches
# leave different brackets open (AZL-38: a pairing of the two blocks was reverted on 2026-11-25)
EXTERN_C = '#ifdef __cplusplus\nextern "C" {\n#endif\nvoid f(void);\n#ifdef __cplusplus\n}\n#endif\n'


def test_azl38_a_header_with_the_extern_c_idiom_gets_no_bracket_note_but_keeps_its_quoting_note():
    assert unclosed_structure(EXTERN_C + "struct Broken {\n  int x;\n", "cpp", "a.h") is None
    # a bracket left open before the idiom gets none either: "anywhere in the file" (the review of small-4, L2)
    for language in ("cpp", "csharp"):
        assert unclosed_structure("struct Broken {\n  int x;\n" + EXTERN_C, language, "a.h") is None
    assert unclosed_structure(EXTERN_C + "}\nint y;\n", "cpp", "a.h") is None
    quoting = unclosed_structure(EXTERN_C + 'const char *s = "open;\nint y;\n', "cpp", "a.h")
    assert (quoting.kind, quoting.line) == ("quoting", 8)
    # the same break without the idiom is noted
    assert unclosed_structure("void f(void);\nstruct Broken {\n  int x;\n", "cpp", "a.h").line == 2


def test_azl38_the_readme_and_the_api_name_the_extern_c_idiom():
    words = 'which includes every header that opens `extern "C" {` in one `#ifdef __cplusplus` block and closes it in ' \
            'another'
    assert words in _known_limitation(TITLE)
    assert words in _holding("docs/API.md", OPENS_THE_CASES["docs/API.md"])


# AZL-35: the line of the note is where the structure is in doubt from, which the GUIDE says in one clause per way a
# bracket breaks the count; each clause is held by the program's own line on the shapes that the clause speaks of
# (the independent review of small-4, H1: Java, JavaScript and Go, and the builder's own Java case), so that a clause
# that names another bracket, or one direction only, fails here and not in a reader's search for the mistake
LEFT_OPEN = "a bracket left open is named at the opening bracket of the outermost group that holds it, which can be " \
            "lines earlier"
TOO_MANY = "a closing bracket when none is open, at the opening bracket of the last group opened before it with " \
           "none open (at itself if there is none), which can be lines earlier or later"
WRONG_KIND = "a closing bracket that does not match the innermost open one, at the opening bracket of the outermost " \
             "group still open"
# (clause, language, code, the line of the mistake, the line the note names)
AZL35_SHAPES = [
    # a Java method's if leaves its brace open at line 5: the class's brace, earlier
    (LEFT_OPEN, "java", "package a;\nclass A {\n  void f() {\n    int x = 1;\n    if (x > 0) {\n    x = 2;\n  }\n"
     "  void g() {\n    x = 3;\n  }\n}\n", 5, 2),
    # the review's Java: a closer too many at line 5 closes the class, the count fails at line 7: the class's brace
    (TOO_MANY, "java", "package a;\nclass A {\n  void f() {\n  }\n  }\n  int y;\n}\nclass B {\n}\n", 5, 2),
    # the review's JavaScript: a closer too many at line 4, the count fails there: f's brace, earlier
    (TOO_MANY, "javascript", "function f() {\n  return 1;\n}\n}\nfunction g() {\n  return 2;\n}\n", 4, 1),
    # the review's Go: a closer too many at line 6, the count fails at line 7: f's brace, earlier
    (TOO_MANY, "go", "package x\n\nfunc f() {\n\tif true {\n\t}\n\t}\n}\n", 6, 3),
    # the builder's Java: a closer too many at line 5, the count fails at line 11: g's brace (line 8), later
    (TOO_MANY, "java", "package a;\nclass A {\n  void f() {\n    int x = 1;\n    }\n    x = 2;\n  }\n  void g() {\n"
     "    x = 3;\n  }\n}\nclass B {\n}\n", 5, 8),
    # a closer too many before any bracket was opened: itself
    (TOO_MANY, "java", "package a;\n}\nclass A {\n}\n", 2, 2),
    # a ] where a ( is the innermost open bracket, at line 4: the class's brace, earlier
    (WRONG_KIND, "java", "package a;\nclass A {\n  void f() {\n    g(1];\n  }\n}\n", 4, 2),
]


@pytest.mark.parametrize("clause, language, code, mistake, named", AZL35_SHAPES,
                         ids=["left-open-java", "too-many-java-review", "too-many-javascript", "too-many-go",
                              "too-many-java-builder", "too-many-before-any", "wrong-kind-java"])
def test_azl35_the_readme_names_the_line_the_program_names(clause, language, code, mistake, named):
    """the clause of the GUIDE that speaks of the shape is in the GUIDE, and the program names the line that the
    clause says: an opening bracket (or the closer itself where none was opened before it), not the mistake's"""
    assert clause in _known_limitation(TITLE), clause
    found = unclosed_structure(code, language, "a")
    assert (found.kind, found.line) == ("brackets", named)
    lines = code.split("\n")
    assert any(ch in lines[named - 1] for ch in "([{") or named == mistake


def test_azl35_each_direction_the_readme_says_is_a_shape_the_program_gives():
    """"which can be lines earlier or later" of a closer too many: both directions occur, and a bracket left open
    is never named after its line"""
    directions = {LEFT_OPEN: set(), TOO_MANY: set(), WRONG_KIND: set()}
    for clause, _, _, mistake, named in AZL35_SHAPES:
        directions[clause].add((named > mistake) - (named < mistake))
    assert {-1, 1} <= directions[TOO_MANY]
    assert directions[LEFT_OPEN] == directions[WRONG_KIND] == {-1}


def test_azl35_a_java_file_says_the_line_in_its_note(tmp_path):
    """the review's Java, end to end: the notes say line 2, three lines before the closer too many"""
    (tmp_path / "pom.xml").write_text("<project/>\n", encoding="utf-8")
    rel = "src/main/java/a/A.java"
    code = AZL35_SHAPES[1][2]
    (tmp_path / rel).parent.mkdir(parents=True)
    (tmp_path / rel).write_text(code, encoding="utf-8")
    notes = _unclosed(Headrace(str(tmp_path)), rel, code)
    assert notes and all(note.endswith("(the code's brackets do not close after line 2)") for note in notes), notes


def test_azl35_the_readme_says_the_line_is_where_the_doubt_starts():
    item = _known_limitation(TITLE)
    for words in ("is the line from which the structure is in doubt, not always the line of the mistake",
                  "Headrace does not guess the line of the mistake"):
        assert words in item, words
    # the clause that named the bracket where the count fails (review H1): the program names an opening bracket
    assert "where the count fails" not in item
