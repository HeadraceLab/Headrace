"""The test-file check for C#.

A C# file is a test file when its path matches the C# path rule (below a directory named tests, test, Tests or Test,
or one whose name ends in Tests, Test or Specs, at any depth, or named <X>Tests.cs, <X>Test.cs or <X>Specs.cs) or when
its project is a test project (the scan results' csharp_projects, read through csharp_projects.CsharpProjectIndex). A
C# source file counts as tested when <Stem>Tests.cs, <Stem>Test.cs or <Stem>Specs.cs (for a dotted stem,
JArray.Async.cs or Checkout.cshtml.cs, also those of the stem before the first .) exists in a test location (the index is built
with the C# rule, never the generic one: a C# file below spec/ or testdata/ is no test) or next to it, or when
test_presence.patterns names one; the source file never counts as its own test. Needs no test, read from the content:
a file that declares no method with a body outside interfaces (only interfaces, enums, delegates, records and classes
without methods, or nothing: GlobalUsings.cs, AssemblyInfo.cs, a Program.cs of top-level statements), and the files
below a Migrations directory (EF Core). The suggestion names tests/<Stem>Tests.cs (the stem before the first . for a
dotted one).
"""
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.checkers.base import is_test_path
from headrace.checkers.coverage import CSHARP_TEST_NAMES, TestCoverageChecker
from headrace.checkers.coverage_rules import NO_TEST_FILE_READING_MESSAGE
from headrace.language_checks import TEST_FILE_READS

# The finding of a file without a test: what the check reads of a csharp file's code (language_checks.TEST_FILE_READS)
MISSING_MESSAGE = NO_TEST_FILE_READING_MESSAGE.format(words=TEST_FILE_READS["csharp"])

CLASS = "namespace App.Services;\n\npublic class OrderService\n{\n    public void Place() { }\n}\n"
MISSING = (MISSING_MESSAGE, "consider adding a test file (for example tests/OrderServiceTests.cs), or name the project's test files in test_presence.patterns")
CSPROJ = '<Project Sdk="Microsoft.NET.Sdk" />\n'


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _tests(root: Path, rel: str, code=None, config=None, project_map=None):
    if code is None and (root / rel).is_file():
        code = (root / rel).read_text(encoding="utf-8")
    checker = TestCoverageChecker(root, "csharp", config, gitignore=None)
    return [(v.message, v.suggestion) for v in checker.check(rel, code, project_map)]


def test_csharp_has_test_patterns():
    assert TestCoverageChecker.has_patterns("csharp")
    assert TestCoverageChecker.LANGUAGE_TEST_PATTERNS["csharp"] == ["{stem}Tests.cs", "{stem}Test.cs", "{stem}Specs.cs"]
    assert CSHARP_TEST_NAMES == ("{stem}Tests.cs", "{stem}Test.cs", "{stem}Specs.cs")
    assert TestCoverageChecker.expected_test_names("OrderService.cs") == {"OrderServiceTests.cs", "OrderServiceTest.cs",
                                                                          "OrderServiceSpecs.cs"}
    assert TestCoverageChecker.example_test_name("OrderService.cs") == "tests/OrderServiceTests.cs"


def test_an_example_name_for_a_file_without_test_names_is_empty():
    """The latent IndexError of a language without test names (the check returns before it, so nothing reached it)"""
    assert TestCoverageChecker.example_test_name("main.rb") == ""  # a file of no language (main.cpp before C++)


@pytest.mark.parametrize("path, expected", [
    ("tests/App.Tests/Services/OrderServiceTests.cs", True), ("test/Foo.cs", True), ("src/Tests/Foo.cs", True),
    ("src/App.Tests/Foo.cs", True), ("src/App.UnitTests/Foo.cs", True), ("src/IntegrationTests/Foo.cs", True),
    ("src/UnitTests/Foo.cs", True), ("src/App.Specs/Foo.cs", True), ("src/App/FooTests.cs", True),
    ("src/App/Foo.cs", False), ("src/Testing/Foo.cs", False), ("spec/Foo.cs", False), ("testdata/Foo.cs", False),
    ("TESTS/Foo.cs", False), ("src/App/Contest.cs", False), ("src/__tests__/Foo.cs", False),
])
def test_csharp_test_paths(path, expected):
    assert is_test_path(path) is expected


def test_a_file_without_a_test_is_reported(tmp_path):
    root = _write(tmp_path, {"src/App/Services/OrderService.cs": CLASS})
    assert _tests(root, "src/App/Services/OrderService.cs") == [MISSING]


@pytest.mark.parametrize("test_path", ["tests/App.Tests/Services/OrderServiceTests.cs", "tests/OrderServiceTest.cs",
                                       "src/App.UnitTests/OrderServiceTests.cs",
                                       "src/App/Services/OrderServiceTests.cs",
                                       "test/Unit/OrderServiceTests.cs"])
