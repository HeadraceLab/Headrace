"""Section 3 of CONFIG.md describes the C++ naming support the way the code behaves: the fields, the `|` form, the
defaults, the `init` inference, the exemptions, and the generated files (split out of tests/test_cpp_config_docs.py,
whose module docstring describes the whole guard)."""
from headrace import Headrace
from headrace.checkers.naming import NamingChecker, render_style
from headrace.config import ConfigManager
from headrace.cpp_symbols import CPP_ENTRY_POINTS
from _cpp_config_docs import _cells, _config_section, _names, _write
from test_cpp_config_docs import _line


# ---------- section 3: naming ----------

def test_the_naming_fields_name_the_cpp_kinds():
    block = _config_section(3)
    assert ("for C++, classes, structs, unions, enums, type aliases (`using X = ...;` and `typedef`), and concepts, "
            "nested ones included) | warning |") in _line(block, "| `classes` | Class names")
    assert ("for C++, free functions and methods: constructors, destructors, operators, and conversion operators are "
            "not checked) | warning |") in _line(block, "| `functions` | Function names")
    assert ("for C++, `constexpr` and `const` variables at namespace scope, `static` ones in a class, and "
            "enumerators) | info |") in _line(block, "| `constants` | Module-level")
    assert _cells(_line(block, "| `macros` |")) == [
        "`macros`", "For C++, the names of `#define` macros, object-like and function-like", "warning"]
    assert _cells(_line(block, "| `namespaces` |")) == [
        "`namespaces`", "For C++, each segment of each namespace path a file opens (`a::b` gives `a` and `b`), once "
                        "per file", "info"]
    found = [(v.line, v.message.split(" does not")[0], v.severity) for v in NamingChecker({}, "cpp").check(
        "class bad_t {};\nusing my_t = int;\nunion u_x {};\n#define bad_macro 1\n#define fnLike(x) x\n"
        "namespace BadNs { namespace good_ns {} }\nnamespace BadNs {}\nconstexpr int bad_Const = 1;\n", "src/a.cpp")]
    assert found == [(1, "class name 'bad_t'", "warning"), (2, "type name 'my_t'", "warning"),
                     (3, "class name 'u_x'", "warning"), (4, "macro name 'bad_macro'", "warning"),
                     (5, "macro name 'fnLike'", "warning"), (6, "namespace name 'BadNs'", "info"),
                     (8, "constant name 'bad_Const'", "info")]


def test_the_bar_form_and_its_rendering():
    block = _config_section(3)
    assert ("A value of three or more style names reads as a list with a final `or` "
            "(`kPascalCase|UPPER_SNAKE_CASE|PascalCase` as `kPascalCase, UPPER_SNAKE_CASE or PascalCase`), in every "
            "language. A member that is no style name constrains nothing: the other members still apply, messages "
            "name them alone, and `headrace rules check` warns about it (section 1). A value with no style name the "
            "check knows (`snakecase`, `\"|\"`) is a refusal, as any other invalid style value (section 1, \"Error "
            "handling\")") in block  # AZL-21 (brief cfg, item 8); a refusal since design K1, line A1
    assert render_style("camelCase|nostyle") == "camelCase"
    assert NamingChecker({"functions": "|"}, "cpp").check("void Bad_Name();\n", "src/a.cpp") == []
    assert "| `kPascalCase` | `kMaxRetryCount`, `kHTTPPort` (`k` followed by a PascalCase name) |" in block
    assert render_style("kPascalCase|UPPER_SNAKE_CASE|PascalCase") == "kPascalCase, UPPER_SNAKE_CASE or PascalCase"
    assert render_style("camelCase|snake_case") == "camelCase or snake_case"
    checker = NamingChecker({"functions": "camelCase|nostyle"}, "cpp")
    assert [v.message for v in checker.check("void goodName();\nvoid Bad_Name();\n", "src/a.cpp")] == [
        "function name 'Bad_Name' does not follow the naming convention"]
    python = NamingChecker({"functions": "camelCase|snake_case"}, "python").check("def Bad_X():\n    pass\n", "a.py")
    assert python[0].suggestion == "use camelCase or snake_case naming"


