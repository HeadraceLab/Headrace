"""Document guards of the first Rust review round (naming, test files, function length, forbidden patterns): the
documents state the rules the code now follows, and the code still follows them."""
import re
from pathlib import Path

from headrace.checkers.base import is_test_path
from headrace.checkers.naming import NamingChecker
from headrace.rule_ui import RuleUI

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
CONFIG = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
CHANGELOG = (ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")


def _section(text, heading):
    start = text.index(heading)
    level = len(heading) - len(heading.lstrip("#"))
    following = re.search(r"^#{1,%d} " % level, text[start + len(heading):], re.M)
    return text[start:start + len(heading) + (following.start() if following else len(text))]


def _line(text, start):
    found = [line for line in text.splitlines() if line.startswith(start)]
    assert len(found) == 1, (start, len(found))
    return found[0]


def test_config_naming_gives_the_module_allows_cfg_attr_and_the_unsafe_no_mangle():
    rules = _line(_section(CONFIG, "## 3. Naming (`naming`)"), "- Rust names are taken from the source")
    for phrase in ("on the `mod name;` declaration that leads to the module's file",
                   "`#[allow(non_snake_case, non_camel_case_types, non_upper_case_globals)] mod bindings;` covers "
                   "`bindings.rs`", "at the top of an ancestor module's file", "`#[cfg_attr(<condition>, ...)]`",
                   "is not taken as an allow", "`#[unsafe(no_mangle)]`"):
        assert phrase in rules, phrase
    assert [v.message for v in NamingChecker({}, "rust").check(
        '#[unsafe(no_mangle)]\npub extern "C" fn Exported() {}\n#[cfg_attr(test, allow(non_snake_case))]\n'
        'fn Conditional() {}\n', "src/a.rs")] == ["function name 'Conditional' does not follow the naming convention"]


def test_config_naming_exempts_the_crate_roots_of_cargo_targets():
    exempt = _line(_section(CONFIG, "## 3. Naming (`naming`)"), "- Exempt: files whose stem is")
    for phrase in ("the crate roots of cargo targets", "`src/bin`, `tests`, `examples`, or `benches`",
                   "`[[bin]]`, `[[example]]`, `[[test]]`, or `[[bench]]`", "`src/bad-mod.rs` is reported"):
        assert phrase in exempt, phrase
    checker = NamingChecker({}, "rust")
    assert checker.check("", "src/bin/my-tool.rs") == [] and len(checker.check("", "src/bad-mod.rs")) == 1


def test_changelog_naming_entry_gives_the_new_exemptions():
    entry = _line(CHANGELOG, "- Rust naming rules:")
    for phrase in ("the crate roots of cargo targets", "`[[bin]]`", "the `mod name;` declaration that leads to the file",
                   "`#[cfg_attr(...)]`", "`#[unsafe(no_mangle)]`"):
        assert phrase in entry, phrase


def test_function_length_documents_count_a_nested_fn_toward_its_function():
    containers = _line(_section(CONFIG, "## 4. Size limits (`size`)"), "- **Container and leaf functions**:")
    assert ("a named function inside a function body is measured on its own and counts toward the function that "
            "holds it, as a closure does") in containers
    sentence = ("a closure or a nested `fn` counts toward the function that holds it (a nested `fn` is also checked "
                "on its own)")
    assert sentence in _line(_section(README, "## What Headrace checks"), "- **Rust**:")
    assert sentence in _line(CHANGELOG, "- Rust function length:")


def test_test_file_documents_follow_the_rust_test_path_rule():
    block = _section(CONFIG, "## 6. Test-file check (`test_presence`)")
    assert "a `testdata` directory below `src` holds main code for Rust" in _line(
        block, "- **What counts as a test file**")
    assert not is_test_path("src/testdata/fix.rs") and is_test_path("testdata/fix.rs")
    assert "a module below `src/tests` is main code and tests no other file" in _line(block, "  - Rust: ")
    assert "a module below `src/tests` is main code and tests no other file" in _line(
        CHANGELOG, "- Rust test-file check:")


def test_readme_counts_the_four_target_directories():
    item = _line(_section(README, "## Known limitations"), "- **Rust recognition is approximate**:")
    assert "a `main.rs` one directory below any of these four directories" in item
    assert "these three" not in item


def test_patterns_documents_scope_the_let_binding_and_name_no_other_language():
    block = _section(CONFIG, "## 11. Forbidden patterns (`forbidden_patterns`)")
    shell = _line(block, "- a `Command::new` whose program is a shell")
    # Review round 2 (L8, L15): a later let counts in the binding's own block or in a block around the call
    assert ("within the block that holds the binding and before a later `let` of the same name in that block or in "
            "a block around the call (a `let` inside a nested block, a closure body, or a `match` arm that closed "
            "before the call shadows nothing there); a direct `.arg` or `.args` call on the name counts") in shell
    assert ("- `libc::system(...)`: the shell call of the `libc` crate, written out or brought in by a `use` "
            "declaration:") in block
    assert ("before a later `let` of the same name in that block or in a block around the call") in \
        _line(CHANGELOG, "- Rust forbidden patterns:")


def test_the_rust_template_names_the_rustc_lint_conventions(tmp_path):
    descriptions = {t["name"]: t["description"] for t in RuleUI(str(tmp_path)).get_templates()}
    assert descriptions["rust_standard"] == "Rust standard - follows the rustc lint conventions"
