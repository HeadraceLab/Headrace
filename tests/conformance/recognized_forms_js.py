"""The recognized forms of JavaScript and TypeScript: the family js of the conformance table of the recognizers
(tests/conformance/recognized_forms.py holds the kinds, the roads, the form of a row and the guard's helpers, and
gathers the rows of every family; this file is read through it). A line that mends this family's recognizer flips its
rows here."""
from typing import List

from conformance.recognized_forms import Row, _absent

_FORBIDDEN = "forbidden_packages: [zorkpkg]\n"

# JavaScript's rows; TypeScript's are the same forms in TypeScript files (ROWS below), read by the family's one reader
_JAVASCRIPT: List[Row] = [
    Row("javascript", "declaration", "a function", "function bad_name() {\n  return 1;\n}\n", "bad_name", "recorded",
        "ECMAScript, Function Definitions"),
    Row("javascript", "declaration", "a function in a comment", "// function bad_name() {}\nlet x = 1;\n", "bad_name",
        "not recorded", "ECMAScript, Comments"),
    Row("javascript", "import", "an import declaration", "import x from 'zorkpkg';\n", "zorkpkg", "recorded",
        "ECMAScript, Imports", _FORBIDDEN),
    Row("javascript", "import", "an import in a comment", "// import x from 'zorkpkg';\nlet x = 1;\n", "zorkpkg",
        "not recorded", "ECMAScript, Comments", _FORBIDDEN),
    Row("javascript", "scope", "a method in a class body", "class M {\n  bad_name() {\n    return 1;\n  }\n}\n",
        "bad_name", "not recorded", "ECMAScript, Class Definitions: ClassElement, MethodDefinition; the documented "
        "reading: the rules recognize function declarations, arrow functions, function expressions and generators, "
        "not the methods of a class (docs/GUIDE.md, \"JS/TS recognition is approximate\": scan results, naming and "
        "duplicate detection share the same rules, and class methods have no function keyword and are not counted)"),
    Row("javascript", "literal_value", "the module specifier of require", "const z = require('zorkvalue');\n",
        "zorkvalue", "recorded", "ECMAScript, String Literals: the string value of the literal"),
    Row("javascript", "scope", "a function in a function", "function outer() {\n  function bad_name() {}\n}\n",
        "bad_name", "recorded", "ECMAScript, Function Definitions: a FunctionDeclaration in a function body"),
    # ---------- known exceptions of design K13 (each names its ledger row; its family's line turns it) ----------
    Row("javascript", "literal_value", "a template with a hole as require's argument",
        "const z = require(`zorkvalue${v}`);\n", "zorkvalue", "recorded",
        "ECMAScript, Template Literals: a template with a substitution has no fixed value; known exception, ledger "
        "N-77: its text is taken as a path; line L3 turns it"),
]

ROWS: List[Row] = _JAVASCRIPT + [row._replace(language="typescript") for row in _JAVASCRIPT] + [
    _absent(language, "directive", "Headrace reads no directive of JavaScript or TypeScript: the family has no "
            "generated-file rule (language_table.FamilyRow) and no suppression comment")
    for language in ("javascript", "typescript")]