def test_the_cpp_defaults_are_stated(tmp_path):
    paragraph = _line(_config_section(3), "C++ projects have defaults of their own")
    assert paragraph == (
        "C++ projects have defaults of their own, which the `cpp_standard` rule template shows as well: `files` is "
        "not checked (`foo_bar.cc`, `FooBar.cpp`, and `foo-bar.cc` all occur), `classes` is `PascalCase`, "
        "`functions` is `camelCase|snake_case` (the Google and the STL styles), and `constants` is "
        "`kPascalCase|UPPER_SNAKE_CASE|PascalCase`; two more keys apply to C++ files, `macros`, whose default is "
        "`UPPER_SNAKE_CASE`, and `namespaces`, whose default is `snake_case`.")
    defaults = NamingChecker.LANGUAGE_DEFAULTS["cpp"]
    assert defaults == {"files": None, "classes": "PascalCase", "functions": "camelCase|snake_case",
                        "constants": "kPascalCase|UPPER_SNAKE_CASE|PascalCase", "macros": "UPPER_SNAKE_CASE",
                        "namespaces": "snake_case"}
    from headrace.rule_ui import RuleUI
    template = next(t for t in RuleUI.TEMPLATES if t.name == "cpp_standard")
    assert template.naming_language == "cpp"
    for key in ("macros", "namespaces"):
        assert NamingChecker.LANGUAGE_DEFAULTS["swift"].get(key) is None
    assert _names("void foo_bar();\nvoid fooBar();\nvoid FooBar();\n", "src/Foo-Bar.cc") == [
        (3, "function name 'FooBar'")]


INFERENCE_PHRASES = (
    "they count the names of the C++ files that are no test code, not vendored, and not generated "
    "(`functions`: the functions and methods, without the entry points, the functions with C linkage, "
    "the overrides, and the members defined outside their class; `classes`: every type;",
    "a name counting when it has a feature that tells the styles apart, an `_` or a capital letter "
    "after its first character (leading underscores left out), or when it is one word that starts "
    "with a capital letter, which counts for `PascalCase` (`Widget`; a lower-case word such as `run` "
    "counts for no style)",
    "and from at least five counted names they write the first candidate style that accepts at least "
    "80 % of them: "
    "`camelCase`, `snake_case`, or `PascalCase` for `functions`, `classes`, and `namespaces`, and "
    "`kPascalCase`, `UPPER_SNAKE_CASE`, `PascalCase`, or `snake_case` for `constants`.",
    "A key with fewer than five counted names, or whose names give no style 80 %, keeps its default, "
    "and a key the rules file sets keeps its value, also when that value is the default.",
    "so an inferred `constants: kPascalCase` reports the `UPPER_SNAKE_CASE` constants the default "
    "accepted (abseil-cpp's enumerators, for example); `constants: kPascalCase|UPPER_SNAKE_CASE` "
    "accepts both.")


