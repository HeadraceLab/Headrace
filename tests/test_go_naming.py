"""Go naming rules.

Go projects get their own defaults: file names in snake_case (foo_test.go and foo_linux.go are ordinary names), and
type, function (including method) and package-level constant names in MixedCaps, the Go spelling in which exported
names start with an uppercase letter and unexported names with a lowercase one. Test, benchmark, example and fuzz
functions in _test.go files follow the go test naming scheme (TestFoo_bar, ExampleT_M) and are not checked.
"""
import re
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.checkers.naming import STYLE_CHECKS, NamingChecker, NamingStyle
from headrace.config import ConfigManager

ROOT = Path(__file__).resolve().parents[1]
CONFIG = (ROOT / "CONFIG.md").read_text(encoding="utf-8")


# ---------- the MixedCaps style ----------

@pytest.mark.parametrize("name", ["ServeHTTP", "parseURL", "Base64Encode", "Über", "x", "ID"])
def test_mixed_caps_accepts(name):
    assert NamingStyle("MixedCaps").match(name)


@pytest.mark.parametrize("name", ["get_user", "Get_User", "MAX_RETRIES", "9lives", "kebab-case", ""])
def test_mixed_caps_rejects(name):
    assert not NamingStyle("MixedCaps").match(name)


def test_mixed_caps_is_a_style_name():
    assert "MixedCaps" in STYLE_CHECKS


def test_leading_underscores_are_stripped_before_the_comparison():
    checker = NamingChecker({}, "go")
    assert checker._style_ok(checker.function_pattern, "_x")
    assert not checker._style_ok(checker.function_pattern, "_x_y")


# ---------- defaults ----------

GO_DEFAULTS = {"files": "snake_case", "classes": "MixedCaps", "functions": "MixedCaps", "constants": "MixedCaps"}


def test_go_has_naming_rules():
    assert NamingChecker.has_rules("go")
    assert NamingChecker.default_naming("go") == GO_DEFAULTS


def test_go_project_configuration_uses_the_go_defaults(tmp_path):
    (tmp_path / "go.mod").write_text("module example.com/app\n", encoding="utf-8")
    manager = ConfigManager(tmp_path, language="go")
    assert manager.get_naming_config() == GO_DEFAULTS
    assert manager.generate_rules()["naming"] == GO_DEFAULTS


# ---------- what is reported ----------

SOURCE = '''package pkg

const MAX_RETRIES = 3

const (
	DefaultPort = 8080
	max_conns   = 10
)

type bad_type struct{}

type UserStore struct{}

func Bad_Func() {}

func (s *UserStore) get_user() {}

func (s *UserStore) GetUser() {}

func helper() {}

func init() {
	const local_value = 1
}
'''


def _report(checker, code, path):
    return [(v.message, v.severity, v.line, v.suggestion) for v in checker.check(code, path)]


def test_go_names_are_checked():
    assert _report(NamingChecker({}, "go"), SOURCE, "pkg/user_store.go") == [
        ("constant name 'MAX_RETRIES' does not follow the naming convention", "info", 3,
         "use MixedCaps naming for package-level constants"),
        ("constant name 'max_conns' does not follow the naming convention", "info", 7,
         "use MixedCaps naming for package-level constants"),
        ("type name 'bad_type' does not follow the naming convention", "warning", 10, "use MixedCaps naming"),
        ("function name 'Bad_Func' does not follow the naming convention", "warning", 14, "use MixedCaps naming"),
        ("function name 'get_user' does not follow the naming convention", "warning", 16, "use MixedCaps naming"),
    ]


def test_messages_say_type_name_and_never_class_name():
    messages = [v.message for v in NamingChecker({}, "go").check(SOURCE, "pkg/user_store.go")]
    assert any(m.startswith("type name ") for m in messages)
    assert not any("class name" in m for m in messages)
    assert {v.type for v in NamingChecker({}, "go").check(SOURCE, "pkg/user_store.go")} == {"naming"}


@pytest.mark.parametrize("path", ["pkg/user_store.go", "pkg/user_store_test.go", "pkg/file_linux.go",
                                  "pkg/api.pb.go", "pkg/_private.go", "pkg/0001_migration.go", "main.go"])
def test_go_file_names_in_snake_case_pass(path):
    assert NamingChecker({}, "go").check("package pkg\n", path) == []


def test_go_file_name_not_in_snake_case_is_reported():
    assert _report(NamingChecker({}, "go"), "package pkg\n", "pkg/Handler_V2.go") == [
        ("file name 'Handler_V2.go' does not follow the naming convention", "info", 0, "use snake_case naming")]


