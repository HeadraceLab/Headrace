"""The grid of the class walk (the design of methods per class, section 7: G1, G2, T-pin-cpp, T-pin-kotlin): per
language, every kind of declaration of table 4.2 (counted and not counted) and every form of member of table 4.1
(counted and not counted), for tests/test_ts_class_walk.py.

A counted declaration holds N counted members (the forms of its language in turn, each once at least where N allows)
and one of every member form that is not counted; a declaration that is not counted holds members too, and must give
no record. Each declaration is (keyword, name, the template of its file): the template holds {members} and {others},
and every file is read by the grammar without an error (the test holds that). The pins are forms the grammar cannot
read completely: what the tree gives is pinned, and the true count is a named expected failure."""
from typing import Callable, Dict, List, NamedTuple, Optional, Tuple


class Declaration(NamedTuple):
    """One declaration of the grid: its keyword and name in the record (None: no record), and its file's template"""
    keyword: Optional[str]
    name: str
    template: str
    path: str = ""  # the file's path where it decides (a .d.ts file); the language's default otherwise
    counted: Tuple[int, ...] = ()  # the indexes of the counted forms it uses (all where empty)
    extra: Tuple[int, int] = (0, 0)  # the counted members the template writes itself: (count, with a body)


class Grid(NamedTuple):
    path: str  # the default path of a file of the language (its suffix chooses the grammar)
    counted: Tuple[Callable[[int], str], ...]  # the counted member forms: index -> the member's text
    bodied: Tuple[bool, ...]  # per counted form: whether it has a body
    others: Tuple[str, ...]  # the member forms that are not counted (each once per declaration)
    declarations: Tuple[Declaration, ...]


JS_COUNTED = (lambda i: f"m{i}() {{}}", lambda i: f"get g{i}() {{ return 1; }}", lambda i: f"set s{i}(v) {{}}",
              lambda i: f"static t{i}() {{}}", lambda i: f"async a{i}() {{}}", lambda i: f"*n{i}() {{}}",
              lambda i: f"#p{i}() {{}}")
JS_OTHERS = ("f = () => {};", "h = function () {};", "static { }", "x = 1;")
TS_COUNTED = (lambda i: f"m{i}(): void {{}}", lambda i: f"o{i}(x: number): void;", lambda i: f"get g{i}(): number {{ return 1; }}",
              lambda i: f"static t{i}(): void {{}}", lambda i: f"async a{i}(): Promise<void> {{}}",
              lambda i: f"private q{i}(): void {{}}")
TS_ABSTRACT = (lambda i: f"abstract b{i}(): void;",)
TS_OTHERS = JS_OTHERS + ("[k: string]: any;", "y?: number;")

JAVA_COUNTED = (lambda i: f"void m{i}() {{}}", lambda i: f"static int s{i}(int x) {{ return x; }}",
                lambda i: f"native void n{i}();", lambda i: f"C(int a{i}) {{}}")
JAVA_OTHERS = ("static { }", "{ }", "Runnable r = () -> { };", "int x;")
JAVA_INTERFACE = (lambda i: f"default void d{i}() {{}}", lambda i: f"void e{i}();", lambda i: f"static void s{i}() {{}}")

KOTLIN_COUNTED = (lambda i: f"fun m{i}() {{}}", lambda i: f"fun e{i}() = {i}", lambda i: f"constructor(a{i}: String) : this()")
KOTLIN_ABSTRACT = (lambda i: f"abstract fun a{i}()",)
KOTLIN_OTHERS = ("init {\n    }", "val p: Int\n        get() = 1", "var q: Int = 0\n        set(v) { field = v }",
                 "val f = { 1 }")
KOTLIN_PLAIN = (lambda i: f"fun m{i}() {{}}", lambda i: f"fun e{i}() = {i}")

CS_COUNTED = (lambda i: f"void M{i}() {{ }}", lambda i: f"int E{i}() => {i};", lambda i: f"C(long a{i}) {{ }}",
              lambda i: f"public static C operator +(C a, C{i} b) => a;",
              lambda i: f"public static implicit operator int(C{i} c) => 1;")
CS_ABSTRACT = (lambda i: f"abstract void A{i}();",)
CS_OTHERS = ("int P { get { return 1; } }", "int this[int i] => i;",
             "event System.EventHandler E { add { } remove { } }", "System.Func<int> f = () => 1;", "int x;",
             "#region R", "#endregion")