def test_the_init_inference_is_stated_and_real(tmp_path):
    paragraph = _line(_config_section(3), "For a C++ project, `headrace init` and the MCP tool `generate_rules`")
    for phrase in INFERENCE_PHRASES:
        assert phrase in paragraph, phrase
    assert ConfigManager.INFERENCE_THRESHOLD == 0.8
    assert ConfigManager.CPP_INFERRED_STYLES == {
        "functions": ("camelCase", "snake_case", "PascalCase"), "classes": ("camelCase", "snake_case", "PascalCase"),
        "namespaces": ("camelCase", "snake_case", "PascalCase"),
        "constants": ("kPascalCase", "UPPER_SNAKE_CASE", "PascalCase", "snake_case")}
    code = ("namespace my_lib {\nvoid do_thing() {}\nvoid run_it() {}\nvoid save_all() {}\nvoid loadAll() {}\n"
            "void run() {}\nvoid load_one() {}\nconstexpr int kMax = 1;\nconstexpr int kMin = 2;\n"
            "constexpr int kMid = 3;\nconstexpr int kLow = 4;\nconstexpr int kTop = 5;\n}\n")
    root = _write(tmp_path / "a", {"CMakeLists.txt": "", "src/a.cpp": code,
                                   "tests/t_test.cpp": "void fooBar() {}\nvoid barBaz() {}\nvoid bazQux() {}\n",
                                   "third_party/v.cpp": "void aB() {}\nvoid bC() {}\nvoid cD() {}\nvoid dE() {}\n"})
    naming = ConfigManager(root, language="cpp").infer_naming()
    assert naming["functions"] == "snake_case" and naming["constants"] == "kPascalCase"
    assert naming["namespaces"] == "snake_case" and naming["macros"] == "UPPER_SNAKE_CASE"
    # 6 of 8 counted names (75 %): the default stays
    root = _write(tmp_path / "b", {"CMakeLists.txt": "", "src/a.cpp": "void do_a() {}\nvoid do_b() {}\n"
                                                                      "void do_c() {}\nvoid doD() {}\nvoid do_e() {}\n"
                                                                      "void do_f() {}\nvoid do_g() {}\nvoid doH() {}\n"})
    assert ConfigManager(root, language="cpp").infer_naming()["functions"] == "camelCase|snake_case"
    # Four counted names, all snake_case: fewer than five, the default stays
    root = _write(tmp_path / "c", {"CMakeLists.txt": "", "src/a.cpp": "void do_a() {}\nvoid do_b() {}\n"
                                                                      "void do_c() {}\nvoid do_d() {}\n"})
    assert ConfigManager(root, language="cpp").infer_naming()["functions"] == "camelCase|snake_case"
    # A capitalized one-word name counts for PascalCase: Catch and Detail outweigh mpl_
    root = _write(tmp_path / "d", {"CMakeLists.txt": "", "src/a.cpp": "namespace Catch { namespace Detail {} }\n"
                                   "namespace Catch { namespace mpl_ {} }\nnamespace Catch { namespace Detail {} }\n"})
    assert ConfigManager(root, language="cpp").infer_naming()["namespaces"] == "PascalCase"
    # The rules file's key keeps its value also when it equals the default
    _write(tmp_path / "b", {".headrace/rules.yaml": "naming:\n  namespaces: snake_case\n"})
    _write(tmp_path / "b", {"src/n.cpp": "namespace Catch { namespace Detail {} }\nnamespace Catch { namespace Detail {} }\n"
                                         "namespace Catch {}\n"})
    assert ConfigManager(tmp_path / "b", language="cpp").infer_naming()["namespaces"] == "snake_case"
    # A style the rules file sets wins over the inferred one
    _write(tmp_path / "a", {".headrace/rules.yaml": "naming:\n  functions: camelCase\n"})
    assert ConfigManager(tmp_path / "a", language="cpp").infer_naming()["functions"] == "camelCase"


