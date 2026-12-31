"""Samples of the probe of tests/test_test_code_predicates.py: for each language a project's marker files, the
extension, a file of product code that defines a function `compute`, and a file that defines the same function and is
test code by what it contains (a test framework imported, a test function or attribute, a C++ test head, a Rust
`#[cfg(test)]` module), with the paths of both, outside every test path of the language"""
PY_BODY = "def compute(a):\n    x = a + 1\n    y = x * 2\n    z = y - 3\n    w = z + x\n    return w * y\n"
C_BODY = ("{\n    int x = a + 1;\n    int y = x * 2;\n    int z = y - 3;\n    int w = z + x;\n    return w * y;\n}\n")
JS_BODY = ("function compute(a) {\n  const x = a + 1;\n  const y = x * 2;\n  const z = y - 3;\n  const w = z + x;\n"
           "  return w * y;\n}\n")
SAMPLES = {
 "python": ({"pyproject.toml": "[project]\nname='p'\n"}, ".py", PY_BODY,
            "import pytest\n\n\n" + PY_BODY + "\n\ndef test_compute():\n    assert compute(1)\n"),
 "javascript": ({"package.json": "{}\n"}, ".js", JS_BODY + "module.exports = { compute };\n",
                'const { describe, it } = require("mocha");\n' + JS_BODY + 'describe("c", () => { it("w", () => {}); });\n'),
 "typescript": ({"package.json": "{}\n", "tsconfig.json": "{}\n"}, ".ts", "export " + JS_BODY.replace("(a)", "(a: number)"),
                'import { describe, it } from "vitest";\nexport ' + JS_BODY.replace("(a)", "(a: number)") + 'describe("c", () => { it("w", () => {}); });\n'),
 "go": ({"go.mod": "module example.com/p\n\ngo 1.21\n"}, ".go",
        "package calc\n\nfunc Compute(a int) int {\n\tx := a + 1\n\ty := x * 2\n\tz := y - 3\n\tw := z + x\n\treturn w * y\n}\n",
        "package calc\n\nimport \"testing\"\n\nfunc Compute(a int) int {\n\tx := a + 1\n\ty := x * 2\n\tz := y - 3\n\tw := z + x\n\treturn w * y\n}\n\nfunc TestCompute(t *testing.T) {}\n"),
 "java": ({"pom.xml": "<project/>\n"}, ".java",
          "package p;\n\npublic class Calc {\n    public static int compute(int a) " + C_BODY.replace("\n", "\n    ") + "\n}\n",
          "package p;\n\nimport org.junit.jupiter.api.Test;\n\npublic class Calc {\n    @Test\n    void works() {}\n\n    public static int compute(int a) " + C_BODY.replace("\n", "\n    ") + "\n}\n"),
 "kotlin": ({"settings.gradle.kts": "\n"}, ".kt",
            "package p\n\nclass Calc {\n    fun compute(a: Int): Int {\n        val x = a + 1\n        val y = x * 2\n        val z = y - 3\n        val w = z + x\n        return w * y\n    }\n}\n",
            "package p\n\nimport org.junit.jupiter.api.Test\n\nclass Calc {\n    @Test\n    fun works() {}\n\n    fun compute(a: Int): Int {\n        val x = a + 1\n        val y = x * 2\n        val z = y - 3\n        val w = z + x\n        return w * y\n    }\n}\n"),
 "php": ({"composer.json": '{"autoload": {"psr-4": {"App\\\\": "src/"}}}\n'}, ".php",
         "<?php\nnamespace App;\n\nclass Calc\n{\n    public function compute($a)\n    {\n        $x = $a + 1;\n        $y = $x * 2;\n        $z = $y - 3;\n        $w = $z + $x;\n        return $w * $y;\n    }\n}\n",
         "<?php\nnamespace App;\n\nuse PHPUnit\\Framework\\TestCase;\n\nclass Calc extends TestCase\n{\n    public function compute($a)\n    {\n        $x = $a + 1;\n        $y = $x * 2;\n        $z = $y - 3;\n        $w = $z + $x;\n        return $w * $y;\n    }\n\n    public function testWorks() {}\n}\n"),
 "csharp": ({"App.csproj": "<Project Sdk=\"Microsoft.NET.Sdk\"></Project>\n"}, ".cs",
            "namespace App;\n\npublic class Calc\n{\n    public static int Compute(int a)\n    " + C_BODY.replace("\n", "\n    ") + "\n}\n",
            "using Xunit;\n\nnamespace App;\n\npublic class Calc\n{\n    [Fact]\n    public void Works() { }\n\n    public static int Compute(int a)\n    " + C_BODY.replace("\n", "\n    ") + "\n}\n"),
 "swift": ({"Package.swift": "// swift-tools-version:5.9\nimport PackageDescription\nlet package = Package(name: \"P\", targets: [.target(name: \"P\", path: \"src\")])\n"}, ".swift",
           "public class Calc {\n    public func compute(_ a: Int) -> Int {\n        let x = a + 1\n        let y = x * 2\n        let z = y - 3\n        let w = z + x\n        return w * y\n    }\n}\n",
           "import XCTest\n\npublic class Calc: XCTestCase {\n    public func compute(_ a: Int) -> Int {\n        let x = a + 1\n        let y = x * 2\n        let z = y - 3\n        let w = z + x\n        return w * y\n    }\n\n    func testWorks() {}\n}\n"),
 "cpp": ({"CMakeLists.txt": "project(p)\n"}, ".cpp",
         "int compute(int a)\n" + C_BODY,
         "#include <gtest/gtest.h>\n\nint compute(int a)\n" + C_BODY + "\nTEST(Calc, Works) {}\n"),
 "rust": ({"Cargo.toml": "[package]\nname = \"p\"\nversion = \"0.1.0\"\n"}, ".rs",
          "pub fn compute(a: i32) -> i32 {\n    let x = a + 1;\n    let y = x * 2;\n    let z = y - 3;\n    let w = z + x;\n    w * y\n}\n",
          "#[cfg(test)]\nmod tests {\n    pub fn compute(a: i32) -> i32 {\n        let x = a + 1;\n        let y = x * 2;\n        let z = y - 3;\n        let w = z + x;\n        w * y\n    }\n\n    #[test]\n    fn works() {}\n}\n"),
 "r": ({"DESCRIPTION": "Package: p\nVersion: 0.1\n"}, ".R",
       "compute <- function(a) {\n  x <- a + 1\n  y <- x * 2\n  z <- y - 3\n  w <- z + x\n  w * y\n}\n",
       "library(testthat)\n\ncompute <- function(a) {\n  x <- a + 1\n  y <- x * 2\n  z <- y - 3\n  w <- z + x\n  w * y\n}\n\ntest_that(\"works\", { expect_true(TRUE) })\n"),
}
# The two paths (without the extension) where the default src/calc and src/other do not make both files take part in
# each check: Go and the JVM in two packages (a duplicate name across packages), R in a package's R/ directory (the
# test-file check reads an R package's files)
PATHS = {"go": ("calc/calc", "other/other"), "java": ("src/main/java/p/Calc", "src/main/java/q/Calc"),
         "kotlin": ("src/main/kotlin/p/Calc", "src/main/kotlin/q/Calc"), "r": ("R/calc", "R/other")}