CS_INTERFACE = (lambda i: f"void I{i}();", lambda i: f"void D{i}() {{ }}")

SWIFT_COUNTED = (lambda i: f"func m{i}() {{}}", lambda i: f"init(a{i}: Int) {{}}",
                 lambda i: f"subscript(i{i}: Int) -> Int {{ 1 }}", lambda i: f"static func +(l: A, r: B{i}) -> A {{ l }}")
SWIFT_OTHERS = ("var c: Int { 1 }", "let f: () -> Int = { 1 }", "var x = 0")

PHP_COUNTED = (lambda i: f"public function m{i}() {{}}", lambda i: f"public static function s{i}() {{}}")
PHP_ABSTRACT = (lambda i: f"abstract public function a{i}();",)
PHP_OTHERS = ("public $f;", "const K = 1;", "use T;")

CPP_COUNTED = (lambda i: f"void m{i}() {{}}", lambda i: f"void p{i}();", lambda i: f"virtual void v{i}() = 0;",
               lambda i: f"C(long a{i});", lambda i: f"C(int a{i}) = delete;",
               lambda i: f"template <class T> void t{i}(T x);", lambda i: f"static C* make{i}();")
CPP_OTHERS = ("int x;", "void (*fp)(int);", "friend void fr();", "friend bool operator==(C, C) { return true; }",
              "enum E { Q };", "using Size = int;")


