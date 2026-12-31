"""JS/TS type-only imports (`import type ... from 'm'`, `export type ... from 'm'`) are not dependencies in the scan
results, so they do not form file-level cycles, in line with Python imports under `if TYPE_CHECKING:`.

- Left out of the scan results: `import type { T } from 'm'`, `import type D from 'm'`, `import type * as ns from 'm'`,
  `export type { T } from 'm'`, `export type * from 'm'`, and `import type X = require('m')` (regex and tree-sitter
  paths).
- Still dependencies: `import { type T, U } from 'm'` (an inline `type` modifier; U is a value import),
  `import type from 'm'` (a default import named `type`), `import X = require('m')`, and
  `import type = require('m')` (a binding named `type`).
- The layer dependency check of a single file keeps counting type-only imports, as it does for Python.
"""
from headrace import Headrace
from headrace.scanner import ProjectScanner, extract_js_imports, parse_js_symbols

TYPE_ONLY = ("import type { T } from './t';\n"
             "import type D from './d';\n"
             "import type * as types from './types';\n"
             "export type { W } from './w';\n"
             "export type * from './x';\n")
STILL_COUNTED = ("import { type U, V } from './u';\n"
                 "import type from './named-type';\n"
                 "export { Y } from './y';\n"
                 "import Z from './z';\n")


def _scan_imports(code):
    return [module for module, _ in parse_js_symbols(code)[2]]


def test_type_only_imports_are_not_scan_dependencies():
    assert _scan_imports(TYPE_ONLY) == []


def test_inline_type_modifiers_and_a_default_import_named_type_still_count():
    assert _scan_imports(STILL_COUNTED) == ["./u", "./named-type", "./y", "./z"]


def test_type_only_imports_keep_their_place_among_the_others():
    code = "import A from './a';\n" + TYPE_ONLY + "import B from './b';\n"
    assert parse_js_symbols(code)[2] == [("./a", 1), ("./b", 7)]


def test_the_single_file_dependency_check_keeps_type_only_imports():
    """extract_js_imports feeds the layer dependency check, which counts them as Python's does"""
    assert [m for m, _ in extract_js_imports(TYPE_ONLY)] == ["./t", "./d", "./types", "./w", "./x"]


def _project(tmp_path, files, rules=None):
    root = tmp_path / "proj"
    root.mkdir()
    (root / "package.json").write_text("{}\n", encoding="utf-8")
    if rules is not None:
        (root / ".headrace").mkdir()
        (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def test_scan_results_leave_type_only_imports_out(tmp_path):
    root = _project(tmp_path, {"a.ts": TYPE_ONLY + STILL_COUNTED})
    scanner = ProjectScanner(root, "typescript", gitignore=None)
    scanner._use_tree_sitter = False
    assert scanner.scan()["imports"]["a.ts"] == ["./u", "./named-type", "./y", "./z"]


def _file_cycles(root):
    return [s["cycle"] for s in Headrace(str(root)).suggest_refactoring()
            if s["type"] == "circular_dependency" and s["kind"] == "file"]


def test_a_type_only_import_does_not_close_a_file_level_cycle(tmp_path):
    files = {"src/a.ts": "import { b } from './b';\nexport const a = 1;\n",
             "src/b.ts": "import type { A } from './a';\nexport const b = 2;\n"}
    assert _file_cycles(_project(tmp_path, files)) == []
    files["src/b.ts"] = "import { a } from './a';\nexport const b = 2;\n"
    (tmp_path / "value").mkdir()
    assert _file_cycles(_project(tmp_path / "value", files)) == [["src/a.ts", "src/b.ts"]]


LAYERED = ("layers:\n"
           "  - name: core\n    pattern: \"src/core/**\"\n    forbidden_dependencies: [\"ui\"]\n"
           "  - name: ui\n    pattern: \"src/ui/**\"\n    forbidden_dependencies: []\n")


def test_the_layer_dependency_check_still_flags_a_type_only_import(tmp_path):
    files = {"src/core/a.ts": "import type { Widget } from '../ui/widget';\nexport const a = 1;\n",
             "src/ui/widget.ts": "export type Widget = { id: number };\n"}
    result = Headrace(str(_project(tmp_path, files, rules=LAYERED))).check_file("src/core/a.ts")
    assert [v.line for v in result.violations if v.type == "dependency"] == [1]


# ---------- import type X = require('m') ----------

TYPE_ONLY_REQUIRE = ("import type Config = require('./config');\n"
                     "import type\n  Other = require('./other');\n")
VALUE_REQUIRE = ("import Config = require('./config');\n"
                 "import type = require('./named-type');\n"
                 "const type = require('./plain');\n"
                 "const loaded = require('./loaded');\n")


def test_a_type_only_import_equals_require_is_not_a_scan_dependency():
    assert _scan_imports(TYPE_ONLY_REQUIRE) == []


def test_value_import_equals_and_plain_require_still_count():
    """import X = require('m') imports a value; `import type = ...` names a binding `type`"""
    assert _scan_imports(VALUE_REQUIRE) == ["./config", "./named-type", "./plain", "./loaded"]


def test_the_single_file_dependency_check_keeps_a_type_only_import_equals_require():
    assert [m for m, _ in extract_js_imports(TYPE_ONLY_REQUIRE)] == ["./config", "./other"]


def test_a_type_only_import_equals_require_does_not_close_a_file_level_cycle(tmp_path):
    files = {"src/a.ts": "import B = require('./b');\nexport const a = 1;\n",
             "src/b.ts": "import type A = require('./a');\nexport const b = 2;\n"}
    assert _file_cycles(_project(tmp_path, files)) == []


def test_the_tree_sitter_path_leaves_a_type_only_import_equals_require_out():
    import pytest
    from headrace import tree_sitter_parser
    parser = tree_sitter_parser.get_tree_sitter_parser()
    if "typescript" not in parser.get_supported_languages():
        pytest.skip("the tree-sitter grammar for TypeScript is not installed")
    imports = parser.parse_file("a.ts", "import type A = require('./a');\nimport B = require('./b');\n").imports
    assert [entry["line"] for entry in imports] == [2]
    assert "./b" in imports[0]["statement"]


def test_only_the_import_keyword_makes_a_require_type_only():
    """reimport and obj.import are not the import keyword; typed, atype and importtype hold no type keyword"""
    code = ("reimport type X = require('./x');\n"
            "obj.import type Y = require('./y');\n"
            "import typed Z = require('./z');\n"
            "import atype W = require('./w');\n"
            "importtype V = require('./v');\n")
    assert _scan_imports(code) == ["./x", "./y", "./z", "./w", "./v"]


def test_a_type_only_import_equals_require_on_the_first_line_of_a_file_ending_in_an_identifier():
    """When import starts the file there is no character before it, so the last character of the text (here X, an
    identifier character, as the file has no final line break) is not read as the one before import"""
    code = "import type X = require('./x');\nexport let value: X"
    assert _scan_imports(code) == []
    assert [m for m, _ in extract_js_imports(code)] == ["./x"]


def test_a_four_letter_word_in_place_of_type_keeps_the_require_a_dependency():
    """Only the keyword type makes it type-only: another word of the same length does not"""
    assert _scan_imports("import abcd X = require('./m')") == ["./m"]
