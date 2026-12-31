"""The recognized forms of Java and Kotlin: the family jvm of the conformance table of the recognizers
(tests/conformance/recognized_forms.py holds the kinds, the roads, the form of a row and the guard's helpers, and
gathers the rows of every family; this file is read through it). A line that mends this family's recognizer flips its
rows here."""
from typing import List

from conformance.recognized_forms import Row, _absent

_FORBIDDEN = "forbidden_packages: [zorkpkg]\n"

ROWS: List[Row] = [
    Row("java", "declaration", "a class", "class bad_name {}\n", "bad_name", "recorded",
        "JLS 8.1, Class Declarations"),
    Row("java", "declaration", "a class in a comment", "// class bad_name {}\nclass M {}\n", "bad_name",
        "not recorded", "JLS 3.7, Comments"),
    Row("java", "import", "an import declaration", "import zorkpkg.Z;\nclass M {}\n", "zorkpkg", "recorded",
        "JLS 7.5, Import Declarations", _FORBIDDEN),
    Row("java", "import", "an import in a comment", "// import zorkpkg.Z;\nclass M {}\n", "zorkpkg", "not recorded",
        "JLS 3.7, Comments", _FORBIDDEN),
    Row("java", "scope", "a method in a class body", "class M {\n  void Bad_name() {}\n}\n", "Bad_name", "recorded",
        "JLS 8.4, Method Declarations"),
    Row("java", "scope", "a method in a class body, written in a comment", "class M {\n  // void Bad_name() {}\n}\n",
        "Bad_name", "not recorded", "JLS 3.7, Comments"),
    Row("java", "directive", "a generated-file comment", "// DO NOT EDIT\nclass bad_name {}\n", "bad_name",
        "not recorded", "docs/GUIDE.md, Java and Kotlin: a DO NOT EDIT comment in the first 20 lines marks a generated "
        "file, which skips naming"),
    _absent("java", "literal_value", "JLS 7.5: an import names a type or package by a qualified name, not a literal, "
            "and Headrace records no literal's value of Java"),
    Row("kotlin", "declaration", "a function", "fun Bad_name() {}\n", "Bad_name", "recorded",
        "Kotlin grammar, functionDeclaration"),
    Row("kotlin", "declaration", "a function in a comment", "// fun Bad_name() {}\nval x = 1\n", "Bad_name",
        "not recorded", "Kotlin grammar, LineComment"),
    Row("kotlin", "import", "an import directive", "import zorkpkg.Z\n", "zorkpkg", "recorded",
        "Kotlin grammar, importHeader", _FORBIDDEN),
    Row("kotlin", "import", "an import in a comment", "// import zorkpkg.Z\nval x = 1\n", "zorkpkg", "not recorded",
        "Kotlin grammar, LineComment", _FORBIDDEN),
    Row("kotlin", "scope", "a function in a class body", "class M {\n    fun Bad_name() {}\n}\n", "Bad_name",
        "recorded", "Kotlin grammar, classMemberDeclaration"),
    Row("kotlin", "directive", "a generated-file comment", "// DO NOT EDIT\nfun Bad_name() {}\n", "Bad_name",
        "not recorded", "docs/GUIDE.md, Java and Kotlin: a DO NOT EDIT comment in the first 20 lines marks a generated "
        "file, which skips naming"),
    _absent("kotlin", "literal_value", "Kotlin grammar, importHeader: an import names its target by an identifier "
            "path, not a literal, and Headrace records no literal's value of Kotlin"),
]