def test_a_test_file_named_after_the_source_counts(tmp_path, test_path):
    root = _write(tmp_path, {"src/App/Services/OrderService.cs": CLASS, test_path: "class T {}\n"})
    assert _tests(root, "src/App/Services/OrderService.cs") == []


@pytest.mark.parametrize("test_path", ["spec/OrderServiceTests.py", "testdata/x/OrderServiceTests.java",
                                       "tests/OrderServiceSpec.cs", "tests/TestOrderService.cs",
                                       "tests/OrderService.cs", "tests/orderservicetests.cs"])
def test_other_files_are_no_test_of_the_source(tmp_path, test_path):
    root = _write(tmp_path, {"src/App/Services/OrderService.cs": CLASS, test_path: "class T {}\n"})
    assert _tests(root, "src/App/Services/OrderService.cs") == [MISSING]


def test_a_specs_file_next_to_the_source_tests_it(tmp_path):
    """A-6: <Stem>Specs.cs is a test file by its stem, so it is a test of the source too; mutant: Specs left out of
    the expected names reports ShipService.cs untested beside its own specs"""
    root = _write(tmp_path, {"src/App/Services/ShipService.cs": CLASS.replace("OrderService", "ShipService"),
                             "src/App/Services/ShipServiceSpecs.cs": "class S {}\n"})
    assert _tests(root, "src/App/Services/ShipService.cs") == []
    assert _tests(root, "src/App/Services/ShipServiceSpecs.cs") == []


@pytest.mark.parametrize("source, test_path", [
    ("src/Newtonsoft.Json/Linq/JArray.Async.cs", "Src/Newtonsoft.Json.Tests/Linq/JArrayTests.cs"),
    ("src/Web/Pages/Basket/Checkout.cshtml.cs", "tests/FunctionalTests/Web/Pages/Basket/CheckoutTest.cs"),
    ("src/Web/Pages/Basket/Checkout.cshtml.cs", "tests/CheckoutTests.cs"),
    ("src/Web/Pages/Basket/Checkout.cshtml.cs", "tests/Checkout.cshtmlTests.cs"),
])
def test_a_dotted_stem_is_tested_by_the_tests_of_its_base_stem(tmp_path, source, test_path):
    """A-7: the part of a partial class (JArray.Async.cs) and a code-behind file (Checkout.cshtml.cs) are tested under
    the name before the first .; mutant: only the whole stem (JArray.AsyncTests.cs) counts"""
    root = _write(tmp_path, {source: CLASS, test_path: "class T {}\n"})
    assert _tests(root, source) == []


def test_the_suggestion_for_a_dotted_stem_names_the_base_stem(tmp_path):
    root = _write(tmp_path, {"src/Web/Pages/Basket/Checkout.cshtml.cs": CLASS})
    assert _tests(root, "src/Web/Pages/Basket/Checkout.cshtml.cs") == [
        (MISSING_MESSAGE, "consider adding a test file (for example tests/CheckoutTests.cs), or name the project's test files in test_presence.patterns")]
    assert TestCoverageChecker.example_test_name("JArray.Async.cs") == "tests/JArrayTests.cs"
    assert TestCoverageChecker.expected_test_names("JArray.Async.cs") == {
        "JArray.AsyncTests.cs", "JArray.AsyncTest.cs", "JArray.AsyncSpecs.cs", "JArrayTests.cs", "JArrayTest.cs",
        "JArraySpecs.cs"}


def test_a_csharp_file_below_spec_is_no_test(tmp_path):
    """The index is built with the C# rule: spec/ is a test directory of the generic rule, not of C#"""
    root = _write(tmp_path, {"src/OrderService.cs": CLASS, "spec/Unit/OrderServiceTests.cs": "class T {}\n"})
    # OrderServiceTests.cs is a test by its own name wherever it lies
    assert _tests(root, "src/OrderService.cs") == []
    root = _write(tmp_path / "b", {"src/OrderService.cs": CLASS, "spec/Unit/OrderServiceCases.cs": "class T {}\n"})
    assert _tests(root, "src/OrderService.cs", config={"patterns": ["{stem}Cases.cs"]}) == [
        (f"no test file matching test_presence.patterns was found (the check reads {TEST_FILE_READS['csharp']})", "consider adding a test file (for example OrderServiceCases.cs), or adjust test_presence.patterns")]


