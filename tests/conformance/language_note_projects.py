"""The projects of the notes of checks not made for a file's language and of the shapes of function the function
length check does not measure (ruling Q10 of the designer's reply of 2026-11-24), for tests/test_core_language_notes.py,
and the values main (edf61710) gave for them (language_note_values), which the notes must leave unchanged.

Each project is a dictionary of files; the sample of a language and the shape files are those of the conformance
suite (language_samples.SAMPLES, function_shapes.SHAPES); the two directories hold files with and without the shapes.
"""
import json
from pathlib import Path
from typing import Dict, Tuple

from conformance.function_shapes import SHAPE_LIMIT, SHAPES
from conformance.language_samples import RULES, SAMPLES
from conformance.languages import MARKERS

_CLASS_METHOD = "class Holder {\n  longOne(value) {\n    return value;\n  }\n}\nmodule.exports = Holder;\n"
_FUNCTION = "function plain(value) {\n  return value;\n}\nmodule.exports = plain;\n"
_TS_FUNCTION = "export function twice(value: number): number {\n  return value * 2;\n}\n"
_COMPUTED = "struct P {\n    var doubled: Int {\n        return 2\n    }\n}\n"
_OPERATOR = "struct O {\n    var raw: Int\n    static func + (left: O, right: O) -> O {\n        return left\n    }\n}\n"
_SWIFT_FUNCTION = "func plain(_ value: Int) -> Int {\n    return value\n}\n"
_NO_TESTS = "test_presence:\n  enabled: false\n"

# The two directories: the JavaScript one holds a TypeScript file, one JavaScript file with a class method and one
# without; the Swift one a computed property, an operator function and a function in three files
DIRECTORIES: Dict[str, Dict[str, str]] = {
    "javascript": {"package.json": "{}\n", "src/holder.js": _CLASS_METHOD, "src/plain.js": _FUNCTION,
                   "src/twice.ts": _TS_FUNCTION, ".headrace/rules.yaml": _NO_TESTS},
    "swift": {"Package.swift": "// swift-tools-version:5.9\n", "Sources/App/P.swift": _COMPUTED,
              "Sources/App/O.swift": _OPERATOR, "Sources/App/F.swift": _SWIFT_FUNCTION,
              ".headrace/rules.yaml": _NO_TESTS},
}
# The file of each directory whose single-file check the exit code is compared for
DIRECTORY_FILES = {"javascript": "src/holder.js", "swift": "Sources/App/P.swift"}


def write(root: Path, files: Dict[str, str]) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def sample_project(root: Path, language: str) -> Tuple[Path, str]:
    """The conformance sample of the language (every check would find something in its subject), and the subject"""
    sample = SAMPLES[language]
    write(root, sample["files"])
    write(root, {".headrace/rules.yaml": RULES.format(language=language, views=sample["views"],
                                                     repositories=sample["repositories"])})
    return root, sample["subject"]


def shape_project(root: Path, language: str) -> Path:
    """The shape files of the language beside its first marker, as the conformance suite checks them"""
    files = dict(next(iter(MARKERS[language].values())))
    files.update({shape.path: shape.text for shape in SHAPES[language].values()})
    files[".headrace/rules.yaml"] = (f"language: {language}\nsize:\n  max_function_lines: {SHAPE_LIMIT}\n"
                                   "test_presence:\n  enabled: false\n")
    return write(root, files)


def verdict(result) -> Dict:
    """What the notes must leave unchanged of a result (an object or a dictionary): its score, go-ahead, risk level
    and summary"""
    get = result.get if isinstance(result, dict) else lambda key: getattr(result, key)
    return {key: get(key) for key in ("risk_score", "go_ahead", "risk_level", "summary")}


def main_values() -> Dict:
    """The values main gave (language_note_values.json), by environment ("tree-sitter" or "no tree-sitter")"""
    return json.loads((Path(__file__).with_name("language_note_values.json")).read_text(encoding="utf-8"))
