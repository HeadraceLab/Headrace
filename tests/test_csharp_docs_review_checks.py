"""Round 1 of the milestone review, the decided checks: the timing tests docs/TESTING.md names (read from
tests/test_csharp_symbols.py and tests/test_csharp_patterns.py), test names, scan scope, naming, duplicates,
project-wide static usings and dangerous calls (split out of tests/test_csharp_docs.py, which keeps the GUIDE
"Supported languages" part)."""
import re
from pathlib import Path

import _changelog
from headrace import Headrace
from headrace.checkers.base import is_test_path
from headrace.checkers.naming import NamingChecker
from headrace.checkers.patterns import ForbiddenPatternChecker
from headrace.checkers.coverage import TestCoverageChecker
from headrace.csharp_symbols import is_csharp_test_path
from headrace.source_walk import should_skip_dir

from _csharp_docs import (ROOT, README, CONFIG, TESTING, CSPROJ, SLN, _section, _write, _index, _unreleased,
                          _config_section)
from test_csharp_docs import _line, _feature_row


TIMING = ("`tests/test_csharp_patterns.py::test_csharp_dangerous_calls_take_linear_time` (500 statements on one line with "
          "2,000), `test_a_long_chain_of_command_texts_is_read_within_a_bound` (2,000 assignments with 8,000), and "
          "`test_long_concatenations_and_deep_parentheses_take_linear_time` (5,000 operands with 20,000, and 1,000 "
          "parentheses with 4,000) in the same file take the fastest of 5 runs and compare the two inputs at a ratio of "
          "at most 8 (with the baseline counted as at least 100 milliseconds), and "
          "`test_the_global_usings_are_gathered_once_per_scan_result` there bounds 300 checks against 5,000 entries at 5 "
          "seconds; `tests/test_csharp_projects_linear.py::test_resolution_takes_linear_time_in_the_files_and_the_global_usings` "
          "and `test_the_project_model_takes_linear_time_in_the_files` take the fastest of 5 runs and compare 750 files "
          "with 3,000 on the same terms, the first also bounding 3,000 files at 4 seconds, and "
          "`test_a_one_line_project_file_of_thousands_of_items_reads_in_linear_time` compares 5,000 items with 20,000 on "
          "the same terms; `tests/test_csharp_duplication.py::test_a_large_group_of_one_name_is_checked_in_linear_time` "
          "takes the fastest of 5 runs and compares a group of 500 files of one name with 2,000 on the same terms, and "
          "`test_checking_many_files_against_large_scan_results_is_fast` there bounds 500 checks against 5,000 entries at "
          "5 seconds.")


REWORK_TIMING = ("The C# review's rework added six more: "
                 "`tests/test_csharp_symbols.py::test_a_long_dotted_head_the_qualifier_rule_cannot_consume_is_linear` (8K of "
                 "dotted segments with 32K) and `test_statements_that_open_with_an_unclosed_bracket_are_linear` (8K of `;[` "
                 "with 32K, and 32K of `[A void M() { }` with 128K), "
                 "`tests/test_csharp_detection.py::test_reading_a_corrupted_solution_is_linear` (a `.slnx` of 16K with 64K "
                 "and a `.sln` of 64K with 256K, their entries never closed), and in `tests/test_csharp_projects_linear.py` "
                 "`test_entries_declaring_one_name_index_in_linear_time` (8,000 entries of one type name with 32,000), "
                 "`test_nested_groups_read_in_linear_time` (10,000 nested item groups with 40,000, and 8,000 nested property "
                 "groups with 32,000), and `test_items_under_deep_conditions_read_in_linear_time` (2,000 nested conditions "
                 "followed by 2,000 items with 8,000, and 1,500 conditions without items with 6,000, read forty times per "
                 "measurement); each takes the fastest of 5 runs and compares the two inputs at a ratio of at most 8 (with "
                 "the baseline counted as at least 100 milliseconds), with no absolute bound. "
                 "The nested enums of 2026-11-27 added two: "
                 "`tests/test_csharp_symbols.py::test_nested_types_each_holding_an_enum_are_linear` compares 64K of nested "
                 "types that each hold an enum with 256K, the two taken in turn (`in_turn`), at a ratio of at most 8 (with "
                 "the baseline counted as at least 100 milliseconds), and "
                 "`test_nested_types_each_holding_an_enum_take_memory_linear_in_their_depth` compares the memory peak of "
                 "2,000 such types with 8,000 at a ratio of at most 8 (with the baseline counted as at least 1 MB); neither "
                 "has an absolute bound. ")
