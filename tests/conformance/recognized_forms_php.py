"""The recognized forms of PHP: the family php of the conformance table of the recognizers
(tests/conformance/recognized_forms.py holds the kinds, the roads, the form of a row and the guard's helpers, and
gathers the rows of every family; this file is read through it). A line that mends this family's recognizer flips its
rows here."""
from typing import List

from conformance.recognized_forms import Row

_FORBIDDEN = "forbidden_packages: [Zorkpkg]\n"

ROWS: List[Row] = [
    Row("php", "declaration", "a class", "<?php\nclass bad_name {}\n", "bad_name", "recorded",
        "PHP manual, Classes and Objects, The Basics"),
    Row("php", "declaration", "a class in a comment", "<?php\n// class bad_name {}\n", "bad_name", "not recorded",
        "PHP manual, Comments"),
    Row("php", "import", "a use declaration", "<?php\nuse Zorkpkg\\Z;\n", "Zorkpkg", "recorded",
        "PHP manual, Namespaces, Using namespaces: Aliasing/Importing", _FORBIDDEN),
    Row("php", "import", "a use declaration in a comment", "<?php\n// use Zorkpkg\\Z;\n", "Zorkpkg", "not recorded",
        "PHP manual, Comments", _FORBIDDEN),
    Row("php", "scope", "a method in a class body", "<?php\nclass M {\n    function Bad_name() {}\n}\n", "Bad_name",
        "recorded", "PHP manual, Classes and Objects, The Basics: methods"),
    Row("php", "directive", "a generated-file comment", "<?php\n// @generated\nclass bad_name {}\n", "bad_name",
        "not recorded", "docs/GUIDE.md, PHP: @generated in a comment of the first 20 lines marks a generated file, which "
        "skips naming"),
    Row("php", "literal_value", "the file of a require", "<?php\nrequire 'zorkvalue.php';\n", "zorkvalue", "recorded",
        "PHP manual, require and include: the operand is an expression, here a string literal"),
    # ---------- known exceptions of design K13 (each names its ledger row; its family's line turns it) ----------
    Row("php", "declaration", "a class named beyond ASCII", "<?php\nclass \u00c4rende_x {}\n", "\u00c4rende_x",
        "not recorded", "PHP manual, Classes: a class name is a PHP name, which takes bytes 0x80 to 0xff; known "
        "exception, ledger 16-8: the walker takes ASCII names only; line L4 turns it"),
    Row("php", "literal_value", "an include used as an argument", "<?php\nf(include 'zorkvalue.php');\n", "zorkvalue",
        "not recorded", "PHP manual, include: an expression, which may stand as an argument; known exception, "
        "ledger N-59: an include is read only where it ends at ; or the line; line L4 turns it"),
]
