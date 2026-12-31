"""The kinds of function each family's reader records, each measured by the function length check or named by a note
(queue row SR-1, the guard over the kinds): the shapes of function_shapes.SHAPES and the kinds below, one small file
per language and kind holding one function of that kind longer than SHAPE_LIMIT lines and nothing else long, for
tests/test_function_kinds.py.

Each kind says what the check does with it: MEASURED (a size finding names it), NOT_MEASURED (its row of
language_checks.UNMEASURED_SHAPES names it in the file's note; row, where the kind is named under another kind's row,
as an indexer's accessors under the property accessors), or UNSAID: neither measured nor named, a finding of SR-1's
measurement reported to the lead and held here as an expected failure, so that a repair is seen."""
from typing import Dict

from conformance.function_shapes import MEASURED, NOT_MEASURED, SHAPES, Shape, _lines

UNSAID = "neither measured nor named"
# kind -> the row of UNMEASURED_SHAPES that names it, where it is not the kind itself
ROWS = {("csharp", "indexer accessor"): "property accessor", ("csharp", "expression-bodied property"): "property accessor",
        ("javascript", "class getter"): "class method", ("typescript", "class getter"): "class method",
        ("javascript", "constructor"): "class method", ("typescript", "constructor"): "class method",
        ("csharp", "explicit interface operator"): "operator"}

_C = _lines("value = value + 1;", "        ")
_C3 = _lines("value = value + 1;", "            ")
_GO = _lines("value = value + 1", "\t")
_KT = _lines("value = value + 1", "        ")
_R = _lines("value <- value + 1", "    ")
_PHP = _C.replace("value", "$value")


def _k(path, text, name, documents=MEASURED):
    return Shape(path, text, name, documents)