@pytest.mark.parametrize("code", [
    "", "global using System;\nglobal using System.Linq;\n", '[assembly: InternalsVisibleTo("App.Tests")]\n',
    # A default interface method (with a body) still needs no test (TDD-6; mutant: interfaces among the tested
    # containers)
    "namespace App;\npublic interface IStore { void Save(); int Count() => 0; }\n",
    "namespace App;\npublic enum Level { Low, High }\npublic delegate void Changed(int x);\n",
    "namespace App;\npublic record Order(int Id, string Name);\npublic record struct Point(int X, int Y);\n",
    "namespace App;\npublic class Dto { public int Id { get; set; } public string Name { get; init; } = \"\"; }\n",
    "namespace App;\npublic abstract class Base { public abstract void Run(); }\n",
    'var builder = WebApplication.CreateBuilder(args);\nvar app = builder.Build();\napp.MapGet("/", () => "x");\n'
    "app.Run();\nstatic int Helper() => 1;\n",
])
def test_files_that_declare_no_method_need_no_test(tmp_path, code):
    root = _write(tmp_path, {"src/App/Program.cs": code})
    assert _tests(root, "src/App/Program.cs") == []


@pytest.mark.parametrize("code", [
    CLASS, "public struct Money { public decimal Round() => 0; }\n",
    "public record Order(int Id) { public int Total() => 0; }\n",
    "public static class Extensions { extension(string s) { public bool IsBlank() => s.Length == 0; } }\n",
    "public interface IStore { }\npublic class Store : IStore { void Save() { } }\n",
    "public class Store { public (int, int) Pair() { return (1, 2); } }\n",
])
def test_files_that_declare_a_method_need_a_test(tmp_path, code):
    root = _write(tmp_path, {"src/App/Store.cs": code})
    assert _tests(root, "src/App/Store.cs") == [
        (MISSING_MESSAGE, "consider adding a test file (for example tests/StoreTests.cs), or name the project's test files in test_presence.patterns")]


@pytest.mark.parametrize("path", ["src/Infrastructure/Data/Migrations/20240101_Initial.cs",
                                  "Migrations/AppDbContextModelSnapshot.cs"])
def test_migrations_need_no_test(tmp_path, path):
    root = _write(tmp_path, {path: CLASS})
    assert _tests(root, path) == []


def test_a_directory_named_like_migrations_elsewhere_needs_a_test(tmp_path):
    root = _write(tmp_path, {"src/MigrationsHelper/Runner.cs": CLASS})
    assert _tests(root, "src/MigrationsHelper/Runner.cs") == [
        (MISSING_MESSAGE, "consider adding a test file (for example tests/RunnerTests.cs), or name the project's test files in test_presence.patterns")]


def test_the_content_decides_and_the_disk_is_not_read(tmp_path):
    root = _write(tmp_path, {"src/Contracts.cs": CLASS})
    assert _tests(root, "src/Contracts.cs", code="public interface IContract { }\n") == []


def test_configured_patterns_replace_the_defaults(tmp_path):
    root = _write(tmp_path, {"src/OrderService.cs": CLASS, "tests/OrderServiceShould.cs": "class T {}\n"})
    assert _tests(root, "src/OrderService.cs") == [
        (MISSING_MESSAGE, "consider adding a test file (for example tests/OrderServiceTests.cs), or name the project's test files in test_presence.patterns")]
    assert _tests(root, "src/OrderService.cs", config={"patterns": ["{stem}Should.cs"]}) == []


# ---------- test projects (the scan results' csharp_projects) ----------

def _model(test: bool) -> dict:
    return {"projects": {"src/App": {"name": "App", "references": [], "test": False, "global_usings": []},
                         "src/Checks": {"name": "Checks", "references": ["src/App"], "test": test,
                                        "global_usings": []}},
            "files": {"src/App/OrderService.cs": "src/App", "src/Checks/OrderServiceTests.cs": "src/Checks",
                      "src/Checks/Builders/OrderBuilder.cs": "src/Checks",
                      "src/Checks/Cases/OrderServiceTest.cs": "src/Checks"}}


def test_a_file_of_a_test_project_is_test_code(tmp_path):
    root = _write(tmp_path, {"src/Checks/Builders/OrderBuilder.cs": CLASS})
    assert _tests(root, "src/Checks/Builders/OrderBuilder.cs", project_map={"csharp_projects": _model(True)}) == []
    assert _tests(root, "src/Checks/Builders/OrderBuilder.cs", project_map={"csharp_projects": _model(False)}) == [
        (MISSING_MESSAGE, "consider adding a test file (for example tests/OrderBuilderTests.cs), or name the project's test files in test_presence.patterns")]