FULL_LOAD = ("If they fail occasionally under full load, rerun them on an idle machine first; to verify under full load, "
             "start 14 busy-loop processes to saturate the CPU and then rerun the timing tests.")


def test_testing_names_the_six_timing_tests_of_the_rework_with_their_sizes():
    """R2D-9: the six follow the C# timing tests, before the closing advice that covers every timing test, each with
    the sizes its test uses"""
    paragraph = _line(TESTING, "The timing tests (")
    # The Swift timing tests of the foundation follow, before the closing advice
    tail = paragraph[paragraph.index(TIMING):]
    assert tail.startswith(TIMING + " " + REWORK_TIMING + "The Swift timing tests") and tail.endswith(" " + FULL_LOAD)
    tests = ROOT / "tests"
    symbols = (tests / "test_csharp_symbols.py").read_text(encoding="utf-8")
    assert symbols.count("1 << 13),") == 3 and '"[A void M() { } " * (n // 16), 1 << 15)' in symbols
    assert symbols.count("make(4 * small)") == 2
    detection = (tests / "test_csharp_detection.py").read_text(encoding="utf-8")
    for fact in ('("App.slnx", "<Project \\n", 1 << 14)', '("App.slnx", \'<Project Path="\\n\', 1 << 14)',
                 '("App.sln", "Project(\\n", 1 << 16)', "4 * small // len(unit)"):
        assert fact in detection, fact
    projects = (tests / "test_csharp_projects_linear.py").read_text(encoding="utf-8")
    for fact in ("_same_name(8000)", "_same_name(32000)", '_reader_ratio(items, 10000, 40000',
                 '_reader_ratio(properties, 8000, 32000', '_reader_ratio(text, 2000, 8000', "bare(1500), bare(6000)",
                 "for _ in range(40)"):
        assert fact in projects, fact


def test_testing_names_every_csharp_timing_test_and_its_bounds():
    """D-7: every C# timing test with its terms, read against the tests themselves"""
    paragraph = _line(TESTING, "The timing tests (")
    assert "these four have no absolute bound. " + TIMING in paragraph
    tests = ROOT / "tests"
    patterns = (tests / "test_csharp_patterns.py").read_text(encoding="utf-8")
    for fact in ("_time(code(500))", "_time(code(2000))", "_time(chain(2000))", "_time(chain(8000))",
                 "(concatenation, 5000), (nested, 1000)", "_time(build(4 * count))", "from _timing import",
                 "for number in range(5000)]", "for number in range(300):", "start < 5.0"):
        assert fact in patterns, fact
    assert patterns.count("large <= 8 * max(small, 0.1)") == 3
    projects = (tests / "test_csharp_projects_linear.py").read_text(encoding="utf-8")
    for fact in ("_resolve(750)", "_resolve(3000)", "large < 4.0", '_tree(tmp_path / "small", 750)',
                 '_tree(tmp_path / "large", 3000)', "text(2500), text(10000)", "len(facts.items) == 20000", "from _timing import",
                 "large < 8 * max(small, 0.1)"):
        assert fact in projects, fact
    duplication = (tests / "test_csharp_duplication.py").read_text(encoding="utf-8")
    for fact in ("max(_group_time(500), 0.1)", "_group_time(2000)", "large <= 8 * small", "from _timing import",
                 "for number in range(5000)]", "for number in range(500):", "elapsed < 5.0"):
        assert fact in duplication, fact
    timed = {path.name: re.findall(r"^def (test_\w+)", path.read_text(encoding="utf-8"), re.M)
             for path in tests.glob("test_csharp_*.py") if re.search(r"perf_counter|from _timing import", path.read_text(encoding="utf-8"))}
    named = set(re.findall(r"(test_\w+)`", paragraph[paragraph.index("The C# timing tests"):]))
    timing = {name for names in timed.values() for name in names
              if re.search(r"linear|within_a_bound|_is_fast$|gathered_once", name)}
    assert timing <= named, sorted(timing - named)