def test_the_cpp_naming_bullet_is_real():
    bullet = _line(_config_section(3), "- C++ names are taken from the source")
    for phrase in ("and a type alias (`using X = ...;` or `typedef`) or a concept as `type name '...'`",
                   "Constructors, destructors, operators, and conversion operators bear no name of their own and are "
                   "not checked, and neither are a member defined outside its class "
                   "(`void Widget::Draw() { ... }`, `const int Widget::kSize;`), whose name the declaration in the "
                   "class carries and is checked by, and the names reserved to the implementation (starting with "
                   "`__`, or with `_` and a capital letter). An anonymous namespace has no name to check; the "
                   "functions, types, and constants inside it are checked as any others, since the style rules do not "
                   "depend on linkage.",
                   "the entry points `main`, `wmain`, `WinMain`, `wWinMain`, and `DllMain`; functions with C linkage "
                   "(`extern \"C\"`), which carry a native name; a method marked `override` or `final`, whose name its "
                   "base class dictates (the base's own declaration is checked, and `virtual` alone exempts nothing)",
                   "the GoogleTest methods `SetUp`, `TearDown`, `SetUpTestSuite`, `TearDownTestSuite`, and "
                   "`TestBody`; the methods under a Qt `signals:` or `slots:` label (`public slots:` included)",
                   "In test code, the functions are exempt, and the type, constant, macro, and namespace names are "
                   "checked as those of main code are. Vendored files (section 2) take no part.",
                   "each with no list of checks or with a parenthesized list one of whose entries matches "
                   "`readability-identifier-naming` as an fnmatch pattern (the name itself, `readability-*`, or `*`); "
                   "a list of other checks (`NOLINT(runtime/int)`) exempts nothing, and `.clang-tidy` is not read.",
                   "for example the Win32 type names with `ignore: [\"DWORD\", \"HANDLE\"]`, and a project in the style "
                   "of the standard library sets `naming.functions: snake_case` and `naming.classes: snake_case`."):
        assert phrase in bullet, phrase
    assert set(CPP_ENTRY_POINTS) == {"main", "wmain", "WinMain", "wWinMain", "DllMain"}
    assert _names("struct Widget { void Bad_Draw(); static const int bad_K; Widget(); ~Widget(); "
                  "bool operator==(const Widget&) const; operator bool() const; };\n"
                  "void Widget::Bad_Draw() {}\nconst int Widget::bad_K = 1;\nnamespace { void ok_fn(); }\n"
                  "namespace { struct anon_Type {}; }\n"
                  "void __Res(); void _Res();\n") == [(1, "function name 'Bad_Draw'"), (1, "constant name 'bad_K'"),
                                                       (5, "class name 'anon_Type'")]
    assert _names("struct B : A { void Bad_X() override; void Bad_Y() final {} virtual void Bad_Z(); };\n"
                  "extern \"C\" void Bad_C();\nint WinMain() { return 0; }\nint DllMain() { return 0; }\n"
                  "struct T : ::testing::Test { void SetUp() override; void TestBody(); void SetUpTestSuite(); };\n"
                  "class Q { public slots: void Bad_Slot(); signals: void Bad_Sig(); };\n") == [
        (1, "function name 'Bad_Z'")]
    # Test code: the functions are exempt, the other names are checked
    assert _names("TEST(A, B) {}\nvoid Bad_F();\nclass bad_c {};\n") == [(3, "class name 'bad_c'")]
    assert _names("#include <gtest/gtest.h>\nvoid Bad_F();\n#define bad_m 1\n") == [(3, "macro name 'bad_m'")]
    assert _names("void Bad_F();\n", "tests/helpers.cc") == []
    assert _names("void Bad_F();\nclass bad_c {};\n", "third_party/x/a.cpp") == []
    # NOLINT forms
    assert _names("void Bad_A(); // NOLINT\n// NOLINTNEXTLINE(readability-*)\n\nvoid Bad_B();\n"
                  "// NOLINTBEGIN(*)\nvoid Bad_C();\n// NOLINTEND(*)\nvoid Bad_D(); // NOLINT(runtime/int)\n"
                  "void Bad_E(); /* NOLINT(readability-identifier-naming) */\n// NOLINTBEGIN\nvoid Bad_F();\n") == [
        (8, "function name 'Bad_D'")]
    assert _names("DWORD f();\ntypedef unsigned long DWORD;\ntypedef void* HANDLE;\nstruct my_type {};\n"
                  "void my_func();\n", config={"ignore": ["DWORD", "HANDLE"], "classes": "snake_case",
                                                "functions": "snake_case"}) == []


GENERATED_CPP = (
    "A C++ file is generated when its name ends in `.pb.h`, `.pb.cc`, `.grpc.pb.h`, `.grpc.pb.cc`, `.generated.h`, "
    "`.generated.cpp`, `.ragel.cc`, `.ragel.cpp`, `.ragel.h`, `.tab.cc`, `.tab.h`, or `.tab.hh`, or when it is named "
    "`lex.yy.cc` or `qrc_*.cpp` (in any case: the output of protoc and its gRPC plugin, Ragel, Bison, Flex, and Qt's "
    "resource compiler); when it is a `moc_*.cpp` file whose first 20 lines hold `Meta Object Compiler` (the line "
    "Qt's moc writes) or a `ui_*.h` file whose first 20 lines hold `Form generated from reading UI file` (the line "
    "uic writes), so a hand-written `ui_button.h` stays checked; when it is an amalgamation (a file below a root "
    "`single_include/`, or one named `*_amalgamated.*`, `*-all.cc`, `*-all.cpp`, `*-all.h`, or `*-all.hpp`, which "
    "is vendored as well, section 2); or when a comment within its first 20 lines marks it: `DO NOT EDIT`, "
    "`@generated`, `auto-generated`, `autogenerated`, or `automatically generated` in any case within the first 5 "
    "lines, or in capitals (`AUTO GENERATED` included) within the 20; `Generated by` or `generated by` at the start "
    "of the comment's text; `This file was generated`, `All changes made in this file will be lost`, or "
    "`Meta Object Compiler` anywhere in the comment; or `protoc`, `flex`, or `bison` on a comment line that also "
    "holds `generated` or `Generated`. Text in strings is no marker. Such a file is handled as a generated Swift "
    "file is: the naming check, the file length and function length checks (section 4), and the test-file check "
    "(section 6) do not run for it, and `skipped_checks` lists \"naming (generated file)\", \"file length "
    "(generated file)\", \"function length (generated file)\", and \"test file check (generated file)\"; layer "
    "dependencies and forbidden patterns still run, and a generated C++ file takes no part in duplicate detection "
    "(section 5).")