def test_a_test_in_a_test_project_tests_the_source(tmp_path):
    """The default names (<Stem>Tests.cs, <Stem>Test.cs) are test files by the path rule wherever they lie; a
    configured name counts in a test project, which matches no path rule here (src/Checks/Cases)"""
    root = _write(tmp_path, {"src/App/OrderService.cs": CLASS, "src/Checks/Cases/OrderServiceCase.cs": "x\n"})
    config = {"patterns": ["{stem}Case.cs"]}
    model = _model(True)
    model["files"]["src/Checks/Cases/OrderServiceCase.cs"] = "src/Checks"
    assert _tests(root, "src/App/OrderService.cs", config=config, project_map={"csharp_projects": model}) == []
    model["projects"]["src/Checks"]["test"] = False
    assert _tests(root, "src/App/OrderService.cs", config=config, project_map={"csharp_projects": model}) == [
        (f"no test file matching test_presence.patterns was found (the check reads {TEST_FILE_READS['csharp']})", "consider adding a test file (for example OrderServiceCase.cs), or adjust test_presence.patterns")]


def test_a_class_of_test_methods_outside_a_test_project_is_main_code(tmp_path):
    """TDD-7: the test-file check reads the path rule and the project model, never the test attributes, so a [Fact]
    class under src/ of a project that is no test project needs a test and is no test of the source it is named
    after; mutant: a file holding a test attribute read as test code"""
    facts = "namespace App;\npublic class OrderServiceFacts\n{\n    [Fact]\n    public void Places() { }\n}\n"
    root = _write(tmp_path, {"src/App/OrderService.cs": CLASS, "src/App/OrderServiceFacts.cs": facts})
    model = _model(False)
    model["files"]["src/App/OrderServiceFacts.cs"] = "src/App"
    project_map = {"csharp_projects": model}
    assert _tests(root, "src/App/OrderServiceFacts.cs", project_map=project_map) == [
        (MISSING_MESSAGE, "consider adding a test file (for example tests/OrderServiceFactsTests.cs), or name the project's test files in test_presence.patterns")]
    assert _tests(root, "src/App/OrderService.cs", project_map=project_map) == [MISSING]


def test_without_csharp_projects_or_project_files_only_the_path_rule_applies(tmp_path):
    root = _write(tmp_path, {"src/Checks/Builders/OrderBuilder.cs": CLASS})
    assert _tests(root, "src/Checks/Builders/OrderBuilder.cs", project_map={"files": []}) == [
        (MISSING_MESSAGE, "consider adding a test file (for example tests/OrderBuilderTests.cs), or name the project's test files in test_presence.patterns")]


# ---------- through the guard ----------

def test_a_csharp_project_reports_through_the_guard(tmp_path):
    root = _write(tmp_path, {"App.sln": "", "src/App/App.csproj": CSPROJ, "App.csproj": CSPROJ,
                             "src/App/Services/OrderService.cs": CLASS, "src/App/Contracts.cs": "interface IA {}\n",
                             "tests/App.Tests/Services/PaymentServiceTests.cs": "class T {}\n",
                             "src/App/Services/PaymentService.cs": CLASS.replace("OrderService", "PaymentService")})
    guard = Headrace(str(root))
    assert guard.language == "csharp"
    found = {rel: [v.message for v in guard.check_file(rel).violations if v.type == "test_presence"]
             for rel in ("src/App/Services/OrderService.cs", "src/App/Contracts.cs",
                         "src/App/Services/PaymentService.cs",
                         "tests/App.Tests/Services/PaymentServiceTests.cs")}
    assert found == {"src/App/Services/OrderService.cs": [MISSING_MESSAGE],
                     "src/App/Contracts.cs": [], "src/App/Services/PaymentService.cs": [],
                     "tests/App.Tests/Services/PaymentServiceTests.cs": []}
    notes = guard.check_file("src/App/Contracts.cs").skipped_checks
    assert not any(note.startswith("test file check") for note in notes)



def test_the_test_file_index_holds_the_csharp_files_of_the_path_rule(tmp_path):
    """The index counts a C# file by the C# path rule; every other C# file goes to the files the project index looks
    at (the check also asks the project index, which applies the path rule too, so only the index tells them apart)"""
    root = _write(tmp_path, {"src/App/Services/OrderService.cs": CLASS,
                             "src/App.UnitTests/Services/OrderServiceTests.cs": "class T { }\n",
                             "src/Checks/OrderServiceSpecs.cs": "class S { }\n", "Test/Helper.cs": "class H { }\n",
                             "spec/Fixture.cs": "class P { }\n"})
    checker = TestCoverageChecker(root, "csharp", None, gitignore=None)
    names = checker._test_index()
    assert {"OrderServiceTests.cs", "OrderServiceSpecs.cs", "Helper.cs"} <= names
    assert not names & {"OrderService.cs", "Fixture.cs"}
    assert checker._csharp_paths == {"OrderService.cs": ["src/App/Services/OrderService.cs"],
                                     "Fixture.cs": ["spec/Fixture.cs"]}
