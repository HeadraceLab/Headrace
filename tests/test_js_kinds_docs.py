"""The documents say what the twelve JS/TS kinds of js-kinds are, and no more (the independent look's HIGH 1).

With the tree-sitter extra, twelve kinds of JavaScript/TypeScript function that function length does not measure are
named by where they stand. A function in another place is neither measured nor named: the documents say so in the
same words wherever they speak of the twelve (CONFIG.md's function length, GUIDE's JavaScript/TypeScript paragraph,
the CHANGELOG entry, GUIDE's Known limitations), and each place they list is run here through the program, so that
the sentence stays true of it. Without the extra a JavaScript or TypeScript file names none of the twelve, while its
methods of classes are still noted by the own reader (GUIDE's install paragraph and its known silence).
"""
from pathlib import Path

import pytest

from conformance.language_note_projects import write
from headrace import Headrace, tree_sitter_parser

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
CONFIG = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
CHANGELOG = (ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
HAS_TREE_SITTER = tree_sitter_parser.get_tree_sitter_parser().is_available()

# The places the documents name, each with a file of a 60-line function standing there
_BODY = "".join(f"  const a{index} = run({index});\n" for index in range(60))
PLACES = [
    ("an array element", "src/a.js", "const xs = [() => {\n" + _BODY + "}];\n"),
    ("a branch of a conditional expression", "src/a.js", "const b = ready ? () => {\n" + _BODY + "} : null;\n"),
    ("the value of an assignment to a plain variable", "src/a.js", "let f;\nf = function () {\n" + _BODY + "};\n"),
    ("a `const`, `let`, or `var` value in parentheses", "src/a.js", "const f = (function () {\n" + _BODY + "});\n"),
    ("before `.bind(...)`", "src/a.js", "const f = function () {\n" + _BODY + "}.bind(this);\n"),
    ("under a TypeScript `as`", "src/a.ts", "const f = (() => {\n" + _BODY + "}) as F;\n"),
    ("a template substitution", "src/a.js", "tag`${() => {\n" + _BODY + "}}`;\n"),
    ("a decorator's argument in a class body", "src/a.ts", "class A {\n  @on(() => {\n" + _BODY + "}) x = 1;\n}\n"),
    ("the operand of `new`", "src/a.js", "new (function () {\n" + _BODY + "})();\n"),
    ("a sequence expression", "src/a.js", "(0, function () {\n" + _BODY + "})();\n"),
]
# More places as silent, which the documents' list does not name (it gives examples: "such as"; the second look's LOW B)
UNLISTED_PLACES = [
    ("an operand of `||`", "src/a.js", "const f = g || function () {\n" + _BODY + "};\n"),
    ("a destructuring default", "src/a.js", "const { f = () => {\n" + _BODY + "} } = o;\n"),
    ("`satisfies` as a const's value", "src/a.ts", "const f = (() => {\n" + _BODY + "}) satisfies F;\n"),
    ("`!` as a const's value", "src/a.ts", "const f = (() => {\n" + _BODY + "})!;\n"),
    ("the operand of `void`", "src/a.js", "void function () {\n" + _BODY + "};\n"),
    ("the operand of `await`", "src/a.js", "await (async () => {\n" + _BODY + "});\n"),
]
_LISTED = ", ".join(place for place, _, _ in PLACES[:-1]) + ", or " + PLACES[-1][0]
# The words every document uses for the functions in none of the twelve places
ELSEWHERE = f"a function in another place (such as {_LISTED}) is neither measured nor named"
TWELVE = ("an object literal's method, a class field's function value, a class's static block, a callback at module "
          "level, a function assigned to a member or to `module.exports`, the value of `export default`, a function in "
          "an object property, an immediately invoked function")

CONFIG_SENTENCE = ("with the `tree-sitter` extra, a file that holds a function of one of twelve kinds the tree gives no "
                   f"length ({TWELVE}) names its kind the same way, for example `function length for "
                   "JavaScript/TypeScript (callbacks at module level are not measured)` (docs/API.md lists the twelve "
                   f"notes); {ELSEWHERE} (docs/GUIDE.md's Known limitations).")
README_SENTENCE = ("as, with the extra, a file that holds a function of one of twelve kinds the tree gives no length says "
                   f"which kinds it holds ({TWELVE}; docs/API.md lists the notes), while {ELSEWHERE} (Known "
                   "limitations);")
LIMITATION = ("- **JavaScript/TypeScript functions in no named place: a known silence**: with the `tree-sitter` extra, "
              "function length measures the functions the JS/TS rules declare and names twelve kinds of function by "
              f"where they stand (docs/API.md lists the notes); {ELSEWHERE}, and the file's result says nothing of it.")
CHANGELOG_SENTENCES = (
    "With the `tree-sitter` extra, a JavaScript or TypeScript file names twelve kinds of function that function length "
    "does not measure,",
    "an outermost function that no function holds, that the tree gives no length and that stands in one of twelve "
    "places is named by where it stands,",
    f"A function in another place is neither measured nor named, as before (such as {_LISTED}; README's Known limitations).",
    "A function in one of the twelve places under a TypeScript type wrapper (`as`, `satisfies`, `!`, `<T>`) is named "
    "by where the wrapper stands, and one assigned by `||=`, `&&=` or `??=` as one assigned by `=`.",
)
# Without the extra (GUIDE's install paragraph and its known silence)
NO_EXTRA_INSTALL = ("a Go, Java, Kotlin, Rust, PHP, C#, Swift, or C++ file in which no function is recognized gets no "
                    "note of the kinds of function it may hold, and a JavaScript or TypeScript file none of the twelve "
                    "kinds the extra names (its methods of classes are noted by the own reader)")
NO_EXTRA_SILENCE = ("without the extra, a Go, Java, Kotlin, Rust, PHP, C++, Swift, or C# file in which no function is "
                    "recognized gets no note of the kinds of function it may hold, and a JavaScript or TypeScript file "
                    "none of the twelve kinds the extra names (its methods of classes are noted by the own reader),")


def _one_line(text: str) -> str:
    return " ".join(text.split())


@pytest.mark.parametrize("document,sentence", [(CONFIG, CONFIG_SENTENCE), (README, README_SENTENCE),
                                               (README, LIMITATION), (README, NO_EXTRA_INSTALL),
                                               (README, NO_EXTRA_SILENCE)]
                         + [(CHANGELOG, sentence) for sentence in CHANGELOG_SENTENCES],
                         ids=["config", "readme-js", "readme-limitation", "readme-install", "readme-silence"]
                         + [f"changelog-{index}" for index in range(len(CHANGELOG_SENTENCES))])
def test_the_documents_say_what_the_twelve_kinds_are_and_no_more(document, sentence):
    assert _one_line(sentence) in _one_line(document)


@pytest.mark.parametrize("document", [CONFIG, README, CHANGELOG], ids=["config", "readme", "changelog"])
def test_no_document_says_that_every_unmeasured_function_is_named(document):
    """The sentences of before (the look's HIGH 1) are gone"""
    text = _one_line(document)
    assert "a file that holds a function the tree gives no length" not in text
    assert "an outermost function that no function holds and the tree gives no length is named" not in text
    assert f"another place ({PLACES[0][0]}" not in text and f"as before ({PLACES[0][0]}" not in text


@pytest.mark.skipif(not HAS_TREE_SITTER, reason="the places are read by the tree-sitter extra")
@pytest.mark.parametrize("place,rel,code", PLACES + UNLISTED_PLACES,
                         ids=[place for place, _, _ in PLACES + UNLISTED_PLACES])
def test_a_function_in_another_place_is_neither_measured_nor_named(tmp_path, place, rel, code):
    root = write(tmp_path, {"package.json": "{}", rel: code})
    result = Headrace(str(root)).check_file(rel)
    assert [v for v in result.violations if v.type == "size"] == []
    assert [note for note in result.skipped_checks if "JavaScript/TypeScript" in note] == []
    assert result.analysis_mode == "own+tree-sitter"


@pytest.mark.skipif(HAS_TREE_SITTER, reason="the environment without the extra (its own reader)")
def test_without_the_extra_a_js_file_names_no_kind_but_its_class_methods(tmp_path):
    """The own reader's class-method note, which the no-extra sentences except"""
    code = "class A {\n  m() {\n    return 1;\n  }\n}\nrun(() => 1);\n"
    root = write(tmp_path, {"package.json": "{}", "src/a.js": code})
    notes = [note for note in Headrace(str(root)).check_file("src/a.js").skipped_checks if "are not measured" in note]
    assert notes == ["function length for JavaScript/TypeScript (methods of classes are not measured)"]