ADDED: Dict[str, Dict[str, Shape]] = {
    "python": {
        "async function": _k("src/af.py", "async def long_one(value):\n" + _lines("value = value + 1", "    ")
                             + "    return value\n", "long_one"),
        "lambda": _k("src/la.py", "def long_one(value):\n    f = (lambda v:\n" + _lines("v +", "        ")
                     + "        v)\n    return f(value)\n", "long_one"),
    },
    "javascript": {
        "generator function": _k("src/g.js", "function* longOne(value) {\n" + _C + "  yield value;\n}\n", "longOne"),
        "function expression": _k("src/fe.js", "const longOne = function (value) {\n" + _C + "  return value;\n};\n",
                                  "longOne"),
        "class getter": _k("src/cg.js", "class Holder {\n  get longOne() {\n    let value = 1;\n" + _C
                           + "    return value;\n  }\n}\n", "longOne", NOT_MEASURED),
        "constructor": _k("src/ct.js", "class Holder {\n  constructor(value) {\n" + _C + "    this.value = value;\n"
                          "  }\n}\n", "constructor", NOT_MEASURED),
        "object literal method": _k("src/om.js", "const holder = {\n  longOne(value) {\n" + _C
                                    + "    return value;\n  },\n};\nmodule.exports = holder;\n", "longOne", NOT_MEASURED),
        "arrow function in a class field": _k("src/af.js", "class Holder {\n  longOne = (value) => {\n" + _C
                                              + "    return value;\n  };\n}\n", "longOne", NOT_MEASURED),
        "callback": _k("src/cb.js", "function longOne(items) {\n  return items.map((value) => {\n" + _C
                       + "    return value;\n  });\n}\n", "longOne"),
    },
    "go": {
        "function literal": _k("src/l.go", "package src\n\nfunc LongOne(value int) int {\n\tf := func() int {\n" + _GO
                               + "\t\treturn value\n\t}\n\treturn f()\n}\n", "LongOne"),
        "function literal at package level": _k("src/p.go", "package src\n\nvar LongOne = func(value int) int {\n"
                                                + _GO + "\treturn value\n}\n", "LongOne", NOT_MEASURED),
    },
    "java": {
        "lambda": _k("src/L.java", "class L {\n    int longOne(int start) {\n        java.util.function.IntUnaryOperator f"
                     " = value -> {\n" + _C3 + "            return value;\n        };\n        return f.applyAsInt(start);"
                     "\n    }\n}\n", "longOne"),
        "static initializer": _k("src/S.java", "class S {\n    static int value;\n    static {\n" + _C + "    }\n}\n",
                                 "static", NOT_MEASURED),
        "interface default method": _k("src/D.java", "interface D {\n    default int longOne(int value) {\n" + _C
                                       + "        return value;\n    }\n}\n", "longOne"),
        "enum method": _k("src/E.java", "enum E {\n    A;\n    int longOne(int value) {\n" + _C
                          + "        return value;\n    }\n}\n", "longOne"),
    },
    "kotlin": {
        "secondary constructor": _k("src/C.kt", "class C(val v: Int) {\n    constructor(start: Int, x: Int) : this(start) {"
                                    "\n        var value = start\n" + _KT + "    }\n}\n", "constructor", NOT_MEASURED),
        "init block": _k("src/I.kt", "class I(start: Int) {\n    init {\n        var value = start\n" + _KT + "    }\n}\n",
                         "init", NOT_MEASURED),
        "property getter": _k("src/G.kt", "class G {\n    val longOne: Int\n        get() {\n            var value = 0\n"
                              + _lines("value = value + 1", "            ") + "            return value\n        }\n}\n",
                              "longOne", NOT_MEASURED),
        "lambda": _k("src/L.kt", "fun longOne(start: Int): Int {\n    val f = { v: Int ->\n        var value = v\n" + _KT
                     + "        value\n    }\n    return f(start)\n}\n", "longOne"),
    },
    "rust": {
        "trait default method": _k("src/t.rs", "pub trait Holder {\n    fn long_one(&self, mut value: i32) -> i32 {\n"
                                   + _C + "        value\n    }\n}\n", "long_one"),
        "closure": _k("src/c.rs", "pub fn long_one(start: i32) -> i32 {\n    let f = |mut value: i32| {\n" + _C
                      + "        value\n    };\n    f(start)\n}\n", "long_one"),
    },
    "php": {
        "closure": _k("src/c.php", "<?php\nfunction longOne($start)\n{\n    $f = function ($value) {\n" + _PHP
                      + "        return $value;\n    };\n    return $f($start);\n}\n", "longOne"),
        "closure at file level": _k("src/fl.php", "<?php\n$longOne = function ($value) {\n" + _PHP
                                    + "    return $value;\n};\n", "longOne", NOT_MEASURED),
        "trait method": _k("src/T.php", "<?php\ntrait T\n{\n    public function longOne($value)\n    {\n" + _PHP
                           + "        return $value;\n    }\n}\n", "longOne"),
    },
    "csharp": {
        "destructor": _k("src/D.cs", "class D\n{\n    int value;\n    ~D()\n    {\n" + _C + "    }\n}\n", "~D"),
        "operator": _k("src/O.cs", "struct O\n{\n    int value;\n    public static O operator +(O a, O b)\n    {\n"
                       "        var value = a.value;\n" + _C + "        return a;\n    }\n}\n", "operator+", NOT_MEASURED),
        "conversion operator": _k("src/V.cs", "struct V\n{\n    public static implicit operator int(V v)\n    {\n"
                                  "        var value = 0;\n" + _C + "        return value;\n    }\n}\n", "operator int",
                                  NOT_MEASURED),
        "property accessor": _k("src/P.cs", "class P\n{\n    int LongOne\n    {\n        get\n        {\n"
                                "            var value = 0;\n" + _C3 + "            return value;\n        }\n    }\n}\n",
                                "LongOne", NOT_MEASURED),
        "expression-bodied property": _k("src/X.cs", "class X\n{\n    int value;\n    int LongOne =>\n"
                                         + _lines("value +", "        ") + "        value;\n}\n", "LongOne",
                                         NOT_MEASURED),
        "indexer accessor": _k("src/I.cs", "class I\n{\n    int this[int start]\n    {\n        get\n        {\n"
                               "            var value = start;\n" + _C3 + "            return value;\n        }\n    }\n}\n",
                               "this", NOT_MEASURED),
        "event accessor": _k("src/E.cs", "class E\n{\n    event System.EventHandler Changed\n    {\n        add\n"
                             "        {\n            var value = 0;\n" + _C3 + "        }\n        remove { }\n    }\n}\n",
                             "Changed", NOT_MEASURED),
        "lambda": _k("src/La.cs", "class La\n{\n    int LongOne(int start)\n    {\n        System.Func<int, int> f = v =>\n"
                     "        {\n            var value = v;\n" + _C3 + "            return value;\n        };\n"
                     "        return f(start);\n    }\n}\n", "LongOne"),
        "lambda in a field initialiser": _k("src/Lf.cs", "class Lf\n{\n    System.Func<int, int> longOne = v =>\n    {\n"
                                            "        var value = v;\n" + _C + "        return value;\n    };\n}\n",
                                            "longOne", NOT_MEASURED),
    },
    "swift": {
        "deinitializer": _k("src/De.swift", "class De {\n    var value = 0\n    deinit {\n" + _KT + "    }\n}\n", "deinit"),
        "subscript": _k("src/Su.swift", "struct Su {\n    subscript(start: Int) -> Int {\n        var value = start\n"
                        + _KT + "        return value\n    }\n}\n", "subscript"),
        "local function": _k("src/Lo.swift", "func outer() -> Int {\n    func longOne(_ start: Int) -> Int {\n"
                             "        var value = start\n" + _KT + "        return value\n    }\n    return longOne(1)\n}\n",
                             "longOne"),
        "property observer": _k("src/Ob.swift", "struct Ob {\n    var longOne: Int = 0 {\n        didSet {\n"
                                "            var value = longOne\n" + _lines("value = value + 1", "            ")
                                + "        }\n    }\n}\n", "longOne", NOT_MEASURED),
        "closure stored in a property": _k("src/Cl.swift", "struct Cl {\n    let longOne: (Int) -> Int = { start in\n"
                                           "        var value = start\n" + _KT + "        return value\n    }\n}\n",
                                           "longOne", NOT_MEASURED),
    },
    "cpp": {
        "constructor": _k("src/c.cpp", "class Holder {\npublic:\n    int value;\n    Holder(int start) {\n" + _C
                          + "    }\n};\n", "Holder"),
        "destructor": _k("src/d.cpp", "class Holder {\npublic:\n    int value;\n    ~Holder() {\n" + _C + "    }\n};\n",
                         "~Holder"),
        "operator": _k("src/op.cpp", "struct V {\n    int value;\n    V operator+(const V& other) const {\n" + _C
                       + "        return other;\n    }\n};\n", "operator+"),
        "conversion operator": _k("src/cv.cpp", "struct W {\n    int value;\n    operator int() const {\n" + _C
                                  + "        return value;\n    }\n};\n", "operator int"),
        "lambda": _k("src/la.cpp", "int long_one(int start) {\n    auto f = [](int value) {\n" + _C
                     + "        return value;\n    };\n    return f(start);\n}\n", "long_one"),
        "lambda at namespace level": _k("src/ln.cpp", "auto long_one = [](int value) {\n" + _C + "    return value;\n};\n",
                                        "long_one", NOT_MEASURED),
    },
    "r": {
        "anonymous function in a call": _k("R/a.R", "long_one <- function(xs) {\n  lapply(xs, function(value) {\n" + _R
                                           + "    value\n  })\n}\n", "long_one"),
        "lambda shorthand": _k("R/l.R", "long_one <- \\(value) {\n" + _R + "  value\n}\n", "long_one"),
    },
}

