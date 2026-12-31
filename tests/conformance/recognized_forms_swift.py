"""The recognized forms of Swift: the family swift of the conformance table of the recognizers
(tests/conformance/recognized_forms.py holds the kinds, the roads, the form of a row and the guard's helpers, and
gathers the rows of every family; this file is read through it). A line that mends this family's recognizer flips its
rows here."""
from typing import List

from conformance.recognized_forms import Row, _absent

_FORBIDDEN = "forbidden_packages: [Zorkpkg]\n"

ROWS: List[Row] = [
    Row("swift", "declaration", "a function", "func Bad_name() {}\n", "Bad_name", "recorded",
        "Swift reference, Declarations, Function Declaration"),
    Row("swift", "declaration", "a function in a comment", "// func Bad_name() {}\nlet x = 1\n", "Bad_name",
        "not recorded", "Swift reference, Lexical Structure, Comments"),
    Row("swift", "import", "an import declaration", "import Zorkpkg\n", "Zorkpkg", "recorded",
        "Swift reference, Declarations, Import Declaration", _FORBIDDEN),
    Row("swift", "import", "an import in a comment", "// import Zorkpkg\nlet x = 1\n", "Zorkpkg", "not recorded",
        "Swift reference, Lexical Structure, Comments", _FORBIDDEN),
    Row("swift", "scope", "a method in a structure", "struct S {\n    func Bad_name() {}\n}\n", "Bad_name",
        "recorded", "Swift reference, Declarations, Structure Declaration"),
    Row("swift", "directive", "a generated-file comment", "// DO NOT EDIT\nfunc Bad_name() {}\n", "Bad_name",
        "not recorded", "docs/GUIDE.md, Swift: a DO NOT EDIT comment in the first 5 lines marks a generated file, which "
        "skips naming"),
    _absent("swift", "literal_value", "Swift reference, Import Declaration: an import names a module by a path of "
            "identifiers, not a literal, and Headrace records no literal's value of a Swift source file"),
    # ---------- known exceptions of design K13 (each names its ledger row; its family's line turns it) ----------
    Row("swift", "declaration", "an attribute with a blank before its arguments",
        "@available (iOS 13, *) func Bad_name() {}\n", "Bad_name", "not recorded",
        "Swift reference, Attributes: blanks may stand before the argument clause; known exception, ledger 15-4: "
        "naming reads no declaration after such an attribute; line L6 turns it. roads: the checks only; the scan "
        "records the function (two roads, two answers today, a fault of its own)",
        roads=("check_file", "check_new_code")),
    Row("swift", "declaration", "a name whose head is an emoji", "func \U0001f600Bad_name() {}\n", "Bad_name",
        "not recorded", "Swift reference, Identifiers: identifier-head holds U+1F600; known exception, ledger 15-5: "
        "naming reads no such name; line L6 turns it. roads: the checks only; the scan records the function (two "
        "roads, two answers today, a fault of its own)", roads=("check_file", "check_new_code")),
]
