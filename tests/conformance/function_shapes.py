"""The shapes of function each language's documents say function length measures, or say it does not (stage S0,
brief b, review finding 14): one small file per language and shape, holding one function of that shape longer than
SHAPE_LIMIT lines and nothing else long, for tests/test_conformance_languages.py.

How it was gathered: the README's paragraph per language under "A few conventions matter when you read the results"
(which functions the extra measures) and "JS/TS recognition is approximate" under "Known limitations" (what the
JavaScript/TypeScript rules recognize). MEASURED: the documents say the shape is measured; NOT_MEASURED: the documents
say it is not (Swift's computed properties and operators, the methods of a JavaScript/TypeScript class, which the
rules do not recognize)."""
from typing import Dict, NamedTuple

MEASURED, NOT_MEASURED = "measured", "not measured"
SHAPE_LIMIT = 4


class Shape(NamedTuple):
    """A file holding one long function of the shape: its path, its text, the name the finding gives, and what the
    documents say"""
    path: str
    text: str
    name: str
    documents: str


def _lines(statement: str, indent: str) -> str:
    return "".join(f"{indent}{statement}\n" for _ in range(6))


_PY = _lines("value = value + 1", "        ")
_C = _lines("value = value + 1;", "        ")
_GO = _lines("value = value + 1", "\t")
_KT = _lines("value = value + 1", "        ")
_R = _lines("value <- value + 1", "    ")


def _s(path, text, name, documents=MEASURED):
    return Shape(path, text, name, documents)