TEST_FUNCTIONS = '''package pkg

func TestFoo_bar(t *testing.T) {}
func BenchmarkX_y(b *testing.B) {}
func ExampleT_M() {}
func FuzzA_b(f *testing.F) {}
func (s *Suite) TestSuite_case() {}
func helper_func() {}
'''


def test_go_test_functions_are_exempt_in_test_files():
    messages = [v.message for v in NamingChecker({}, "go").check(TEST_FUNCTIONS, "pkg/foo_test.go")]
    assert messages == ["function name 'helper_func' does not follow the naming convention"]


def test_go_test_function_names_are_checked_outside_test_files():
    names = [re.search(r"'(.*)'", v.message).group(1)
             for v in NamingChecker({}, "go").check(TEST_FUNCTIONS, "pkg/foo.go")]
    assert names == ["TestFoo_bar", "BenchmarkX_y", "ExampleT_M", "FuzzA_b", "TestSuite_case", "helper_func"]


def test_comments_and_strings_are_not_names():
    code = 'package pkg\n\n// func Bad_Comment() {}\nvar s = "type bad_string struct{}"\nvar r = `\nconst BAD_RAW = 1\n`\n'
    assert NamingChecker({}, "go").check(code, "pkg/a.go") == []


# ---------- configuration ----------

def test_naming_ignore_applies_to_go_names():
    checker = NamingChecker({"ignore": ["Bad_*", "bad_type", "MAX_*", "max_*", "get_*", "Handler_*"]}, "go")
    assert checker.check(SOURCE, "pkg/Handler_V2.go") == []


def test_go_function_style_can_be_configured():
    checker = NamingChecker({"functions": "camelCase"}, "go")
    messages = [v.message for v in checker.check("package p\n\nfunc Exported() {}\nfunc exported() {}\n", "p/a.go")]
    assert messages == ["function name 'Exported' does not follow the naming convention"]
    suggestion = checker.check("package p\n\nfunc Exported() {}\n", "p/a.go")[0].suggestion
    assert suggestion == "use camelCase naming"


def test_go_item_set_to_null_is_not_checked():
    checker = NamingChecker({"constants": None, "classes": None}, "go")
    messages = [v.message for v in checker.check(SOURCE, "pkg/user_store.go")]
    assert not any(m.startswith(("constant name", "type name")) for m in messages)


# ---------- the skipped checks note ----------

def _project(tmp_path, files):
    root = tmp_path / "proj"
    root.mkdir()
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text(
        "layers:\n  - name: app\n    pattern: \"**\"\n    forbidden_dependencies: []\n", encoding="utf-8")
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def test_go_file_no_longer_lists_naming_as_skipped(tmp_path, fake_language):
    # The language no check covers is the .zig stand-in of tests/conftest.py since the C++ milestone
    root = _project(tmp_path, {"x.go": "package x\n\nfunc Bad_Name() {}\n", "src/lib.zig": "fn run() void {}\n"})
    go_result = Headrace(str(root), language="go").check_file("x.go")
    assert "naming (not checked for go)" not in go_result.skipped_checks
    assert [v.message for v in go_result.violations if v.type == "naming"] == [
        "function name 'Bad_Name' does not follow the naming convention"]
    zig_result = Headrace(str(root), language=fake_language).check_file("src/lib.zig")
    assert "naming (not checked for zig)" in zig_result.skipped_checks


# ---------- CONFIG.md section 3 ----------

def _section(text, heading):
    start = text.index(heading)
    end = text.find("\n## ", start + len(heading))
    return text[start:end if end != -1 else len(text)]


def _table_rows(block, header_start):
    lines = block[block.index(header_start):].splitlines()
    rows = []
    for line in lines[2:]:
        if not line.startswith("|"):
            break
        rows.append([cell.strip() for cell in line.strip("|").split("|")])
    return rows


def test_config_defaults_table_has_the_go_column():
    block = _section(CONFIG, "## 3. Naming (`naming`)")
    header = next(line for line in block.splitlines() if line.startswith("| Item |"))
    columns = [cell.strip() for cell in header.strip("|").split("|")]
    assert "Go projects" in columns
    go = columns.index("Go projects")
    rows = {row[0].strip("`"): row[go] for row in _table_rows(block, "| Item |")}
    for item, style in GO_DEFAULTS.items():
        assert rows[item].startswith(f"`{style}`"), (item, rows[item])


def test_config_style_table_has_mixed_caps():
    block = _section(CONFIG, "## 3. Naming (`naming`)")
    styles = {row[0].strip("`") for row in _table_rows(block, "| Style |")}
    assert styles == set(STYLE_CHECKS)


def test_config_says_naming_applies_to_go():
    block = _section(CONFIG, "## 3. Naming (`naming`)")
    assert "The naming check applies to Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, and R files." in block
    assert "`foo_test.go`" in block
