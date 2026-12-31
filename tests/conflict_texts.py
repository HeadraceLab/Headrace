"""The texts of an unfinished merge for the tests of a file in conflict (ledger row N-459): the marks that git writes, and the
inputs of the row's table by their numbers. Each mark is built here, so that no line of a test file begins with one: a test
file must not be a file in conflict by the rule it tests."""


def opening(label="HEAD", length=7):
    return "<" * length + f" {label}\n"


def middle(length=7):
    return "=" * length + "\n"


def closing(label="other", length=7):
    return ">" * length + f" {label}\n"


def base(label="96a837b", length=7):
    return "|" * length + f" {label}\n"


def conflict(ours, theirs, label="HEAD", other="other", parent=None, length=7):
    """A whole conflict as git writes it; parent: the base part of three-part marks (merge.conflictStyle diff3)"""
    part = "" if parent is None else base(length=length) + parent
    return opening(label, length) + ours + part + middle(length) + theirs + closing(other, length)


def lines(text, first, last):
    """These lines of text, counted from 1, both included"""
    return text.split("\n")[first - 1:last]


# ---------- input 8: every mark in a comment, or (Python) in a string, and the imports between them in code ----------

def js_notice(year, imports):
    return f" * Copyright {year}\n */\n{imports}/**\n * Notes of {year}\n"


def go_notice(year, imports):
    return f" * Copyright {year}\n */\npackage a\n{imports}/**\n * Notes of {year}\n"


def python_notice(year, imports):
    return f'Copyright {year}\n"""\n{imports}NOTES = """\nNotes of {year}\n'


def in_comments(notice, ours, theirs, tail):
    return "/*\n" + conflict(notice(2025, ours), notice(2026, theirs)) + " */\n" + tail


def in_strings(ours, theirs, tail):
    return '"""\n' + conflict(python_notice(2025, ours), python_notice(2026, theirs)) + '"""\n' + tail


# ---------- the inputs of the table, by their numbers: a, the file in conflict, with b and c that import it ----------

class Texts:
    """How the files a, b and c of a language are written. place: the path of a name; imports: the text of the imports of these
    names in the file of a name; whole: the text of a file from the text of its imports and of its body; body: a body of a
    number; rest: what stands after the imports, round this body"""

    def __init__(self, language, place, one, head="", tail="", body="", build=None, foot=""):
        self.language, self._place, self._one, self._head, self._tail, self._body = language, place, one, head, tail, body
        self.build, self._foot = build or {}, foot

    def place(self, name):
        return self._place.format(name, name.upper())

    def imports(self, *names):
        return "".join(self._one.format(name, name.upper()) for name in names)

    def body(self, number, name="a"):
        return self._body.format(number, name, name.upper())

    def rest(self, body, name="a"):
        """What the imports have after them. Java's files b and c have no import after their own"""
        tail = self._tail if name == "a" else self._tail.replace(JAVA_IMPORT, "")
        return tail.replace("CLASS", name.upper()) + body + self._foot

    def whole(self, imports, body, name="a"):
        return self._head.format(name) + imports + self.rest(body, name)

    def file(self, name, *imports, number=0):
        return self.whole(self.imports(*imports), self.body(number, name), name)

    def beside(self, **files):
        """The build files, and each file by its name with the names that it imports"""
        return {**self.build, **{self.place(name): self.file(name, *names) for name, names in files.items()}}

    def round_body(self, *imports, **marks):
        """a with these imports, and marks round its body: 1 on our side, 2 on theirs"""
        return self.whole(self.imports(*imports), conflict(self.body(1), self.body(2), **marks))

    def round_imports(self, ours, theirs, **marks):
        """a with marks round its imports"""
        return self.whole(conflict(self.imports(*ours), self.imports(*theirs), **marks), self.body(0))


GO_MOD = {"go.mod": "module example.com/m\n\ngo 1.21\n"}
CMAKE = {"CMakeLists.txt": "cmake_minimum_required(VERSION 3.10)\nproject(demo)\n"}
JAVA_IMPORT, JAVA_CLASS, JAVA_FOOT = "import java.util.List;\n", "\npublic class CLASS {\n    int one() {\n", "    }\n}\n"
POM = {"pom.xml": "<project>\n  <modelVersion>4.0.0</modelVersion>\n  <groupId>toy</groupId>\n  <artifactId>toy</artifactId>\n"
                  "  <version>1</version>\n</project>\n"}