def test_changelog_names_the_generic_test_directories_that_do_not_count_for_csharp():
    """R-3: the generic test directories do not make a `.cs` file a test file (R2D-15: the entry adds C#, so it
    states the rule rather than a change)"""
    entry = _line(_unreleased("Added"), "- C# test-file check:")
    assert ("the files of the test projects that the scan results' `csharp_projects` names are test files (the generic "
            "`__tests__`, `spec`, and `testdata` directories do not make a `.cs` file a test file).") in entry
    for directory in ("__tests__", "spec", "testdata"):
        assert not is_test_path(f"src/{directory}/Helper.cs") and is_test_path(f"src/{directory}/helper.py"), directory


DOTTED_STEM = ("for a source whose stem holds a `.`, such as the part `JArray.Async.cs` of a partial class or the "
               "code-behind `Checkout.cshtml.cs` of a page, the test names of the stem before its first `.` count too "
               "(`JArrayTests.cs`, `CheckoutTests.cs`, or `CheckoutTest.cs`)")


def test_csharp_test_names_include_specs_and_the_base_name_of_a_dotted_stem():
    """A-6 and A-7 (design section 6, round-1 decisions and the amendments after verify-A-realrepos), run: the names
    of a dotted stem and the stem rule"""
    block = _config_section(6)
    bullet = _line(block, "  - C#:")
    assert ("  - C#: `<Stem>Tests.cs`, `<Stem>Test.cs`, or `<Stem>Specs.cs` (the xUnit, NUnit, and MSTest names, and "
            "the name of a specification-style test), in any test location or next to the source") in bullet
    assert "since the lookup is by file name; " + DOTTED_STEM + "; the source file never counts as its own test." \
        in bullet
    # The stem rule of A-6: a file whose stem ends in Specs is a test file anywhere
    assert "or when its stem ends in `Tests`, `Test`, or `Specs` (`OrderServiceTests.cs`)" in block
    entry = _line(_unreleased("Added"), "- C# test-file check:")
    assert ("a C# source file counts as tested when `<Stem>Tests.cs`, `<Stem>Test.cs`, or `<Stem>Specs.cs` exists in a "
            "test location") in entry
    assert DOTTED_STEM[0].upper() + DOTTED_STEM[1:] + "." in entry
    assert "OrderSpecs.cs" in TestCoverageChecker.expected_test_names("Order.cs")
    assert TestCoverageChecker.expected_test_names("JArray.Async.cs") >= {"JArrayTests.cs", "JArrayTest.cs",
                                                                         "JArraySpecs.cs"}
    assert is_csharp_test_path(["src", "App"], "OrderServiceSpecs.cs")