GRIDS: Dict[str, Grid] = {
    "javascript": Grid("src/a.js", JS_COUNTED, (True,) * len(JS_COUNTED), JS_OTHERS, (
        Declaration("class", "A", "class A {\n  {members}\n  {others}\n}\n"),
        Declaration("class", "B", "export default class B extends Object {\n  constructor() { super(); }\n  {members}\n  {others}\n}\n",
                    extra=(1, 1)),
        Declaration("anonymous class", "", "const c = class {\n  {members}\n  {others}\n};\n"),
        Declaration("class", "Named", "const d = class Named {\n  {members}\n  {others}\n};\n"),
        Declaration("class", "Local", "function outer() {\n  class Local {\n    {members}\n    {others}\n  }\n  return Local;\n}\n"),
        Declaration(None, "", "const o = {\n  a() {},\n  b: function () {},\n};\n"),
    )),
    "typescript": Grid("src/a.ts", TS_COUNTED, (True, False, True, True, True, True), TS_OTHERS, (
        Declaration("class", "A", "class A {\n  {members}\n  {others}\n}\n"),
        Declaration("class", "Ab", "abstract class Ab {\n  abstract b0(): void;\n  {members}\n  {others}\n}\n", extra=(1, 0)),
        Declaration("anonymous class", "", "const c = class {\n  {members}\n  {others}\n};\n"),
        Declaration(None, "", "interface I {\n  i(): void;\n  j(): number;\n}\n"),
        Declaration(None, "", "declare class D {\n  d(): void;\n  e(): void;\n}\n"),
        Declaration(None, "", "declare module \"m\" {\n  class M {\n    m(): void;\n  }\n}\n"),
        Declaration(None, "", "declare namespace N {\n  class M {\n    m(): void;\n  }\n}\n"),
        Declaration(None, "", "export class Dts {\n  m(): void;\n  n(): void;\n}\n", path="src/types.d.ts"),
        Declaration(None, "", "export class Dts {\n  m(): void;\n}\n", path="src/types.d.mts"),
    )),
    "java": Grid("src/C.java", JAVA_COUNTED, (True, True, False, True), JAVA_OTHERS, (
        Declaration("class", "C", "class C {\n    {members}\n    {others}\n}\n"),
        Declaration("class", "C", "@Deprecated\npublic abstract class C {\n    abstract void a();\n    {members}\n    {others}\n}\n",
                    extra=(1, 0)),
        Declaration("enum", "E", "enum E {\n    A, B;\n    {members}\n    {others}\n}\n"),
        Declaration("record", "R", "record R(int a) {\n    R {\n    }\n    {members}\n    {others}\n}\n", extra=(1, 1)),
        Declaration("anonymous class", "", "class Holder {\n    Object o = new Object() {\n        {members}\n        {others}\n    };\n}\n"),
        Declaration("enum constant", "X", "enum F {\n    X {\n        {members}\n        {others}\n    };\n}\n"),
        Declaration("class", "Local", "class Out {\n    void run() {\n        class Local {\n            {members}\n            {others}\n        }\n    }\n}\n"),
        Declaration("interface", "I", "interface I {\n    void i();\n    default void j() {}\n}\n", extra=(2, 1)),
        Declaration(None, "", "@interface N {\n    int v();\n    String w() default \"\";\n}\n"),
    )),
    "kotlin": Grid("src/A.kt", KOTLIN_COUNTED, (True, True, False), KOTLIN_OTHERS, (
        Declaration("class", "A", "class A() {\n    {members}\n    {others}\n}\n"),
        Declaration("class", "D", "data class D(val a: Int) {\n    constructor() : this(1)\n    {members}\n    {others}\n}\n",
                    extra=(1, 0)),
        Declaration("enum", "E", "enum class E {\n    X, Y;\n    {members}\n    {others}\n}\n", counted=(0, 1)),
        Declaration("interface", "I", "interface I {\n    fun i()\n    fun j() {}\n}\n", extra=(2, 1)),
        Declaration("object", "O", "object O {\n    {members}\n    {others}\n}\n", counted=(0, 1)),
        Declaration("anonymous object", "", "val o = object : Runnable {\n    override fun run() {}\n    {members}\n    {others}\n}\n",
                    counted=(0, 1), extra=(1, 1)),
        Declaration("enum constant", "X", "enum class F {\n    X {\n        {members}\n        {others}\n    };\n}\n", counted=(0, 1)),
    )),
    "csharp": Grid("src/C.cs", CS_COUNTED, (True, True, True, True, True), CS_OTHERS, (
        Declaration("class", "C", "class C\n{\n    {members}\n    {others}\n}\n"),
        Declaration("struct", "C", "struct C\n{\n    {members}\n    {others}\n}\n"),
        Declaration("record", "R", "record R(int A)\n{\n    {members}\n    {others}\n}\n", counted=(0, 1)),
        Declaration("record struct", "S", "record struct S(int A)\n{\n    {members}\n    {others}\n}\n", counted=(0, 1)),
        Declaration("interface", "I", "interface I\n{\n    void I0();\n    void D1() { }\n}\n", extra=(2, 1)),
        Declaration("class", "W", "class W\n{\n#if DEBUG\n    {members}\n#else\n    void Other() { }\n#endif\n    {others}\n}\n",
                    counted=(0, 1), extra=(1, 1)),
        Declaration("extension", "string", "static class X\n{\n    extension(string s)\n    {\n        {members}\n    }\n}\n",
                    counted=(0, 1)),
        Declaration(None, "", "enum E { A, B }\n"),
        Declaration(None, "", "delegate void D(int a);\n"),
    )),
    "swift": Grid("src/A.swift", SWIFT_COUNTED, (True, True, True, True), SWIFT_OTHERS, (
        Declaration("class", "A", "class A {\n    {members}\n    {others}\n    deinit {}\n}\n", extra=(1, 1)),
        Declaration("struct", "S", "struct S {\n    {members}\n    {others}\n}\n"),
        Declaration("enum", "E", "enum E {\n    case a\n    {members}\n    {others}\n}\n"),
        Declaration("actor", "Ac", "actor Ac {\n    {members}\n    {others}\n}\n"),
        Declaration("extension", "A", "extension A: P {\n    {members}\n    {others}\n}\n"),
        Declaration(None, "", "protocol P {\n    func p()\n    init(x: Int)\n    subscript(i: Int) -> Int { get }\n}\n"),
    )),
    "php": Grid("src/A.php", PHP_COUNTED, (True, True), PHP_OTHERS, (
        Declaration("class", "A", "<?php\nclass A\n{\n    {members}\n    {others}\n}\n"),
        Declaration("class", "B", "<?php\nabstract class B\n{\n    abstract public function a();\n    {members}\n    {others}\n}\n",
                    extra=(1, 0)),
        Declaration("trait", "T", "<?php\ntrait T\n{\n    {members}\n    public $f;\n}\n"),
        Declaration("enum", "E", "<?php\nenum E: string\n{\n    case A = 'a';\n    {members}\n    const K = 1;\n}\n"),
        Declaration("anonymous class", "", "<?php\n$o = new class {\n    {members}\n    {others}\n};\n"),
        Declaration(None, "", "<?php\ninterface I\n{\n    public function i();\n    public function j();\n}\n"),
    )),
    "cpp": Grid("src/c.cpp", CPP_COUNTED, (True, False, False, False, False, False, False), CPP_OTHERS, (
        Declaration("class", "C", "class C {\npublic:\n    {members}\n    {others}\n};\n"),
        Declaration("struct", "C", "struct C {\n    {members}\n    {others}\n};\n"),
        Declaration("union", "C", "union C {\n    {members}\n    int x;\n};\n", counted=(0, 1)),
        Declaration("class", "C", "template <class T>\nclass C {\n    {members}\n    {others}\n};\n"),
        Declaration("struct", "C", "template <>\nstruct C<int> {\n    {members}\n    {others}\n};\n"),
        Declaration("class", "C", "class C {\n#ifdef X\n    {members}\n#endif\n    {others}\n};\n"),
        Declaration("struct", "Local", "void f() {\n    struct Local {\n        {members}\n    };\n}\n", counted=(0, 1)),
        Declaration(None, "", "class F;\nenum class E { A, B };\nvoid C::out() {}\n"),
    )),
}