# The package line of the second file where the two files are in two packages
SECOND_PACKAGE = {"java": ("package p", "package q"), "kotlin": ("package p", "package q"),
                  "go": ("package calc", "package other")}
# The samples of the naming row (the designer's answer 12 (b) of 2026-12-08). The marker files of each language's
# project:
NAMING_MARKERS = {
    "python": {"pyproject.toml": "[project]\nname='p'\n"},
    "javascript": {"package.json": "{}\n"},
    "typescript": {"package.json": "{}\n", "tsconfig.json": "{}\n"},
    "go": {"go.mod": "module example.com/p\n\ngo 1.21\n"},
    "java": {"pom.xml": "<project/>\n"},
    "kotlin": {"settings.gradle.kts": "\n"},
    "rust": {"Cargo.toml": "[package]\nname = \"p\"\nversion = \"0.1.0\"\n"},
    "php": {"composer.json": '{"autoload": {"psr-4": {"App\\\\": "src/"}}}\n'},
    "csharp": {"App.csproj": "<Project Sdk=\"Microsoft.NET.Sdk\"></Project>\n"},
    "swift": {"Package.swift": "// swift-tools-version:5.9\nimport PackageDescription\n"
                               "let package = Package(name: \"P\", targets: [.target(name: \"P\", path: \"src\")])\n"},
    "cpp": {"CMakeLists.txt": "project(p)\n"},
    "r": {"DESCRIPTION": "Package: p\nVersion: 0.1\n"},
}
# Each half a naming cell states, for the languages whose cell names test functions: (the half's words in the cell,
# the files of the project, the (path, name) of the functions it leaves out, the (path, name) of the functions it does
# not: the same name where the half does not hold, or another function of the same file). Every name breaks the
# functions style of its language
_JAVA_TEST = ("src/test/java/p/CalcTest.java", "package p;\n\nimport org.junit.jupiter.api.Test;\n\nclass CalcTest {\n"
                                               "    @Test\n    void adds_two() {}\n\n    void adds_three() {}\n}\n")