# The kinds round 2's review found neither measured nor named (L3), with the samples of the review
# (REPORTS/shape-readers-review-tools/kinds_extra.py): named by queue row KN-1 (_n), or left a strict expected failure
# for the reason of UNSAID_BECAUSE (_u)
_C2 = _lines("value = value + 1;", "    ")
_KT4 = _lines("value = value + 1", "    ")
_R4 = _lines("value <- value + 1", "    ")


def _u(path, text, name):
    return _k(path, text, name, UNSAID)


def _n(path, text, name):
    """A kind of round 2's list named by its row of UNMEASURED_SHAPES (queue row KN-1)"""
    return _k(path, text, name, NOT_MEASURED)


_UNSAID_FOUND_IN_ROUND_2: Dict[str, Dict[str, Shape]] = {
    "python": {
        "lambda at module level": _n("src/lm.py", "long_one = (lambda value:\n" + _lines("value +", "    ")
                                     + "    value)\n", "long_one"),
        "lambda in a class body": _n("src/lc.py", "class Holder:\n    long_one = (lambda self, value:\n"
                                     + _lines("value +", "        ") + "        value)\n", "long_one"),
    },
    "javascript": {
        "function expression in a class field": _n("src/ff.js", "class Holder {\n  longOne = function (value) {\n" + _C
                                                   + "    return value;\n  };\n}\n", "longOne"),
        "class static block": _n("src/sb.js", "class Holder {\n  static value = 0;\n  static {\n    let value = 0;\n" + _C
                                 + "    Holder.value = value;\n  }\n}\n", "static"),
        "callback at module level": _n("src/cm.js", "const app = require('./app');\napp.get('/', (req, res) => {\n"
                                       "  let value = 0;\n" + _C + "  res.send(value);\n});\n", "get"),
        "anonymous function assigned to a member": _n("src/am.js", "const proto = {};\nproto.longOne = function (value) {\n"
                                                      + _C + "  return value;\n};\nmodule.exports = proto;\n", "longOne"),
        "arrow function assigned to module.exports": _n("src/me.js", "module.exports = (value) => {\n" + _C
                                                        + "  return value;\n};\n", "exports"),
        "anonymous function assigned to module.exports": _n("src/mf.js", "module.exports = function (value) {\n" + _C
                                                            + "  return value;\n};\n", "exports"),
        "export default arrow": _n("src/ed.mjs", "export default (value) => {\n" + _C + "  return value;\n};\n", "default"),
        "export default anonymous function": _n("src/ef.mjs", "export default function (value) {\n" + _C
                                                + "  return value;\n}\n", "default"),
        "function in an object property": _n("src/op.js", "const holder = {\n  longOne: function (value) {\n" + _C
                                             + "    return value;\n  },\n};\nmodule.exports = holder;\n", "longOne"),
        "immediately invoked function": _n("src/ii.js", "(function () {\n  let value = 0;\n" + _C
                                           + "  console.log(value);\n})();\n", "function"),
    },
    "go": {
        "function literal in a composite literal at package level": _n(
            "src/c.go", "package src\n\nvar table = map[string]func(int) int{\n\t\"a\": func(value int) int {\n"
            + _lines("value = value + 1", "\t\t") + "\t\treturn value\n\t},\n}\n", "table"),
    },
    "java": {
        "instance initializer": _n("src/Ii.java", "class Ii {\n    int value;\n    {\n" + _C + "    }\n}\n", "Ii"),
        "lambda in a field initialiser": _n("src/Lf.java", "class Lf {\n    java.util.function.IntUnaryOperator longOne = "
                                            "value -> {\n" + _C + "        return value;\n    };\n}\n", "longOne"),
        "method of an anonymous class in a field initialiser": _n(
            "src/An.java", "class An {\n    Runnable r = new Runnable() {\n        int value;\n        public void run() {\n"
            + _lines("value = value + 1;", "            ") + "        }\n    };\n}\n", "run"),
    },
    "kotlin": {
        "property setter": _n("src/Ps.kt", "class Ps {\n    var longOne: Int = 0\n        set(start) {\n"
                              "            var value = start\n" + _lines("value = value + 1", "            ")
                              + "            field = value\n        }\n}\n", "longOne"),
        "lambda stored in a property": _n("src/Lp.kt", "class Lp {\n    val longOne: (Int) -> Int = { start ->\n"
                                          "        var value = start\n" + _KT + "        value\n    }\n}\n", "longOne"),
        "lambda at top level": _n("src/Lt.kt", "val longOne: (Int) -> Int = { start ->\n    var value = start\n" + _KT4
                                  + "    value\n}\n", "longOne"),
        "anonymous function in a property": _n("src/Af.kt", "val longOne = fun(start: Int): Int {\n    var value = start\n"
                                               + _KT4 + "    return value\n}\n", "longOne"),
    },
    "rust": {
        "closure in a static initialiser": _n("src/cs.rs", "use std::sync::LazyLock;\npub static LONG_ONE: LazyLock<i32> = "
                                              "LazyLock::new(|| {\n    let mut value = 0;\n" + _C2 + "    value\n});\n",
                                              "LONG_ONE"),
        "closure in a const": _n("src/cc.rs", "pub const LONG_ONE: fn(i32) -> i32 = |mut value| {\n" + _C2
                                 + "    value\n};\n", "LONG_ONE"),
        "function in a macro invocation": _n("src/fm.rs", "macro_rules! wrap { ($($t:tt)*) => { $($t)* } }\nwrap! {\n"
                                             "    pub fn long_one(mut value: i32) -> i32 {\n" + _C + "        value\n"
                                             "    }\n}\n", "long_one"),
    },
    "php": {
        "closure passed to a call at file level": _n("src/cc.php", "<?php\nRoute::get('/', function ($value) {\n"
                                                     + _C2.replace("value", "$value") + "    return $value;\n});\n", "get"),
        "arrow function at file level": _n("src/af.php", "<?php\n$longOne = fn ($value) =>\n" + _lines("$value +", "    ")
                                           + "    $value;\n", "longOne"),
    },
    "csharp": {
        "lambda in a property initialiser": _n("src/Lp.cs", "class Lp\n{\n    System.Func<int, int> LongOne { get; } = v =>\n"
                                               "    {\n        var value = v;\n" + _C + "        return value;\n    };\n}\n",
                                               "LongOne"),
        "anonymous method in a field initialiser": _n("src/Am.cs", "class Am\n{\n    System.Func<int, int> longOne = "
                                                      "delegate (int v)\n    {\n        var value = v;\n" + _C
                                                      + "        return value;\n    };\n}\n", "longOne"),
        "lambda in top-level statements": _n("src/Tl.cs", "System.Func<int, int> longOne = v =>\n{\n    var value = v;\n"
                                             + _C2 + "    return value;\n};\nSystem.Console.WriteLine(longOne(1));\n",
                                             "longOne"),
        "top-level statements": _n("src/Ts.cs", "var value = 0;\n" + "value = value + 1;\n" * 8
                                   + "System.Console.WriteLine(value);\n", "Main"),
    },
    "swift": {
        "closure called to initialise a property": _n("src/Ci.swift", "struct Ci {\n    let longOne: Int = {\n"
                                                      "        var value = 0\n" + _KT + "        return value\n    }()\n}\n",
                                                      "longOne"),
        "closure at file level": _n("src/Cf.swift", "let longOne: (Int) -> Int = { start in\n    var value = start\n"
                                    + _KT4 + "    return value\n}\n", "longOne"),
        "closure passed to a call at file level": _n("src/Cc.swift", "run { (start: Int) -> Int in\n    var value = start\n"
                                                     + _KT4 + "    return value\n}\n", "run"),
        "top-level code": _n("src/main.swift", "var value = 0\n" + "value = value + 1\n" * 8 + "print(value)\n", "main"),
    },
    "cpp": {
        "lambda in a default member initialiser": _n("src/dm.cpp", "#include <functional>\nstruct Holder {\n"
                                                     "    std::function<int(int)> long_one = [](int value) {\n" + _C
                                                     + "        return value;\n    };\n};\n", "long_one"),
    },
    "r": {
        "function in a list at top level": _u("R/li.R", "handlers <- list(\n  long_one = function(value) {\n" + _R4
                                              + "    value\n  }\n)\n", "long_one"),
        "function assigned with ->": _u("R/ra.R", "function(value) {\n" + _R + "  value\n} -> long_one\n", "long_one"),
    },
}
for _language, _kinds in _UNSAID_FOUND_IN_ROUND_2.items():
    ADDED.setdefault(_language, {}).update(_kinds)