def file_text(language: str, declaration: Declaration, n: int) -> Tuple[str, int, int]:
    """The file of a declaration with n counted members: (its text, the members the walk must count, of which with a
    body). The members the template writes itself (a constructor, an abstract method) are counted with them"""
    grid = GRIDS[language]
    chosen = declaration.counted or tuple(range(len(grid.counted)))
    members = [grid.counted[chosen[k % len(chosen)]](k) for k in range(n)]
    bodied = sum(grid.bodied[chosen[k % len(chosen)]] for k in range(n))
    indent = declaration.template.split("{members}")[0].rsplit("\n", 1)[-1] if "{members}" in declaration.template else ""
    text = declaration.template.replace("{members}", ("\n" + indent).join(members)).replace(
        "{others}", ("\n" + indent).join(grid.others))
    return text, (n if "{members}" in declaration.template else 0) + declaration.extra[0], \
        (bodied if "{members}" in declaration.template else 0) + declaration.extra[1]


# G2: each declaration alone (the design's rule M2): two declarations of one type, 15 members each
EACH_ALONE: Dict[str, Tuple[str, str, List[Tuple[str, str, int]]]] = {
    "csharp": ("src/P.cs", "partial class P\n{\n" + "".join(f"    void A{i}() {{ }}\n" for i in range(15)) + "}\n"
               "partial class P\n{\n" + "".join(f"    void B{i}() {{ }}\n" for i in range(15)) + "}\n",
               [("class", "P", 15), ("class", "P", 15)]),
    "swift": ("src/S.swift", "struct S {\n" + "".join(f"    func a{i}() {{}}\n" for i in range(15)) + "}\n"
              "extension S {\n" + "".join(f"    func b{i}() {{}}\n" for i in range(15)) + "}\n",
              [("struct", "S", 15), ("extension", "S", 15)]),
    "kotlin": ("src/K.kt", "class K {\n" + "".join(f"    fun a{i}() {{}}\n" for i in range(15))
               + "    companion object {\n" + "".join(f"        fun b{i}() {{}}\n" for i in range(15)) + "    }\n}\n",
               [("class", "K", 15), ("companion object", "Companion", 15)]),
}

# T-pin-cpp (the design's F5): a member template whose head ends in macros the grammar cannot read; the class holds 8
# functions, the tree gives 1, and the class node holds an error node
PIN_CPP = ("src/g.cpp", "class G { void a() {} template <class T, int&...> int put(T&& value PARAM_MARK) TAIL_MARK "
           "{ return 0; } void m0() {} void m1() {} void m2() {} void m3() {} void m4() {} void m5() {} };\n", 8)
# T-pin-kotlin: a property whose getter carries an annotation on a line of its own (Exposed's Schema.kt): the grammar
# wraps the whole file in an error node, and the class gets no record; it holds 3 functions
PIN_KOTLIN = ("src/Schema.kt", "data class Schema(\n    private val name: String,\n) {\n    val identifier\n"
              "        @OptIn(InternalApi::class)\n        get() = name\n    fun a() {}\n    fun b() {}\n    fun c() {}\n}\n", 3)