SHAPES: Dict[str, Dict[str, Shape]] = {
    "python": {
        "function": _s("src/f.py", "def long_one(value):\n" + _lines("value = value + 1", "    ") + "    return value\n",
                       "long_one"),
        "method": _s("src/m.py", "class Holder:\n    def long_one(self, value):\n" + _PY + "        return value\n",
                     "long_one"),
        "nested function": _s("src/n.py", "def outer():\n    def long_one(value):\n" + _PY
                              + "        return value\n    return long_one\n", "long_one"),
    },
    "javascript": {
        "function": _s("src/f.js", "function longOne(value) {\n" + _C + "  return value;\n}\n", "longOne"),
        "arrow function": _s("src/a.js", "const longOne = (value) => {\n" + _C + "  return value;\n};\n", "longOne"),
        "class method": _s("src/m.js", "class Holder {\n  longOne(value) {\n" + _C + "    return value;\n  }\n}\n",
                           "longOne", NOT_MEASURED),
    },
    "go": {
        "function": _s("src/f.go", "package src\n\nfunc LongOne(value int) int {\n" + _GO + "\treturn value\n}\n",
                       "LongOne"),
        "method": _s("src/m.go", "package src\n\ntype Holder struct{}\n\nfunc (h Holder) LongOne(value int) int {\n"
                     + _GO + "\treturn value\n}\n", "LongOne"),
    },
    "java": {
        "method": _s("src/M.java", "class M {\n    int longOne(int value) {\n" + _C + "        return value;\n"
                     "    }\n}\n", "longOne"),
        "constructor": _s("src/C.java", "class C {\n    int value;\n    C(int value) {\n" + _C + "    }\n}\n", "C"),
    },
    "kotlin": {
        "function": _s("src/F.kt", "fun longOne(start: Int): Int {\n    var value = start\n" + _KT
                       + "    return value\n}\n", "longOne"),
        "method": _s("src/M.kt", "class M {\n    fun longOne(start: Int): Int {\n        var value = start\n" + _KT
                     + "        return value\n    }\n}\n", "longOne"),
        "nested function": _s("src/N.kt", "fun outer(): Int {\n    fun longOne(start: Int): Int {\n"
                              "        var value = start\n" + _KT + "        return value\n    }\n"
                              "    return longOne(1)\n}\n", "longOne"),
    },
    "rust": {
        "function": _s("src/f.rs", "pub fn long_one(mut value: i32) -> i32 {\n" + _C + "    value\n}\n", "long_one"),
        "method": _s("src/m.rs", "pub struct Holder;\nimpl Holder {\n    pub fn long_one(&self, mut value: i32) -> i32 {\n"
                     + _C + "        value\n    }\n}\n", "long_one"),
        "nested function": _s("src/n.rs", "pub fn outer() -> i32 {\n    fn long_one(mut value: i32) -> i32 {\n" + _C
                              + "        value\n    }\n    long_one(1)\n}\n", "long_one"),
    },
    "php": {
        "function": _s("src/f.php", "<?php\nfunction longOne($value)\n{\n" + _C.replace("value", "$value")
                       + "    return $value;\n}\n", "longOne"),
        "method": _s("src/M.php", "<?php\nclass M\n{\n    public function longOne($value)\n    {\n"
                     + _C.replace("value", "$value") + "        return $value;\n    }\n}\n", "longOne"),
        "nested function": _s("src/n.php", "<?php\nfunction outer()\n{\n    function longOne($value)\n    {\n"
                              + _C.replace("value", "$value") + "        return $value;\n    }\n}\n", "longOne"),
    },
    "csharp": {
        "method": _s("src/M.cs", "class M\n{\n    int LongOne(int value)\n    {\n" + _C + "        return value;\n"
                     "    }\n}\n", "LongOne"),
        "constructor": _s("src/C.cs", "class C\n{\n    int value;\n    C(int value)\n    {\n" + _C + "    }\n}\n", "C"),
        "local function": _s("src/L.cs", "class L\n{\n    int Outer()\n    {\n        int LongOne(int value)\n"
                             "        {\n" + _C + "            return value;\n        }\n        return LongOne(1);\n"
                             "    }\n}\n", "LongOne"),
    },
    "swift": {
        "function": _s("src/F.swift", "func longOne(_ start: Int) -> Int {\n    var value = start\n" + _KT
                       + "    return value\n}\n", "longOne"),
        "method": _s("src/M.swift", "struct M {\n    func longOne(_ start: Int) -> Int {\n        var value = start\n"
                     + _KT + "        return value\n    }\n}\n", "longOne"),
        "initializer": _s("src/I.swift", "struct I {\n    var value: Int\n    init(_ start: Int) {\n"
                          "        value = start\n" + _KT + "    }\n}\n", "init"),
        "computed property": _s("src/P.swift", "struct P {\n    var longOne: Int {\n        var value = 0\n" + _KT
                                + "        return value\n    }\n}\n", "longOne", NOT_MEASURED),
        "operator function": _s("src/O.swift", "struct O {\n    var raw: Int\n"
                                "    static func + (left: O, right: O) -> O {\n        var value = left.raw\n" + _KT
                                + "        return O(raw: value + right.raw)\n    }\n}\n", "+", NOT_MEASURED),
    },
    "cpp": {
        "function": _s("src/f.cpp", "int long_one(int value) {\n" + _C + "    return value;\n}\n", "long_one"),
        "method": _s("src/m.cpp", "class Holder {\npublic:\n    int long_one(int value) {\n" + _C
                     + "        return value;\n    }\n};\n", "long_one"),
        "method outside its class": _s("src/o.cpp", "class Holder {\npublic:\n    int long_one(int value);\n};\n"
                                       "int Holder::long_one(int value) {\n" + _C + "    return value;\n}\n",
                                       "long_one"),
    },
    "r": {
        "function": _s("R/f.R", "long_one <- function(value) {\n" + _R + "  value\n}\n", "long_one"),
        "R6 member": _s("R/m.R", "Holder <- R6::R6Class(\"Holder\", public = list(\n  long_one = function(value) {\n"
                        + _R + "    value\n  }\n))\n", "long_one"),
        "nested function": _s("R/n.R", "outer <- function() {\n  long_one <- function(value) {\n" + _R
                              + "    value\n  }\n  long_one(1)\n}\n", "long_one"),
    },
}
SHAPES["typescript"] = {shape: item._replace(path=item.path.replace(".js", ".ts"))
                        for shape, item in SHAPES["javascript"].items()}