ADDED["csharp"]["explicit interface operator"] = _k(
    "src/Xo.cs", "interface IAdd<T> where T : IAdd<T>\n{\n    static abstract T operator +(T a, T b);\n}\nstruct Xo : "
    "IAdd<Xo>\n{\n    static Xo IAdd<Xo>.operator +(Xo a, Xo b)\n    {\n        var value = 0;\n" + _C
    + "        return a;\n    }\n}\n", "operator+", NOT_MEASURED)


def _typescript(text: str) -> str:
    """A JavaScript sample as TypeScript (a declared app, export = for module.exports, a typed object)"""
    return (text.replace("const app = require('./app');", "declare const app: any;").replace("module.exports = ", "export = ")
            .replace("const proto = {};", "const proto: any = {};"))


ADDED["typescript"] = {kind: item._replace(path=item.path.replace(".js", ".ts").replace(".mjs", ".mts"),
                                          text=_typescript(item.text))
                       for kind, item in ADDED["javascript"].items()}

# language -> kind -> the file of one long function of the kind: the documents' shapes and the kinds above
KINDS: Dict[str, Dict[str, Shape]] = {language: {**SHAPES[language], **ADDED.get(language, {})} for language in SHAPES}


# Why a kind stays neither measured nor named, by language (queue row KN-1): R's kinds would need a guess at where an
# expression ends (the lead's ruling on the review's M2: built from R's reader if it sees them, said). JavaScript's and
# TypeScript's twelve are read from the tree of the parse that measures the file since the stream js-kinds (queue row
# AZ14-1, the designer's answer 1 of 2026-12-04): the TREE_RULE below, as the other families' kinds
# UNSAID_BECAUSE counts the languages whose kinds of function are neither measured nor named, each held as a strict
# expected failure on each such kind; an entry is added only by the lead, with a reason, seen by an independent look
# (L2).
UNSAID_BECAUSE = {"r": "R's own reader records a function by its assignment and reads no expression to its end; a "
                       "function in a list or one assigned with -> needs that reading, which only a guess could give, and "
                       "no R grammar is installed to hold a guess to (KN-1, the review's M2)"}


# The rule of a kind read from the tree of the parse that measures the file (Go, Java, Kotlin, Rust, PHP, C++, Swift, C#;
# JavaScript and TypeScript since js-kinds; queue row KN-1, conformance.kind_samples.TREE_READ), stated per environment:
# with the tree-sitter extra its row's note; without it the extra's note where the rules recognize a function in the file, and none where they recognize none, held as a
# strict expected failure with NO_NOTE_WITHOUT_THE_EXTRA (the lead's ruling (a) of 2026-12-04)
TREE_RULE = {"with the extra": "the row's note, named from the tree",
             "without the extra": "the extra's note where a function is recognized; none where none is (expected failure)"}
NO_NOTE_WITHOUT_THE_EXTRA = ("without the tree-sitter extra a file in which no function is recognized gets no note: only "
                             "the parser can tell whether it holds this kind; its result says that the own reader alone "
                             "read it (a known silence, README's Known limitations; tests/test_no_extra_known_silence.py)")


def row(language: str, kind: str) -> str:
    """The row of UNMEASURED_SHAPES that names a kind the check does not measure"""
    return ROWS.get((language, kind), kind)