def test_scan_scope_says_the_root_level_skips_apply_to_csharp_projects(tmp_path):
    """RR-5, follow-up item 8: a root `build` with a `.csproj` at its top or one level below it is scanned"""
    scope = _line(README, "- **Scan scope**:")
    assert ("a `packages` directory next to a solution is scanned. In a C# repository too, the names skipped only at "
            "the project root level (`build`, `dist`, `out`, and the others above) are skipped at that root and "
            "scanned as usual next to a nested `*.csproj`, and a `build` directory there with a `*.csproj` at the top "
            "of the directory or one level below it (`build/_build.csproj`, the build project of Nuke, or "
            "`build/BenchmarkDotNet.Build/BenchmarkDotNet.Build.csproj`, that of Cake) is scanned.") in scope
    assert ("In projects of every language, a directory skipped only by its name (a name skipped at the project root "
            "level, or an output directory such as `bin`, `obj`, `build`, or `target` next to its build file) is "
            "scanned when a project manifest sits at the top of the directory or one level below it: a `go.mod`, `Cargo.toml`, `composer.json`, "
            "`*.csproj`, `Package.swift`, `pom.xml`, `build.gradle`, `build.gradle.kts`, `settings.gradle`, "
            "`settings.gradle.kts`, or `CMakeLists.txt`; a directory that holds a `CMakeCache.txt` or a `pyvenv.cfg`, "
            "and a `vendor` directory next to a `go.mod`, a `Cargo.toml`, or a `composer.json`, stay skipped.") in scope
    assert "at the root of a C# project too" not in README
    assert "(the build project of Cake or Nuke) included" not in README
    _write(tmp_path, {"App.sln": SLN, "src/App/App.csproj": CSPROJ, "build/Build/Build.csproj": CSPROJ,
                      "build/Build/Program.cs": "class Program { }\n", "src/App/A.cs": "class A { }\n",
                      "src/App/build/B.cs": "class B { }\n", "src/App/out/O.cs": "class O { }\n",
                      "src/Other/build/Build.csproj": CSPROJ, "src/Other/build/OB.cs": "class OB { }\n"})
    assert not should_skip_dir(str(tmp_path), "build", str(tmp_path), gitignore=None)
    assert sorted(e["path"] for e in Headrace(str(tmp_path)).scan_project()["files"]) == [
        "build/Build/Program.cs", "src/App/A.cs", "src/App/build/B.cs", "src/App/out/O.cs", "src/Other/build/OB.cs"]
    _write(tmp_path, {"build/_build.csproj": CSPROJ, "build/Build.cs": "class Build { }\n"})
    assert not should_skip_dir(str(tmp_path), "build", str(tmp_path), gitignore=None)
    assert sorted(e["path"] for e in Headrace(str(tmp_path)).scan_project()["files"]) == [
        "build/Build.cs", "build/Build/Program.cs", "src/App/A.cs", "src/App/build/B.cs", "src/App/out/O.cs",
        "src/Other/build/OB.cs"]
    config = (Path(__file__).resolve().parents[1] / "CONFIG.md").read_text(encoding="utf-8")
    assert ("- Before any scope applies, the scan leaves out hidden, dependency, and build directories (\"Scan scope\" "
            "in docs/GUIDE.md); a directory left out only by its name, such as a root `build` or a `target` next to a "
            "`pom.xml`, is scanned when a project manifest sits at the top of the directory or one level below it "
            "(`build/_build.csproj`, `build/BenchmarkDotNet.Build/BenchmarkDotNet.Build.csproj`).") in config
    unreleased = _changelog.since("internal 0.1.1")
    assert ("- Scan scope: a directory skipped only by its name (such as a root `build`, or a `target` next to a "
            "`pom.xml`) is scanned when a project manifest sits at the top of the directory or one level below it "
            "(`build/_build.csproj`, `build/BenchmarkDotNet.Build/BenchmarkDotNet.Build.csproj`)") in unreleased


N1 = ("In test code, the path rule exempts the functions, and the type names and `const` field names are checked as "
      "those of main code are.")
N2 = ("Underscores that a generated table of constants carries by design (`Net10_0`, `Rule_Run_Id`) are accepted with "
      "`naming.ignore` patterns, for example `ignore: [\"Net*_*\", \"Rule_*\"]`.")


def test_config_naming_says_test_types_and_constants_are_checked(tmp_path):
    """N-1 and N-2 (amendments after verify-A-realrepos): one sentence each in section 3"""
    item = _line(_config_section(3), "- C# names are taken from the source")
    assert "so the test projects of section 6 count through their path. " + N1 + " " + N2 in item
    code = "namespace App;\nclass lower_case\n{\n    const int max_items = 1;\n    void do_it() { }\n}\n"
    found = NamingChecker({}, "csharp").check(code, "tests/App.Tests/OrderTests.cs")
    assert sorted(v.message.split(" '")[0] for v in found) == ["class name", "constant name"]
    table = "namespace App;\nstatic class Monikers\n{\n    const int Net10_0 = 1;\n    const int Rule_Run_Id = 2;\n}\n"
    assert len(NamingChecker({}, "csharp").check(table, "src/Monikers.cs")) == 2
    assert NamingChecker({"ignore": ["Net*_*", "Rule_*"]}, "csharp").check(table, "src/Monikers.cs") == []