JAVASCRIPT = Texts("javascript", "src/{}.js", "import {{ x{0} }} from './{0}.js';\n", body="export const x{1} = {0};\n")
TYPESCRIPT = Texts("typescript", "src/{}.ts", "import {{ x{0} }} from './{0}';\n", body="export const x{1}: number = {0};\n")
GO = Texts("go", "{0}/{0}.go", '\t_ "example.com/m/{0}"\n', "package {0}\n\nimport (\n", ")\n\n",
           "func One() int {{\n\treturn {0}\n}}\n", GO_MOD)
CPP = Texts("cpp", "src/{}.hpp", '#include "{0}.hpp"\n', "#pragma once\n", "\n", "struct X{1} {{\n    int v[{0} + 1];\n}};\n", CMAKE)
PYTHON = Texts("python", "{}.py", "import {0}\n", tail="\n\n", body="def one():\n    return {0}\n")
# Java's two shapes: another import after the marks, or the class itself
JAVA_14 = Texts("java", "src/main/java/{0}/{1}.java", "import {0}.{1};\n", "package {0};\n\n", JAVA_IMPORT + JAVA_CLASS,
                "        return {0};\n", POM, JAVA_FOOT)
JAVA_15 = Texts("java", "src/main/java/{0}/{1}.java", "import {0}.{1};\n", "package {0};\n\n", JAVA_CLASS,
                "        return {0};\n", POM, JAVA_FOOT)
LANGUAGES = {"javascript": JAVASCRIPT, "typescript": TYPESCRIPT, "go": GO, "cpp": CPP, "python": PYTHON, "java 14": JAVA_14,
             "java 15": JAVA_15}


def _notice(texts, year, *imports):
    """The text between two marks of input 8, in this language"""
    if texts is PYTHON:
        return python_notice(year, texts.imports(*imports))
    if texts is GO:
        return go_notice(year, "".join(f'import _ "example.com/m/{name}"\n' for name in imports))
    package = "package a;\n" if texts.language == "java" else ""
    return f" * Copyright {year}\n */\n{package}{texts.imports(*imports)}/**\n * Notes of {year}\n"


def _between(texts, content):
    """The rest of input 8 round this text"""
    if texts is PYTHON:
        return '"""\n' + content + '"""\n' + texts.rest(texts.body(0))
    rest = texts.rest(texts.body(0))
    return "/*\n" + content + " */\n" + (rest.lstrip(")\n") if texts is GO else rest)


def case(language, number):
    """(the files, the path that is written, the text offered, the file in conflict, the files of the group) of an input"""
    texts = LANGUAGES[language]
    place = texts.place
    files, a = texts.beside(b=["a"], c=["a"]), place("a")

    def written(held, offered, *group):
        return {**files, a: held}, a, offered, a, tuple(map(place, group))
    if number == "1":
        return written(texts.round_body("c"), texts.file("a", "c", number=2), "a", "c")
    if number in ("2", "2t"):
        sides = ["a"], []
        held = texts.whole(conflict(*map(lambda names: texts.imports(*names), sides if number == "2" else sides[::-1])),
                           texts.body(0, "b"), "b")
        return ({**files, a: texts.file("a", number=1), place("b"): held}, a, texts.file("a", "b", number=1), place("b"),
                (a, place("b")))
    if number == "3":
        return written(texts.round_body("b"), texts.file("a", "b", "c", number=2), "a", "b", "c")
    if number == "4":
        return written(texts.round_imports(["b"], ["c"]), texts.file("a", "b", number=3), "a", "b")
    if number == "5":
        return written(texts.round_body(), texts.file("a", "b", number=3), "a", "b")
    if number == "6":
        return written(texts.round_imports(["b"], ["c"]), texts.file("a", "c"), "a", "c")
    if number in ("7", "12"):  # 12, a cherry-pick, leaves the text of 7 with another label
        label = "other" if number == "7" else "42e0cef (t)"
        return written(texts.round_body("b", "c", other=label), texts.file("a", "b", "c", number=2), "a", "b", "c")
    if number == "8":
        held = _between(texts, conflict(_notice(texts, 2025, "b"), _notice(texts, 2026, "c")))
        return written(held, _between(texts, _notice(texts, 2026, "c")), "a", "c")
    if number == "9":
        return written(texts.round_body("b", "c"), texts.file("a", "b", number=3), "a", "b")
    if number == "10":
        moved = texts.imports("b") + texts.body(2)
        return written(texts.whole("", conflict(texts.body(1), moved)), texts.whole("", moved), "a", "b")
    if number == "11":  # each branch renamed a differently: x here, y there; b, which imports it, is in conflict
        files = texts.beside(x=["b"], y=["b"])
        held = texts.whole(conflict(texts.imports("x"), texts.imports("y")), texts.body(0, "b"), "b")
        return {**files, place("b"): held}, place("b"), texts.file("b", "y"), place("b"), (place("b"), place("y"))
    raise LookupError(number)
