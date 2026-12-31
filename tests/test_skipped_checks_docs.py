"""The documents describe skipped_checks and the JS/TS function length check the way the code behaves.

- docs/API.md: the CheckResult field, the make_result and skipped_checks signatures, and the SizeChecker /
  tree-sitter entries used for JS/TS function length;
- GUIDE.md: the tool table and the MCP tool reference name skipped_checks, the command line prints "Skipped:", the
  size row of the feature table gives function length for JS/TS with the tree-sitter extra and the file size it
  covers (HEADRACE_TREE_SITTER_MAX_KB, default 256 KB, and how to raise it), and the skipped checks row quotes the
  install note;
- CONFIG.md: size.max_function_lines applies to JS/TS with the tree-sitter extra, omitting layers is listed in
  skipped_checks, and test_presence.patterns applies to Python and JS/TS source files;
- Go function length: the size row, the skipped checks row, and the CONFIG size table give Go with the tree-sitter
  extra, and docs/API.md and CONFIG.md quote the Go notes, which read as the JS/TS notes with the language changed;
- docs/API.md quotes the notes for languages other than Python and JS/TS, in the form "<check> (not checked for
  <language>)";
- the scan caches record the tree-sitter size limit: docs/API.md, the GUIDE caching section, and the changelog say so;
- docs/CHANGELOG.md: an Unreleased section above 0.1.0 records the change.
"""
import inspect
import re
from pathlib import Path