PLATFORMS = ("Two files of one project below different `Platforms/<name>/` directories, where the name is `Android`, `iOS`, "
             "`MacCatalyst`, `Windows`, or `Tizen` (the .NET MAUI and Xamarin layout, which compiles each directory for "
             "its own target platform), never clash.")
# R2D-13: "whether" no longer reads as "regardless of"; the count is the other files of the group
GROUP_COST = ("For each other file that declares its name, a checked file is tested for whether the two compile "
              "together, so a group of k files of one name costs k - 1 such tests per checked file.")


def test_config_duplicates_state_the_platform_directories_and_the_group_cost(tmp_path, monkeypatch):
    """RR-3 (path-only rule, amendments after verify-A-realrepos) and RB-7 (as designed), run: a group of six files
    of one name in six unrelated projects costs five tests per checked file"""
    bullet = _line(_config_section(5), "- C#: the check compares types")
    assert "projects that do not reference each other are never compared. " + PLATFORMS + " " + GROUP_COST in bullet
    from headrace.csharp_projects import CsharpProjectIndex
    files = {f"P{i}/P{i}.csproj": CSPROJ for i in range(6)}
    files.update({f"P{i}/Same.cs": "namespace N;\npublic class Same { }\n" for i in range(6)})
    guard = Headrace(str(_write(tmp_path, files)), language="csharp")
    guard.check_file("P0/Same.cs")
    calls = []
    original = CsharpProjectIndex.compile_together
    monkeypatch.setattr(CsharpProjectIndex, "compile_together",
                        lambda self, a, b: calls.append((a, b)) or original(self, a, b))
    assert [v for v in guard.check_file("P0/Same.cs").violations if v.type == "duplication"] == []
    assert len(calls) == 5


PROJECT_WIDE = ("a project-wide `using static` (a `global using static` in another file, or a `<Using Include>` item with `Static=\"true\"`) links a file to the files of its type only when the file uses the type's name or, for an enum, one of its members as an identifier (`Information` for `LogEventLevel`; a common member name such as `Error` or `Debug` links every file that uses it), a bare member of any other type giving no edge, while a project-wide alias, and a file's own `using static` or alias, link the file whatever it uses")


def test_config_project_wide_static_usings_link_the_files_that_use_the_type(tmp_path):
    """B-2 (amendments after verify-B-tdd) and follow-up item 6, run with a `<Using Include Static>` item alone: a file
    that names the type links, a bare member of a static class does not, and the file's own `using static` links
    whatever it uses"""
    bullet = _line(_config_section(2), "   - C# `using` directives name")
    assert "at or above its directory, applies to every file of the project, and " + PROJECT_WIDE + "; " in bullet
    entry = _line(_unreleased("Added"), "- C# layer dependencies and import resolution:")
    assert ("and a `global using` to every file of its project (a project-wide `using static` to the files that use the type's name, a project-wide alias to every file; enum members: the C# enum members entry below); the project files are read, and the project references closed, in time linear in their size") in entry
    tests = CSPROJ.replace("</Project>", '<ItemGroup><ProjectReference Include="..\\Lib\\Lib.csproj" />'
                                         '<Using Include="Lib.Clock" Static="true" /></ItemGroup></Project>')
    index = _index(tmp_path, {"Lib/Lib.csproj": CSPROJ,
                              "Lib/Clock.cs": "namespace Lib;\npublic static class Clock { public static int Now; }\n",
                              "T/T.csproj": tests,
                              "T/Names.cs": "namespace T;\npublic class Names { int x = Clock.Now; }\n",
                              "T/Bare.cs": "namespace T;\npublic class Bare { int x = Now; }\n",
                              "T/Own.cs": "using static Lib.Clock;\nnamespace T;\npublic class Own { }\n"})
    assert index.implicit_targets("T/Names.cs") == ["Lib/Clock.cs"]
    assert index.implicit_targets("T/Bare.cs") == []
    assert index.targets("static:Lib.Clock", "T/Own.cs") == ["Lib/Clock.cs"]


README_PROJECT_WIDE = ("and a `global using`, or a `<Using Include>` item of a project file or of its "
                       "`Directory.Build.props`, applies to every file of the project, a project-wide `using static` "
                       "linking a file only when the file uses the type's name or, for an enum, one of its members (a "
                       "bare member of any other type gives no edge) and a project-wide alias linking every file;")