_JAVA_MAIN = ("src/main/java/p/Calc.java", "package p;\n\nimport org.junit.jupiter.api.Test;\n\nclass Calc {\n"
                                           "    @Test\n    void adds_two() {}\n}\n")
_KOTLIN_TEST = ("src/test/kotlin/p/CalcTest.kt", "package p\n\nimport org.junit.jupiter.api.Test\n\nclass CalcTest {\n"
                                                 "    @Test\n    fun adds_two() {}\n\n    fun `adds three`() {}\n\n"
                                                 "    fun adds_four() {}\n}\n")
_KOTLIN_MAIN = ("src/main/kotlin/p/Calc.kt", "package p\n\nimport org.junit.jupiter.api.Test\n\nclass Calc {\n"
                                             "    @Test\n    fun adds_two() {}\n\n    fun `adds three`() {}\n}\n")
_PHP_MARKED = ("src/CalcCase.php", "<?php\nnamespace App;\n\nuse PHPUnit\\Framework\\Attributes\\Test;\n\n"
                                   "class CalcCase\n{\n    #[Test]\n    public function adds_two() {}\n\n"
                                   "    /** @test */\n    public function adds_three() {}\n\n"
                                   "    public function test_adds_four() {}\n\n    public function adds_five() {}\n}\n")
