"""The recognized forms of C++: the family cpp of the conformance table of the recognizers
(tests/conformance/recognized_forms.py holds the kinds, the roads, the form of a row and the guard's helpers, and
gathers the rows of every family; this file is read through it). A line that mends this family's recognizer flips its
rows here."""
from typing import List

from conformance.recognized_forms import Row

_FORBIDDEN = "forbidden_packages: [zorkpkg]\n"

ROWS: List[Row] = [
    Row("cpp", "declaration", "a class", "class bad_name {};\n", "bad_name", "recorded", "C++ [class.pre]"),
    Row("cpp", "declaration", "a class in a comment", "// class bad_name {};\nint x;\n", "bad_name", "not recorded",
        "C++ [lex.comment]"),
    Row("cpp", "import", "an include directive", "#include <zorkpkg/z.h>\n", "zorkpkg", "recorded",
        "C++ [cpp.include]", _FORBIDDEN),
    Row("cpp", "import", "an include in a comment", "// #include <zorkpkg/z.h>\nint x;\n", "zorkpkg", "not recorded",
        "C++ [lex.comment]", _FORBIDDEN),
    Row("cpp", "scope", "a member function in a class body", "class M {\n  void Bad_Name() {}\n};\n", "Bad_Name",
        "recorded", "C++ [class.mfct]"),
    Row("cpp", "directive", "a generated-file comment", "// DO NOT EDIT\nclass bad_name {};\n", "bad_name",
        "not recorded", "docs/GUIDE.md, C++: a DO NOT EDIT comment in the first 5 lines marks a generated file, which "
        "skips naming"),
    Row("cpp", "literal_value", "the header name of an include", '#include "zorkvalue.h"\n', "zorkvalue",
        "recorded", "C++ [cpp.include]: a q-char-sequence"),
]
