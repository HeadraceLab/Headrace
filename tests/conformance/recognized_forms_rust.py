"""The recognized forms of Rust: the family rust of the conformance table of the recognizers
(tests/conformance/recognized_forms.py holds the kinds, the roads, the form of a row and the guard's helpers, and
gathers the rows of every family; this file is read through it). A line that mends this family's recognizer flips its
rows here."""
from typing import List

from conformance.recognized_forms import Row

_FORBIDDEN = "forbidden_packages: [zorkpkg]\n"

ROWS: List[Row] = [
    Row("rust", "declaration", "a function", "fn BadName() {}\n", "BadName", "recorded",
        "Rust reference, Items, Functions"),
    Row("rust", "declaration", "a function in a comment", "// fn BadName() {}\nfn ok() {}\n", "BadName",
        "not recorded", "Rust reference, Comments"),
    Row("rust", "import", "a use declaration", "use zorkpkg::Z;\n", "zorkpkg", "recorded",
        "Rust reference, Use declarations", _FORBIDDEN),
    Row("rust", "import", "a use declaration in a comment", "// use zorkpkg::Z;\nfn ok() {}\n", "zorkpkg",
        "not recorded", "Rust reference, Comments", _FORBIDDEN),
    Row("rust", "scope", "a function of an implementation", "struct S;\n\nimpl S {\n    fn BadName(&self) {}\n}\n",
        "BadName", "recorded", "Rust reference, Implementations: associated functions"),
    Row("rust", "directive", "a generated-file comment", "// @generated\nfn BadName() {}\n", "BadName", "not recorded",
        "docs/GUIDE.md, Rust: // @generated in a comment of the first 20 lines marks a generated file, which skips naming"),
    Row("rust", "literal_value", "the path attribute of a module", '#[path = "zorkvalue.rs"]\nmod m;\n', "zorkvalue",
        "recorded", "Rust reference, Modules, The path attribute: the value is a string literal"),
    # ---------- design K13, line L7: Rust read as Rust reads it (ledger 14-8, 14-9, 14-14, N-196) ----------
    Row("rust", "declaration", "a visibility across lines", "pub(\n    crate\n) fn BadName() {}\n", "BadName",
        "recorded", "Rust reference, Visibility and privacy: pub(crate) may span lines (ledger 14-9)"),
    Row("rust", "directive", "a lint inside a comment of an allow", "#[allow(dead_code /*, non_snake_case, */)]\n"
        "fn BadName() {}\n", "BadName", "recorded",
        "Rust reference, Comments and Attributes: a comment in an attribute is whitespace, so it allows no lint "
        "(ledger 14-8)"),
    Row("rust", "directive", "a lint of an allow", "#[allow(dead_code, non_snake_case)]\nfn BadName() {}\n",
        "BadName", "not recorded", "Rust reference, Diagnostics attributes: allow(non_snake_case) turns the lint off"),
    Row("rust", "directive", "a cfg word inside a comment", '#[cfg(unix /*, not(feature = "zorkword"), */)]\nmod m;\n',
        "zorkword", "not recorded", "Rust reference, Comments and Conditional compilation: a comment in a cfg "
        "predicate is whitespace (ledger 14-8); roads: the scan, which keeps a module's cfg predicate", roads=("scan",)),
    Row("rust", "directive", "a cfg word", '#[cfg(all(unix, not(feature = "zorkword")))]\nmod m;\n', "zorkword",
        "recorded", "Rust reference, Conditional compilation; roads: the scan, which keeps a module's cfg predicate",
        roads=("scan",)),
    Row("rust", "directive", "an inner allow inside a macro's braces",
        "m! {\n    #![allow(non_snake_case)]\n}\n\nfn BadName() {}\n", "BadName", "recorded",
        "Rust reference, Attributes: an inner attribute applies to the item or block it is in, never to the "
        "enclosing one (ledger 14-14)"),
    Row("rust", "directive", "an inner allow of the file", "#![allow(non_snake_case)]\n\nfn BadName() {}\n",
        "BadName", "not recorded", "Rust reference, Attributes: an inner attribute at the top of a file applies to "
        "its module"),
    Row("rust", "literal_value", "an escaped quote in a path attribute", '#[path = "zork\\"quoted.rs"]\nmod m;\n',
        "quoted.rs", "recorded", "Rust reference, Tokens, String literals: \\\" is a quote escape; Modules, The path "
        "attribute (ledger N-196)"),
    Row("rust", "literal_value", "a hex escape in a path attribute", '#[path = "zork\\x76alue.rs"]\nmod m;\n',
        "zorkvalue", "recorded", "Rust reference, Tokens, String literals: \\x76 is v; Modules, The path attribute "
        "(ledger N-196)"),
    # ---------- known exceptions of design K13 (each names its ledger row, which stays open) ----------
    Row("rust", "declaration", "a function in a const item's block",
        "const _: () = {\n    struct S;\n    impl S {\n        pub fn BadName() {}\n    }\n};\n", "BadName",
        "not recorded", "Rust reference, Constant items and Block expressions: the block's items are items; "
        "docs/GUIDE.md, Rust recognition is approximate: the functions are the fn items at every level; known exception, "
        "ledger 14-10, not in this version: the const's initializer is passed over whole"),
    Row("rust", "declaration", "a function in a static item's block",
        "static S: () = {\n    struct T;\n    impl T {\n        pub fn BadName() {}\n    }\n};\n", "BadName",
        "not recorded", "Rust reference, Static items and Block expressions: the block's items are items; known "
        "exception, ledger 14-10, not in this version: the static's initializer is passed over whole"),
]
