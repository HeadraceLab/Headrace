"""The recognized forms of Python: the family python of the conformance table of the recognizers
(tests/conformance/recognized_forms.py holds the kinds, the roads, the form of a row and the guard's helpers, and
gathers the rows of every family; this file is read through it). A line that mends this family's recognizer flips its
rows here."""
from typing import List

from conformance.recognized_forms import Row, _absent

_FORBIDDEN = "forbidden_packages: [zorkpkg]\n"
_UNUSED = "unused_imports:\n  enabled: true\n"

ROWS: List[Row] = [
    Row("python", "declaration", "a function", "def BadName():\n    return 1\n", "BadName", "recorded",
        "Python reference 8.7, Function definitions"),
    Row("python", "declaration", "a function in a comment", "# def BadName():\nx = 1\n", "BadName", "not recorded",
        "Python reference 2.1.3, Comments"),
    Row("python", "import", "an import statement", "import zorkpkg\n", "zorkpkg", "recorded",
        "Python reference 7.11, The import statement", _FORBIDDEN),
    Row("python", "import", "an import in a string", 's = "import zorkpkg"\n', "zorkpkg", "not recorded",
        "Python reference 2.4.1, String literals", _FORBIDDEN),
    Row("python", "scope", "a method in a class body", "class M:\n    def BadName(self):\n        return 1\n",
        "BadName", "recorded", "Python reference 8.8, Class definitions: the suite's function definitions"),
    Row("python", "directive", "an unused import", "import zorkpkg\n", "zorkpkg", "recorded",
        "Python reference 7.11; the unused-imports check", _UNUSED),
    Row("python", "directive", "a # noqa comment", "import zorkpkg  # noqa\n", "zorkpkg", "not recorded",
        "Python reference 2.1.3: the comment holds the directive", _UNUSED),
    Row("python", "directive", "# noqa in a string on the import's line", 'import zorkpkg; s = "# noqa"\n', "zorkpkg",
        "not recorded", "Python reference 2.4.1: the text is a string, no comment, so no directive; known exception, "
        "ledger C07-13: the line is searched whole, so the string silences the finding; line L2 of design K13 turns "
        "it", _UNUSED),
    _absent("python", "literal_value", "Python reference 7.11: an import names its module by dotted names, not by a "
            "literal, and Headrace records no literal's value of Python (importlib's argument is a call, no "
            "dependency: the boundary the designer stated, held by the two import rows below)"),
    # The stated boundary (the designer's answer of 2026-12-22): a module loaded by a call is not a
    # dependency of the layer check, forbidden_packages, the cycles or the report; the program's reading, no exception
    Row("python", "import", "importlib.import_module", 'import importlib\nm = importlib.import_module("zorkpkg")\n',
        "zorkpkg", "not recorded", "Python reads a call; the stated boundary (ledger C07-15)",
        _FORBIDDEN),
    Row("python", "import", "__import__", 'm = __import__("zorkpkg")\n', "zorkpkg", "not recorded",
        "Python reads a call; the stated boundary (ledger C07-15)", _FORBIDDEN),
    # ---------- known exceptions of design K13 (each names its ledger row; its family's line turns it) ----------
    Row("python", "scope", "two methods of a class body", "class Zorkcls:\n    def a(self):\n        return 1\n"
        "    def b(self):\n        return 1\n", "Zorkcls", "recorded", "Python reference 8.8, Class definitions. "
        "roads: the checks, whose size check counts a class's methods (the scan records every class)",
        "size:\n  max_class_methods: 1\n", roads=("check_file", "check_new_code")),
    Row("python", "scope", "two methods under an if of a class body", "class Zorkcls:\n    if True:\n"
        "        def a(self):\n            return 1\n        def b(self):\n            return 1\n", "Zorkcls",
        "not recorded", "Python reference 8.8: the suite of a class body, an if's included, defines its methods; known "
        "exception, ledger C07-9: only the body's direct children are counted; line L2 turns it. roads: the checks, "
        "whose size check counts a class's methods", "size:\n  max_class_methods: 1\n",
        roads=("check_file", "check_new_code")),
    Row("python", "import", "an import under a TYPE_CHECKING of the file's own", "TYPE_CHECKING = True\n"
        "if TYPE_CHECKING:\n    import zorkpkg\n", "zorkpkg", "not recorded", "Python reference 7.11: the import runs, "
        "TYPE_CHECKING being the file's own True; known exception, ledger C10-6: the scan leaves out an import under "
        "any name TYPE_CHECKING; line L2 turns it. roads: the scan, whose imports give the cycles; the checks record "
        "the forbidden package already", _FORBIDDEN, roads=("scan",)),
]
