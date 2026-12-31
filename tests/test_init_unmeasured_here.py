"""Whether function length is wholly unmeasured for a language here is one fact with one home
(core_analysis_mode.function_length_unmeasured_here: the language's function-length engine is tree-sitter and the parser
can read no file of its kind here), asked by the writer of the extra's note (through
tree_sitter_parser.function_lengths_unavailable) and by init's count (config_proposals._counted); no note's text is
parsed for it (the lead's ruling of 2026-12-02 evening, class A with C).

The guard is over the language table: for every language whose function-length engine is tree-sitter, a project whose
only file of the language holds only shapes of function the check does not measure (where the language has such
shapes), and one with a file of a measured function beside it. Without the extra, init's words are "function length
for <label>" in both; with it, they are main's ("the <label> functions whose length could not be measured" where a
shape was noted, nothing where every function was measured). A language added to the table without samples fails
test_every_tree_sitter_language_has_its_samples."""
import importlib.util
from pathlib import Path

import pytest

from conformance.function_kinds import NO_NOTE_WITHOUT_THE_EXTRA
from conformance.kind_samples import TREE_READ
from conformance.kind_samples_csharp import CSHARP_SAMPLES
from conformance.kind_samples_swift import SWIFT_SAMPLES

from headrace import Headrace
from headrace import tree_sitter_parser
from headrace.config_proposals import _counted, _without_function_length
from headrace.core_analysis_mode import function_length_unmeasured_here
from headrace.language_checks import CELLS, TREE_SITTER, UNMEASURED_SHAPES
from headrace.language_table import ROW, ROWS

TREE_SITTER_LANGUAGES = sorted(row.name for row in ROWS if CELLS[(row.name, "function length")].engine == TREE_SITTER)
# importlib, not the parser: the expectation is not read from the function under test
WITH_EXTRA = importlib.util.find_spec("tree_sitter") is not None

_SWIFT = {"Package.swift": "// swift-tools-version:5.5\nimport PackageDescription\n"
                           "let package = Package(name: \"App\", targets: [.target(name: \"App\")])\n"}
# language -> (marker files, path, code): a file of one measured (plain) function
PLAIN = {
    "javascript": ({"package.json": "{}"}, "src/plain.js", "export function p() {\n  return 1;\n}\n"),
    "typescript": ({"package.json": "{}"}, "src/plain.ts", "export function p(): number {\n  return 1;\n}\n"),
    "go": ({"go.mod": "module example.com/a\n\ngo 1.21\n"}, "pkg/plain.go",
           "package pkg\n\nfunc P() int {\n\treturn 1\n}\n"),
    "java": ({"pom.xml": "<project/>"}, "src/main/java/a/Plain.java",
             "package a;\nclass Plain {\n  int m() {\n    return 1;\n  }\n}\n"),
    "kotlin": ({"pom.xml": "<project/>"}, "src/main/kotlin/a/Plain.kt",
               "package a\n\nfun p(): Int {\n    return 1\n}\n"),
    "rust": ({"Cargo.toml": "[package]\nname='a'\nversion='0.1.0'\n"}, "src/plain.rs",
             "pub fn p() -> i32 {\n    1\n}\n"),
    "php": ({"composer.json": "{}"}, "src/Plain.php", "<?php\nfunction p() {\n  return 1;\n}\n"),
    "csharp": ({"A.csproj": "<Project/>"}, "src/Plain.cs",
               "namespace A;\npublic class Plain {\n    public int M() {\n        return 1;\n    }\n}\n"),
    "swift": (_SWIFT, "Sources/App/Plain.swift", "func p() -> Int {\n    return 1\n}\n"),
    "cpp": ({"CMakeLists.txt": "project(a)\n"}, "src/plain.cpp", "int p() {\n  return 1;\n}\n"),
}
# (language, shape) -> (marker files, path, code): a file whose only functions are of the shape
SHAPES_ONLY = {
    ("javascript", "class method"): ({"package.json": "{}"}, "src/shapes.js",
                                     "export class A {\n  m() {\n    return 1;\n  }\n}\n"),
    ("typescript", "class method"): ({"package.json": "{}"}, "src/shapes.ts",
                                     "export class A {\n  m(): number {\n    return 1;\n  }\n}\n"),
    ("csharp", "property accessor"): ({"A.csproj": "<Project/>"}, "src/Shapes.cs",
                                      "namespace A;\npublic class Shapes {\n    public int P {\n        get {\n"
                                      "            return 1;\n        }\n    }\n}\n"),
    ("csharp", "event accessor"): ({"A.csproj": "<Project/>"}, "src/Shapes.cs",
                                   "namespace A;\npublic class Shapes {\n    public event System.EventHandler E {\n"
                                   "        add {\n        }\n        remove {\n        }\n    }\n}\n"),
    ("csharp", "operator"): ({"A.csproj": "<Project/>"}, "src/Shapes.cs",
                             "namespace A;\npublic struct V {\n    public static V operator +(V a, V b) {\n"
                             "        return a;\n    }\n}\n"),
    ("csharp", "conversion operator"): ({"A.csproj": "<Project/>"}, "src/Shapes.cs",
                                        "namespace A;\npublic struct W {\n    public static implicit operator int(W w) {\n"
                                        "        return 1;\n    }\n}\n"),
    ("swift", "computed property"): (_SWIFT, "Sources/App/Shapes.swift",
                                     "struct A {\n    var x: Int {\n        return 1\n    }\n}\n"),
    ("swift", "operator function"): (_SWIFT, "Sources/App/Shapes.swift",
                                     "struct V { var v: Int }\nfunc +++ (l: V, r: V) -> Int {\n"
                                     "    return l.v + r.v\n}\n"),
    # the kinds read from the tree of the parse that measures the file (queue row KN-1): each row's first sample
    **{key: (markers, path, samples["positive"][0][1]) for key, (markers, path, samples) in TREE_READ.items()},
    **{key: (markers, path, samples["positive"][0][1])
       for key, (markers, path, samples) in {**SWIFT_SAMPLES, **CSHARP_SAMPLES}.items()},
}