def test_readme_gives_the_project_wide_static_using_rule(tmp_path):
    """R2D-4 and R2R-1 (B-2, kept by the round-2 decisions; follow-up item 6): the GUIDE states the rule that
    CONFIG.md gives, the enum member included; run with an enum whose members a file uses bare"""
    assert README_PROJECT_WIDE in _line(README, "- **Recognition of dependencies between files**:")
    assert "a bare member of any other type giving no edge" in _line(_config_section(2),
                                                                     "   - C# `using` directives name")
    files = {"App.csproj": CSPROJ, "src/Level.cs": "namespace App;\npublic enum Level { Low, High }\n",
             "src/G.cs": "global using static App.Level;\n",
             "src/Bare.cs": "namespace Other;\nclass Bare { object x = High; }\n",
             "src/Named.cs": "namespace Other;\nclass Named { object x = Level.High; }\n",
             "src/Neither.cs": "namespace Other;\nclass Neither { object x = Medium; }\n"}
    index = _index(tmp_path, files)
    assert index.implicit_targets("src/Bare.cs") == ["src/Level.cs"]
    assert index.implicit_targets("src/Neither.cs") == []
    assert index.implicit_targets("src/Named.cs") == ["src/Level.cs"]


def test_changelog_csharp_entries_give_the_decided_resolution_and_duplicate_rules(tmp_path):
    """D-6 and RR-3 in the unreleased entries (amended, since the whole C# support is unreleased), run: two
    `Platforms/<name>/` copies do not clash, a copy outside them does"""
    added = _unreleased("Added")
    assert ("a `using` written inside a namespace block or after a file-scoped namespace as the compiler resolves it, as the first `<enclosing namespace>.<name>`, from the innermost enclosing namespace outward, that is the project's own, else as written (a using that holds `global::` or an extern alias `X::` as written),") \
        in _line(added, "- C# layer dependencies and import resolution:")
    assert ("`internal` types never clash across projects, and two files of one project below different "
            "`Platforms/<name>/` directories (the .NET MAUI and Xamarin layout) never clash.") \
        in _line(added, "- C# duplicate detection:")
    files = {"App.csproj": CSPROJ, "src/App/Platforms/iOS/T.cs": "namespace App;\npublic class T { }\n",
             "src/App/Platforms/Android/T.cs": "namespace App;\npublic class T { }\n"}
    guard = Headrace(str(_write(tmp_path, files)), language="csharp")
    guard.scan_project()
    assert [v for v in guard.check_file("src/App/Platforms/iOS/T.cs").violations if v.type == "duplication"] == []
    _write(tmp_path, {"src/App/Services/T.cs": "namespace App;\npublic class T { }\n"})
    guard.scan_project()
    assert len([v for v in guard.check_file("src/App/Platforms/iOS/T.cs").violations if v.type == "duplication"]) == 1


RECEIVER = ("and a `.Deserialize(` call in a file that constructs one, on `new BinaryFormatter()`, on a receiver declared as `BinaryFormatter` or `IFormatter`, or on a receiver of unknown type (a receiver that the file declares only with other types, as a local, `var x = new X(...)`, a field, a property, or a parameter, such as `JsonSerializer serializer`, belongs to another serializer)")