def test_config_describes_generated_cpp_files(tmp_path):
    """Addendum 8 item 6 and docs finding 2: the "Generated C++ files" subsection the README, API.md and the
    CHANGELOG point to, each rule run"""
    from headrace.cpp_symbols import is_generated_cpp
    from headrace.core import GENERATED_FILE_SKIPS
    section = _config_section(3)
    start = section.index("### Generated C++ files\n")
    assert section.index("### Generated Swift files\n") < start < section.index("### Minified JavaScript files\n")
    assert section[start:].split("\n\n")[1] == GENERATED_CPP
    code = "int f() { return 1; }\n"
    for name in ("a.pb.h", "a.pb.cc", "a.grpc.pb.h", "a.grpc.pb.cc", "a.generated.h", "a.generated.cpp", "a.ragel.cc",
                 "a.ragel.cpp", "a.ragel.h", "a.tab.cc", "a.tab.h", "a.tab.hh", "lex.yy.cc", "qrc_res.cpp",
                 "A.PB.CC", "LEX.YY.CC", "QRC_Res.CPP"):
        assert is_generated_cpp(code, f"src/{name}"), name
    assert not is_generated_cpp(code, "src/moc_w.cpp") and not is_generated_cpp(code, "src/ui_button.h")
    assert is_generated_cpp("/* Created by: The Qt Meta Object Compiler version 68 */\n" + code, "src/moc_w.cpp")
    assert is_generated_cpp("/* Form generated from reading UI file 'w.ui' */\n" + code, "src/ui_w.h")
    for path in ("single_include/nlohmann/json.hpp", "src/catch_amalgamated.cpp", "src/gtest-all.cc"):
        assert is_generated_cpp(code, path), path
    filler = "// x\n" * 6
    assert is_generated_cpp("// do not edit\n" + code) and not is_generated_cpp(filler + "// do not edit\n" + code)
    assert is_generated_cpp(filler + "// DO NOT EDIT\n" + code) and is_generated_cpp(filler + "// AUTO GENERATED\n")
    assert not is_generated_cpp("// x\n" * 20 + "// DO NOT EDIT\n" + code)
    assert is_generated_cpp(filler + "// Generated by tool 1.0\n") and not is_generated_cpp(
        filler + "// This was Generated by hand\n")
    for marker in ("This file was generated", "All changes made in this file will be lost", "Meta Object Compiler"):
        assert is_generated_cpp(filler + f"// note: {marker} here\n" + code, "src/plain.cpp"), marker
    assert is_generated_cpp(filler + "// generated by the protoc compiler\n") and is_generated_cpp(
        filler + "// flex: Generated scanner\n")
    assert not is_generated_cpp(filler + "// protoc is a tool\n") and not is_generated_cpp(
        'const char* s = "DO NOT EDIT";\n' + code)
    root = _write(tmp_path, {"CMakeLists.txt": "", "src/a.pb.cc": "void Bad_Name() {}\n" + code,
                             "src/b.cc": "void Bad_Name() {}\n" + code, ".headrace/rules.yaml": ""})
    guard = Headrace(str(root))
    result = guard.check_file("src/a.pb.cc")
    assert all(skip in result.skipped_checks for skip in GENERATED_FILE_SKIPS)
    assert [v for v in result.violations if v.type in ("naming", "duplication", "test_presence")] == []
    assert [v.type for v in guard.check_file("src/b.cc").violations if v.type == "duplication"] == []