def _write(root: Path, files: dict) -> None:
    for path, text in files.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(text, encoding="utf-8")


def _words(root: Path, rels) -> str:
    headrace = Headrace(str(root))
    results = {rel: headrace.check_file(rel) for rel in rels}
    return _without_function_length(*_counted(results, list(rels), False)[2:])


def test_every_tree_sitter_language_has_its_samples():
    assert set(PLAIN) == set(TREE_SITTER_LANGUAGES)
    assert set(SHAPES_ONLY) == {(language, shape) for language in TREE_SITTER_LANGUAGES
                                for shape in UNMEASURED_SHAPES.get(language, {})}


def _shapes_only_case(language: str, shape: str):
    """A kind read from the tree in a file in which the rules recognize no function: without the extra no note speaks
    for it (queue row KN-1, reported to the lead), held as a strict expected failure"""
    from headrace.checkers.duplication_content import declared_functions
    if not WITH_EXTRA and (language, shape) in TREE_READ and not declared_functions(SHAPES_ONLY[(language, shape)][2],
                                                                                   language):
        return pytest.param(language, shape, marks=pytest.mark.xfail(strict=True,
                                                                         reason=NO_NOTE_WITHOUT_THE_EXTRA))
    return pytest.param(language, shape)


@pytest.mark.parametrize("language,shape", [_shapes_only_case(*key) for key in sorted(SHAPES_ONLY)])
def test_a_project_whose_only_file_holds_only_unmeasured_shapes(tmp_path, language, shape):
    markers, rel, code = SHAPES_ONLY[(language, shape)]
    _write(tmp_path, {**markers, rel: code})
    label = ROW[language].label
    expected = (f", counted without the {label} functions whose length could not be measured" if WITH_EXTRA
                else f", counted without function length for {label}")
    assert _words(tmp_path, [rel]) == expected


@pytest.mark.parametrize("language,shape", sorted(SHAPES_ONLY) + [(name, None) for name in TREE_SITTER_LANGUAGES
                                                                  if name not in UNMEASURED_SHAPES])
def test_a_measured_function_beside_the_shapes(tmp_path, language, shape):
    markers, rel, code = PLAIN[language]
    files, rels = {**markers, rel: code}, [rel]
    if shape is not None:
        shape_markers, shape_rel, shape_code = SHAPES_ONLY[(language, shape)]
        files.update({**shape_markers, shape_rel: shape_code})
        rels.append(shape_rel)
    _write(tmp_path, files)
    label = ROW[language].label
    if not WITH_EXTRA:
        expected = f", counted without function length for {label}"
    else:
        expected = f", counted without the {label} functions whose length could not be measured" if shape else ""
    assert _words(tmp_path, rels) == expected


@pytest.mark.parametrize("language", sorted(ROW))
def test_one_function_answers_and_the_writer_of_the_extra_s_note_asks_it(language):
    """Not tree-sitter's language: never wholly unmeasured by the extra's absence. Tree-sitter's: the parser's reason
    for its files, the same the writer of the note (function_lengths_unavailable) gives for a small file"""
    path = "x" + ROW[language].extensions[0]
    answer = function_length_unmeasured_here(language, path)
    if language not in TREE_SITTER_LANGUAGES:
        assert answer is None
        return
    assert answer == tree_sitter_parser.unreadable_here(path)
    assert tree_sitter_parser.function_lengths_unavailable(path, "") == answer
    assert (answer is not None) == (not WITH_EXTRA)