def test_deserialize_is_bound_to_its_receiver():
    """RR-4 (narrowed, amendments after verify-A-realrepos), run: receivers declared with other types are not
    reported, `IFormatter`, a property, and a receiver of unknown type are. The "on any receiver" limitation sentence
    goes"""
    calls = _section(_config_section(11), "### Built-in dangerous calls")
    assert RECEIVER + ": each reported as `BinaryFormatter.Deserialize`" in \
        _line(calls, "- every construction of a `BinaryFormatter`")
    assert "on any receiver is reported" not in README and "call on any receiver in a file" not in CONFIG
    entry = _line(_unreleased("Added"), "- C# forbidden patterns:")
    assert ("except on a receiver the file declares only with other types, as `BinaryFormatter.Deserialize`") in entry
    code = ("using System.Runtime.Serialization.Formatters.Binary;\nnamespace App;\nclass C\n{\n"
            "    JsonSerializer serializer;\n    X Prop { get; }\n    BinaryFormatter Formatter { get; } = new();\n"
            "    void M(JsonSerializer p, Stream r)\n    {\n        var v = new X();\n"
            "        serializer.Deserialize(r);\n        Prop.Deserialize(r);\n        v.Deserialize(r);\n"
            "        p.Deserialize(r);\n        IFormatter i = Get();\n        i.Deserialize(r);\n"
            "        Formatter.Deserialize(r);\n        var u = Get();\n        u.Deserialize(r);\n    }\n}\n")
    found = [(v.line, v.message) for v in ForbiddenPatternChecker({"dangerous_calls": True}).check(code, "csharp")]
    assert [line for line, _ in found] == [7, 16, 17, 19]
    assert {message for _, message in found} == {"forbidden pattern 'BinaryFormatter.Deserialize': dangerous call"}


NAMED_ARGUMENTS = ("given as its first two arguments (`Process.Start(\"cmd.exe\", \"/c \" + command)`), through "
                   "`new ProcessStartInfo(<shell>, <arguments>)`, in either of them positionally or as the named "
                   "arguments `fileName:` and `arguments:` in any order, comments between the arguments included, or "
                   "through a "
                   "`ProcessStartInfo` whose object initializer")
PROPERTY_NEW = ("(`new BinaryFormatter()`, or `new()` after a variable, field, or property declared with the type, as in "
                "`BinaryFormatter Formatter { get; } = new();`)")
COMMAND_TEXT = ("- `new SqlCommand(<text>)`, `.CommandText = <text>`, and `.CommandText += <text>` (judged as "
                "`.CommandText = .CommandText + <text>`, so a variable alone after `+=` counts), where the text is a `+` "
                "concatenation or an interpolated string with holes (a string literal alone is safe, and an operand that "
                "is no string or character literal, `Environment.NewLine` and a `const` included, makes the "
                "concatenation count; `string.Format` and `string.Concat` are not read as text built from values)")


def test_config_dangerous_calls_give_the_decided_shapes():
    """C-2, C-4, C-5 (adopted as proposed, C-4 per the amendments after verify-C-robustness) and C-6 (as designed),
    run: the shapes tests/test_csharp_patterns.py and tests/test_csharp_patterns_kinds.py do not already run"""
    calls = _section(_config_section(11), "### Built-in dangerous calls")
    assert NAMED_ARGUMENTS in _line(calls, "- `Process.Start`")
    assert PROPERTY_NEW in _line(calls, "- every construction of a `BinaryFormatter`")
    assert COMMAND_TEXT in _line(calls, "- `new SqlCommand(<text>)`")
    row = _feature_row("Forbidden patterns")[1]
    assert "in `new SqlCommand(...)`, `.CommandText = ...`, or `.CommandText += ...`" in row
    entry = _line(_unreleased("Added"), "- C# forbidden patterns:")
    assert ("(`cmd`, `cmd.exe`, `sh`, `bash`, `/bin/sh`, or `/bin/bash` with `/c`, `/C`, or `-c`, given positionally or "
            "as named arguments, with or without comments between them; `pwsh` and `powershell` are not shells here)") in entry
    assert "every construction of a `BinaryFormatter` (a property initialised with `new()` included)" in entry
    assert "a `new SqlCommand(...)`, `.CommandText = ...`, or `.CommandText += ...` whose text" in entry
    checker = ForbiddenPatternChecker({"dangerous_calls": True})

    def names(body):
        code = ("using System.Diagnostics;\nusing Microsoft.Data.SqlClient;\nnamespace App;\nclass C\n{\n"
                "    void M(SqlCommand command, string x)\n    {\n        " + body + "\n    }\n}\n")
        return [v.message.split("'")[1] for v in checker.check(code, "csharp")]

    assert names('command.CommandText = "a" + Environment.NewLine;') == ["SqlCommand with concatenated text"]
    assert names('command.CommandText = string.Format("a{0}", x);') == []
    assert names('Process.Start("cmd.exe", /* note */ "/c " + x);') == ["Process.Start with a shell"]