_CPP_OTHER = ("src/other.cpp", "void Adds_Two() {}\n")
# The methods GoogleTest fixes, as CONFIG.md section 3 names them (the code's list is
# checkers.naming_languages.CPP_FRAMEWORK_NAMES; the rows test holds the cell to it)
GTEST_METHODS = ("SetUp", "TearDown", "SetUpTestSuite", "TearDownTestSuite", "TestBody")
NAMING_HALVES = {
    "python": (
        ("`setUp...`, `tearDown...` and the method `runTest`",
         {"tests/test_calc.py": "import unittest\n\n\nclass CalcTest(unittest.TestCase):\n    def setUpFoo(self):\n"
                                "        pass\n\n    def tearDownBar(self):\n        pass\n\n    def runTest(self):\n"
                                "        pass\n\n    def helperTwo(self):\n        pass\n\n\ndef testAddsTwo():\n"
                                "    assert True\n",
          "src/other.py": "def runTest():\n    return 1\n"},
         (("tests/test_calc.py", "setUpFoo"), ("tests/test_calc.py", "tearDownBar"), ("tests/test_calc.py", "runTest")),
         (("tests/test_calc.py", "helperTwo"), ("tests/test_calc.py", "testAddsTwo"), ("src/other.py", "runTest"))),
        ("by their name, wherever the file lies",
         {"src/fixture.py": "class Fixture:\n    def setUpFoo(self):\n        pass\n\n    def runTest(self):\n"
                            "        pass\n\n    def helperTwo(self):\n        pass\n"},
         (("src/fixture.py", "setUpFoo"), ("src/fixture.py", "runTest")), (("src/fixture.py", "helperTwo"),)),
    ),
    "go": (
        ("the `Test`, `Benchmark`, `Example` and `Fuzz` functions",
         {"calc/calc_test.go": "package calc\n\nimport \"testing\"\n\nfunc Test_adds_two(t *testing.T) {}\n"
                               "func Benchmark_adds_two(b *testing.B) {}\nfunc Example_adds_two() {}\n"
                               "func Fuzz_adds_two(f *testing.F) {}\nfunc helper_two() {}\n"},
         tuple(("calc/calc_test.go", f"{prefix}_adds_two") for prefix in ("Test", "Benchmark", "Example", "Fuzz")),
         (("calc/calc_test.go", "helper_two"),)),
        ("of a file named `*_test.go`",
         {"calc/calc_test.go": "package calc\n\nimport \"testing\"\n\nfunc Test_adds_two(t *testing.T) {}\n",
          "calc/calc.go": "package calc\n\nfunc Test_adds_two() {}\n"},
         (("calc/calc_test.go", "Test_adds_two"),), (("calc/calc.go", "Test_adds_two"),)),
    ),
    "java": (
        ("the functions with a test annotation", dict([_JAVA_TEST]), ((_JAVA_TEST[0], "adds_two"),),
         ((_JAVA_TEST[0], "adds_three"),)),
        ("of a file that is test code by the path rule", dict([_JAVA_TEST, _JAVA_MAIN]), ((_JAVA_TEST[0], "adds_two"),),
         ((_JAVA_MAIN[0], "adds_two"),)),
    ),
    "kotlin": (
        ("the functions with a test annotation", dict([_KOTLIN_TEST]), ((_KOTLIN_TEST[0], "adds_two"),),
         ((_KOTLIN_TEST[0], "adds_four"),)),
        ("and in Kotlin with a backticked name", dict([_KOTLIN_TEST]), ((_KOTLIN_TEST[0], "adds three"),),
         ((_KOTLIN_TEST[0], "adds_four"),)),
        ("of a file that is test code by the path rule", dict([_KOTLIN_TEST, _KOTLIN_MAIN]),
         ((_KOTLIN_TEST[0], "adds_two"), (_KOTLIN_TEST[0], "adds three")),
         ((_KOTLIN_MAIN[0], "adds_two"), (_KOTLIN_MAIN[0], "adds three"))),
    ),
    "php": (
        ("by an attribute", dict([_PHP_MARKED]), ((_PHP_MARKED[0], "adds_two"),), ((_PHP_MARKED[0], "adds_five"),)),
        ("a docblock", dict([_PHP_MARKED]), ((_PHP_MARKED[0], "adds_three"),), ((_PHP_MARKED[0], "adds_five"),)),
        ("or their name", dict([_PHP_MARKED]), ((_PHP_MARKED[0], "test_adds_four"),), ((_PHP_MARKED[0], "adds_five"),)),
        # a test method in a file that is no test code by its path is left out, a plain method under tests/ is judged
        ("wherever the file lies",
         {**dict([_PHP_MARKED]), "tests/CalcTest.php": "<?php\nnamespace App;\n\nclass CalcTest\n{\n"
                                                       "    public function adds_two() {}\n}\n"},
         ((_PHP_MARKED[0], "adds_two"),), (("tests/CalcTest.php", "adds_two"),)),
    ),
    "csharp": (
        ("every function of a file that is test code by the path rule",
         {"tests/CalcTests.cs": "namespace App;\n\npublic class CalcTests\n{\n    public void adds_two() { }\n}\n",
          "src/Other.cs": "namespace App;\n\npublic class Other\n{\n    public void adds_two() { }\n}\n"},
         (("tests/CalcTests.cs", "adds_two"),), (("src/Other.cs", "adds_two"),)),
        ("the methods with a test attribute such as `[Fact]` or `[Test]`",
         {"src/Calc.cs": "using Xunit;\n\nnamespace App;\n\npublic class Calc\n{\n    [Fact]\n"
                         "    public void adds_two() { }\n\n    [Test]\n    public void adds_three() { }\n\n"
                         "    public void adds_four() { }\n}\n"},
         (("src/Calc.cs", "adds_two"), ("src/Calc.cs", "adds_three")), (("src/Calc.cs", "adds_four"),)),
    ),
    "swift": (
        ("every function of a file that is test code by the path rule",
         {"Tests/PTests/CalcTests.swift": "func adds_two() {}\n", "src/Other.swift": "func adds_two() {}\n"},
         (("Tests/PTests/CalcTests.swift", "adds_two"),), (("src/Other.swift", "adds_two"),)),
        ("the `@Test` functions",
         {"src/Calc.swift": "import Testing\n\n@Test func adds_two() {}\n\nfunc adds_three() {}\n"},
         (("src/Calc.swift", "adds_two"),), (("src/Calc.swift", "adds_three"),)),
        # a parameter, or a type that does not inherit a ...TestCase, and the method is judged
        ("the methods with no parameters whose names begin `test`, in a type that inherits from a name ending in "
         "`TestCase`",
         {"src/CalcCase.swift": "import XCTest\n\nclass CalcCase: MyBaseTestCase {\n    func test_adds_two() {}\n"
                                "    func test_adds_three(x: Int) {}\n}\n",
          "src/Plain.swift": "class Plain {\n    func test_adds_two() {}\n}\n"},
         (("src/CalcCase.swift", "test_adds_two"),),
         (("src/CalcCase.swift", "test_adds_three"), ("src/Plain.swift", "test_adds_two"))),
    ),
    "cpp": (
        # GoogleTest's five methods in a file that is no test code; a free function of a name and another method judged
        (", wherever the file lies, and",
         {"src/fixture.cpp": "class Fixture {\n" + "".join(f"  void {name}() {{}}\n" for name in GTEST_METHODS)
                             + "  void Other_Thing() {}\n};\n",
          "src/free.cpp": "void SetUp() {}\n"},
         tuple(("src/fixture.cpp", name) for name in GTEST_METHODS),
         (("src/fixture.cpp", "Other_Thing"), ("src/free.cpp", "SetUp"))),
        ("every function of a file that is test code by the path rule",
         dict([("tests/calc.cpp", "void Adds_Two() {}\n"), _CPP_OTHER]), (("tests/calc.cpp", "Adds_Two"),),
         ((_CPP_OTHER[0], "Adds_Two"),)),
        ("or by its content: a test head",
         dict([("src/head.cpp", "void Adds_Two() {}\nTEST(Calc, Works) {}\n"), _CPP_OTHER]),
         (("src/head.cpp", "Adds_Two"),), ((_CPP_OTHER[0], "Adds_Two"),)),
        ("or an include of a test framework",
         dict([("src/inc.cpp", "#include <gtest/gtest.h>\n\nvoid Adds_Two() {}\n"), _CPP_OTHER]),
         (("src/inc.cpp", "Adds_Two"),), ((_CPP_OTHER[0], "Adds_Two"),)),
    ),
}
# The languages whose cell names none: every function of test code is judged, a test function and a helper of a test
# file alike (files, (path, name) of the functions judged)
NAMING_SAMPLES = {
    "javascript": ({"src/calc.test.js": "function should_add_two() {}\nfunction Helper_two() {}\n"
                                        "describe(\"calc\", () => { it(\"adds\", should_add_two); });\n"},
                   (("src/calc.test.js", "should_add_two"), ("src/calc.test.js", "Helper_two"))),
    "typescript": ({"src/calc.test.ts": "export function should_add_two(): void {}\nfunction Helper_two(): void {}\n"
                                        "describe(\"calc\", () => { it(\"adds\", should_add_two); });\n"},
                   (("src/calc.test.ts", "should_add_two"), ("src/calc.test.ts", "Helper_two"))),
    "rust": ({"tests/calc.rs": "#[test]\nfn AddsTwo() {}\n\nfn HelperTwo() {}\n",
              "src/lib.rs": "pub fn ok() {}\n\n#[cfg(test)]\nmod tests {\n    #[test]\n    fn AddsThree() {}\n}\n"},
             (("tests/calc.rs", "AddsTwo"), ("tests/calc.rs", "HelperTwo"), ("src/lib.rs", "AddsThree"))),
    "r": ({"tests/testthat/test-calc.R": "library(testthat)\n\naddsTwo.Helper_x <- function() {\n  1\n}\n\n"
                                        "test_that(\"adds\", {\n  expect_equal(addsTwo.Helper_x(), 1)\n})\n",
           "tests/testthat/helper-calc.R": "makeThing.Helper_y <- function() {\n  2\n}\n"},
          (("tests/testthat/test-calc.R", "addsTwo.Helper_x"), ("tests/testthat/helper-calc.R", "makeThing.Helper_y"))),
}