import _changelog
from headrace import Headrace
from headrace.checkers.size import SizeChecker
from headrace.core import GO_FUNCTION_LENGTH_SKIPS, JS_FUNCTION_LENGTH_SKIPS
from headrace import tree_sitter_parser

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
CONFIG = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
API = (ROOT / "docs" / "API.md").read_text(encoding="utf-8")
CHANGELOG = (ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")


def _section(text, heading):
    start = text.index(heading)
    level = len(heading) - len(heading.lstrip("#"))
    following = re.search(r"^#{1,%d} " % level, text[start + len(heading):], re.M)
    return text[start:start + len(heading) + (following.start() if following else len(text))]


def test_api_documents_the_check_result_field():
    block = _section(API, "### CheckResult")
    assert "skipped_checks: List[str] = field(default_factory=list)" in block


def test_api_documents_the_new_signatures():
    assert ("`make_result(file_path, violations, skipped_checks=None, match_baseline=True) -> "
            "CheckResult`") in API
    assert list(inspect.signature(Headrace.make_result).parameters) == [
        "self", "file_path", "violations", "skipped_checks", "match_baseline"]
    assert "`skipped_checks(file_path, code) -> List[str]`" in API
    assert list(inspect.signature(Headrace.skipped_checks).parameters) == ["self", "file_path", "code"]
    assert "size.check_function_lengths(" in API and hasattr(SizeChecker, "check_function_lengths")
    assert "declared_function_lengths(" in API and hasattr(tree_sitter_parser, "declared_function_lengths")


def _tool_row(name):
    tools = _section(README, "### Tool list")
    return next(line for line in tools.splitlines() if line.startswith(f"| `{name}` |"))


def test_readme_tool_list_names_skipped_checks():
    for name in ("check_new_code", "safe_write"):
        assert "`skipped_checks`" in _tool_row(name), name


def test_readme_overview_and_command_line_name_skipped_checks():
    overview_row = next(line for line in README.splitlines() if line.startswith("| Pre-write checks and safe write |"))
    assert "`skipped_checks`" in overview_row
    assert "`Skipped: " in README


def test_readme_size_row_gives_js_ts_go_java_and_kotlin_function_length():
    row = next(line for line in README.splitlines() if line.startswith("| Size limits |"))
    assert "function length (lines): Python and R, and JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, and C++ with the `tree-sitter` extra" in row
    assert "Go function length works the same way, for functions and methods from `func` to the closing brace" in row
    assert "methods per class: Python" in row


def test_readme_quotes_the_install_note():
    note = JS_FUNCTION_LENGTH_SKIPS[tree_sitter_parser.NOT_INSTALLED]
    assert ("install the tree-sitter extra: '/path/to/headrace[tree-sitter]' "
            "with pip install, pipx install --force or uv tool install") in note
    row = next(line for line in README.splitlines() if line.startswith("| Skipped checks |"))
    assert f'`{note}`' in row
    assert f'`{GO_FUNCTION_LENGTH_SKIPS[tree_sitter_parser.NOT_INSTALLED]}`' in row


def test_api_and_config_quote_the_function_length_notes():
    for reason in (tree_sitter_parser.NOT_INSTALLED, tree_sitter_parser.TOO_LARGE):
        quote = "`" if reason == tree_sitter_parser.NOT_INSTALLED else '"'   # the install hint in a code span (R13)
        for note in (JS_FUNCTION_LENGTH_SKIPS[reason], GO_FUNCTION_LENGTH_SKIPS[reason]):
            assert f"{quote}{note}{quote}" in API
            assert f"{quote}{note}{quote}" in CONFIG


def test_api_and_config_give_an_example_of_the_go_worker_notes():
    note = GO_FUNCTION_LENGTH_SKIPS[tree_sitter_parser.TIMED_OUT]
    assert f'"{note}"' in API
    assert f'"{note}"' in CONFIG


def test_readme_size_row_gives_the_file_size_tree_sitter_covers():
    row = next(line for line in README.splitlines() if line.startswith("| Size limits |"))
    assert ("with the `tree-sitter` extra, JS/TS function length covers files of up to `HEADRACE_TREE_SITTER_MAX_KB` "
            "(default 256 KB) after UTF-8 encoding") in row
    assert "larger files are listed in `skipped_checks`" in row
    assert "`HEADRACE_TREE_SITTER_MAX_KB=1024`" in row


def test_changelog_gives_the_file_size_tree_sitter_covers():
    unreleased = _changelog.section("internal 0.1.1")
    entry = next(line for line in unreleased.splitlines() if line.startswith("- JS/TS function length check:"))
    assert ("covers files of up to `HEADRACE_TREE_SITTER_MAX_KB` (default 256 KB) after UTF-8 encoding") in entry
    assert "`HEADRACE_TREE_SITTER_MAX_KB=1024`" in entry


def test_api_quotes_the_notes_for_other_languages(tmp_path, fake_language):
    # The notes come from the .zig stand-in of tests/conftest.py since the C++ milestone
    root = tmp_path / "proj"
    root.mkdir()
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text(
        "layers:\n  - name: app\n    pattern: \"**\"\n    forbidden_dependencies: []\n", encoding="utf-8")
    notes = Headrace(str(root), language=fake_language).skipped_checks("src/lib.zig", "fn run() void {}\n")
    assert notes == [f"{check} (not checked for zig)" for check in (
        "naming", "layer dependencies", "function length", "duplicate detection", "test file check")]
    block = _section(API, "### CheckResult")
    assert '`<check> (not checked for <language>)`' in block
    for note in notes:
        quoted = note.replace("(not checked for zig)", "(not checked for <language>)")
        assert f'`{quoted}`' in block, quoted


def test_config_says_test_patterns_apply_to_the_source_files_the_check_covers():
    block = _section(CONFIG, "## 6. Test-file check (`test_presence`)")
    assert "for every language" not in block
    assert ("`patterns` replaces the default test file names for Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, and R "
            "source files" in block)
    assert "test file check (not checked for <language>)" in block


def test_docs_say_the_scan_caches_record_the_tree_sitter_size_limit():
    api = next(line for line in API.splitlines() if "Entries written by `ProjectScanning` record" in line)
    assert "whether tree-sitter is used and, when it is, its size limit (`HEADRACE_TREE_SITTER_MAX_KB`)" in api
    caching = _section(README, "## Caching and scanning")
    assert "its size limit (`HEADRACE_TREE_SITTER_MAX_KB`)" in caching
    unreleased = _changelog.section("internal 0.1.1")
    assert "`HEADRACE_TREE_SITTER_MAX_KB`" in _section(unreleased, "### Fixed")


def test_config_size_table_gives_the_function_length_of_every_measured_language():
    block = _section(CONFIG, "## 4. Size limits (`size`)")
    by_family = "the file's language family's (Built-in limits by language below)"  # design A: each family's own
    assert f"| `max_file_lines` | {by_family} | Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, R (the file's lines) |" in block
    assert f"| `max_function_lines` | {by_family} | Python (Python's `ast`) and R (Headrace's own reader); JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, and C++ with the `tree-sitter` extra |" in block
    assert ("| `max_class_methods` | 30 for Python; not set for JS/TS, Java, Kotlin, PHP, C#, Swift and C++ (the check is off "
            "until set) | Python (Python's `ast`); JS/TS, Java, Kotlin, PHP, C#, Swift, and C++ with the `tree-sitter` extra, "
            "once set (test code left out) |") in block  # class-methods-check
    assert "`skipped_checks`" in block


def test_config_says_omitted_layers_are_listed():
    block = _section(CONFIG, "## 1. Rules file loading and fallback")
    assert "layer dependencies (no layers configured)" in block


def test_changelog_has_an_unreleased_section_above_0_1_0():
    assert _changelog.internal_versions()[-2:] == ["0.1.1", "0.1.0"]
    unreleased = _changelog.section("internal 0.1.1")
    assert "`skipped_checks`" in unreleased
    assert "max_function_lines" in unreleased


def test_the_install_note_gives_the_everyday_install_command():
    """The note leads to the same kind of install as the GUIDE's everyday one (pip install .), not an editable one;
    no document quotes the editable command as the note"""
    note = JS_FUNCTION_LENGTH_SKIPS[tree_sitter_parser.NOT_INSTALLED]
    assert "pip install -e" not in note
    stale = "from the source checkout: pip install -e '.[tree-sitter]'"
    for name, text in (("docs/GUIDE.md", README), ("CONFIG.md", CONFIG), ("docs/API.md", API), ("docs/CHANGELOG.md", CHANGELOG)):
        assert stale not in text, name
    unreleased = _changelog.section("internal 0.1.1")
    assert "with the install command for the source checkout, `pip install '.[tree-sitter]'`" in unreleased


# ---------- the languages the "other languages" sentence leaves out are the ones the code covers ----------

LANGUAGE_NAMES = {"Python": {"python"}, "JS/TS": {"javascript", "typescript"}, "Go": {"go"}, "Java": {"java"},
                  "Kotlin": {"kotlin"}, "Rust": {"rust"}, "PHP": {"php"}, "C#": {"csharp"},
                  "Swift": {"swift"}, "C++": {"cpp"}, "R": {"r"}}


def _languages_the_other_languages_sentence_leaves_out():
    block = _section(API, "### CheckResult")
    sentence = next(line for line in block.splitlines()
                    if line.startswith("- for a source file of a language other than "))
    listed = re.match(r"- for a source file of a language other than (.+?), one sentence each", sentence).group(1)
    names = [name.strip() for name in re.split(r",\s*(?:and\s+)?|\s+and\s+", listed) if name.strip()]
    values = set()
    for name in names:
        assert name in LANGUAGE_NAMES, f"unknown language name in docs/API.md: {name}"
        values |= LANGUAGE_NAMES[name]
    return values


def test_api_other_languages_sentence_lists_the_languages_the_checks_cover(tmp_path):
    """The sentence names exactly the languages for which _language_skips adds no "(not checked for ...)" note"""
    from headrace.languages import EXTENSION_MAP
    root = tmp_path / "proj"
    (root / ".headrace").mkdir(parents=True)
    (root / ".headrace" / "rules.yaml").write_text(
        "layers:\n  - name: app\n    pattern: \"**\"\n    forbidden_dependencies: []\n"
        "forbidden_patterns:\n  dangerous_calls: true\n", encoding="utf-8")
    checker = Headrace(str(root))._checker   # the CoreChecker that builds the notes
    covered = {language for language in EXTENSION_MAP
               if not [note for note in checker._language_skips(language, "src/a.x") if "(not checked for" in note]}
    assert covered == _languages_the_other_languages_sentence_leaves_out()


def test_api_function_lines_paragraph_keeps_the_worker_sentence_with_js_ts():
    """The sentence on files the worker process could not parse belongs to the JS/TS sentence that introduces the
    size limit; the Go sentence refers back to both"""
    paragraph = next(line for line in API.splitlines() if line.startswith("In `function_lines`, 0 means"))
    worker = paragraph.index("as do files the tree-sitter worker process could not parse within its limits")
    go = paragraph.index("For Go with the `tree-sitter` extra")
    assert worker < go
    assert "with the same size limit and the same handling of files the worker process could not parse" in paragraph
