"""CONFIG.md agrees with the code.

The 2026-10-30 review of the configuration document found statements that did not match the code (too broad, or
missing a condition); the document now says:
- the four built-in default layers are also used when the `layers` section is not a list;
- the enforcement rules, enabled, the pass threshold and the exempt files come only from the project's .headrace/; the
  enforcement section of a rules file given with `check --config`, HEADRACE_CONFIG or `Headrace(config_path=...)` has no
  effect;
- the file name rules judge forms such as `a.py.` and `a.py::$DATA` by the name with these removed, on every platform;
- target layers: modules in third-party packages named like a layer, imports whose top-level name matches a project
  directory, relative imports that resolve to no file, standard library names (Python);
- the dunder exemption covers Python function names and constant names; assignments in a module-level while count;
- the suggestions to split long functions are made file by file, and JS/TS function line counts depend on the
  tree-sitter size limit (default 256 KB);
- duplicates are looked up in the scan results (the Python and JS/TS files of every project, compared within one
  language family), and nested JS/TS functions take part;
- `*.test.*` and `*.spec.*` do not apply to .py files; the stem of the matching test file name is everything before
  the last extension;
- rules file errors: an empty file and sections whose value is null do not warn; an invalid value within a section
  (not only a wrong type) drops only that key;
- when the warning about a layer with no files is logged; in a list-valued pattern, each item is one pattern;
- the whole-file budget of 16 MB for import name estimates; "generated files can be exempted" does not appear in the
  suggestions for syntax, encoding and a few other kinds;
- enforcement.rules that is not a list counts as omitted; ignore_patterns set to null is the same as omitting it;
- the scope of the `migrations/*` example, character-set negation in patterns without /, and a `file` violation that
  is still recorded when an exempt file does not exist;
- only `check` has `--config`; without a rules file no rules file is generated (the scan cache is written as usual).
Some terms and wording were also unified (layer dependency check, Violation level, configuration keys in headings
written as code, etc.).

The items that were then listed as code problems, with the document describing the intended behavior (enforcement.json
with a BOM dropping allow_extensions, negated character sets crossing /, a pattern written as [] raising an internal
error, no warning when enforcement.rules is not a list, standard library names not recognized on 3.9), were fixed with
TDD on 2026-10-30 and are guarded by tests/test_code_fixes_config.py and tests/test_code_fixes_checkers*.py.

Program messages quoted in CONFIG.md (and in the assertions below) are quoted verbatim, as the program prints them.
"""
import logging

import pytest

from headrace import Headrace
from headrace.checkers.naming import NamingChecker
from headrace.config import ConfigManager

from _config_doc_accuracy import DOC, _read, _project


# ---------- Wording: (review item, wording that must no longer appear or None, wording that must appear) ----------

WORDING = [
    # File table: enforcement.json also holds the enforcement layer switch; "may write" unified to the "can write"
    # of the section 8 heading
    ("L01", "(`enforcement.rules`), exempt files",
     "the pass threshold and enforcement rules (`enforcement.rules`), the on/off switch for the enforcement layer "
     "(`enforcement.enabled`), exempt files (`enforcement.ignore_patterns`)"),
    ("L01", "that `safe_write` may write",
     "the on/off switch for the enforcement layer (`enforcement.enabled`), exempt files (`enforcement.ignore_patterns`), "
     "and additional extensions `safe_write` can write (`safe_write.allow_extensions`)"),
    ("L02", "MCP's `safe_write`",
     "the MCP tool `safe_write` cannot write any file under `.headrace/`, and the `enforcement_config` tool is read-only."),
    # Section 1: load order, generated files, error handling
    ("L03", "`--config` on the command line", "An explicitly specified rules file: the `--config` option of the `check` command"),
    ("L04", "no file is generated in the project", "no rules file is generated in the project"),
    ("L05", "and checks proceed as usual:",
     "and checks proceed as usual (an empty file and a section whose value is `null` are handled as shown without a warning). "
     "When the whole file cannot be loaded or falls back (the first eight rows, and every row below whose handling is "
     "a refusal), no file passes until a person repairs it"),
    ("L06", "or a value outside the allowed values",
     "| A key within a section that tightens has an invalid value (its fallback checks as much as a right value, or "
     "more: a `size.warn_file_lines` or `size.warn_function_lines` that is a positive integer not below its limit, a "
     "`size.max_score` that is no integer from 0 to 100, a `duplication.enabled`, `duplication.content.enabled`, "
     "`dependency_cycles.enabled`, `dependency_cycles.commits`, `scan.js_workspaces` or `scan.js_aliases` that is not "
     "true or false, or a `naming.ignore`, `naming.override_bases`, `duplication.ignore`, `duplication.content.ignore` "
     "or `forbidden_patterns.ignore_names` of the wrong type) | Only that key is discarded, and it reverts to its "
     "default value (a discarded soft threshold leaves none in effect); in a `naming.ignore`, `naming.override_bases`, "
     "or `duplication.ignore` list, only the items that are not strings are discarded, and the rest are kept |"),
    ("M02", "only when there is no rules file (or the whole file falls back)",
     "The four built-in default layers are used only when there is no rules file, when the whole file falls back, "
     "or when the `layers` section is not a list."),
    ("M03", "the `enforcement` section serves as the source",
     "The enforcement rules, `enabled`, the pass threshold, and the exempt files are read from `.headrace/enforcement.json`, "
     "or, when that file does not exist, from the `enforcement` section of the project's `.headrace/rules.yaml`; this also "
     "holds when another rules file is specified with the `--config` option of `check`, with `HEADRACE_CONFIG`, or with "
     "`Headrace(config_path=...)` (see section 8)."),
    ("L07", "When the rules come from a rules file and none of the scanned files belongs to a layer",
     "When the layers come from a rules file (the whole file does not fall back, and its `layers` section is a list) and "
     "none of the scanned files belongs to one of these layers (its `pattern` matches no scanned file, or every file it "
     "matches already belongs to an earlier layer), a warning is logged once per such layer (usually because the pattern "
     "or the layer order is wrong); no such warning is logged for the built-in default layers."),
    # Rework review: the warning sentence of section 8 and the section headings
    ("R398", "Allowed extensions are subject only to three restrictions",
     "Once an extension is allowed, only three restrictions still apply to files with that extension"),
    ("HDR", "## 8. Enforcement layer configuration (enforcement.json)",
     "## 8. Enforcement layer configuration (`enforcement.json`)"),
    # Section 2: layers
    ("M04", "no layer check is performed", "no layer dependency check is performed"),
    ("M04", "The layer check applies",
     "The layer dependency check applies to Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, and R files."),
    ("M04", "receive no layer check", "its imports receive no layer dependency check."),
    ("L08", "## 2. Layers (layers)", "## 2. Layers (`layers`)"),
    ("L08", "## 3. Naming (naming)", "## 3. Naming (`naming`)"),
    ("L08", "## 4. Size limits (size)", "## 4. Size limits (`size`)"),
    ("L08", "## 5. Duplicate detection (duplication)", "## 5. Duplicate detection (`duplication`)"),
    ("L08", "## 6. Test-file check (test_presence)", "## 6. Test-file check (`test_presence`)"),
    ("L09", "; a string can contain several patterns separated by commas |",
     "; a single string can contain several patterns separated by commas, and in a list each item is one pattern |"),
    ("L11", "derived and then matched: for Python, `a.b.c`",
     "derived and then matched: for relative imports (in Python, those starting with `.`; in JS/TS, `.`, `..`, and paths "
     "starting with `./` or `../`), the path is formed from the importing file's directory; for Python, `a.b.c`"),
    ("L12", "3. Imports whose top-level name",
     "3. In Python, imports whose top-level name belongs to the standard library are not resolved to project files."),
    ("M06", "a third-party package with the same name is not treated as a layer",
     "and neither is a module in a third-party package that shares a layer's name (for example, "
     "`thirdparty.repositories`); an import whose top-level name matches a directory or module at the project root or "
     "directly under `src/` is treated as the project's own code under the rules above."),
    # Section 3: naming
    ("L13", "Violation severity", "| Field | Checks | Violation level |"),
    ("M07", "- Dunder names (such as",
     "- In Python, dunder function names and constant names (such as `__init__` and `__all__`) are not checked."),
    ("L14", "`if`, `for`, `try`, and `with` blocks", "`if`, `for`, `while`, `try`, `with`, and `match` blocks also count"),
    ("H01", "On Windows, spellings that refer to the same file",
     "- Spellings that Windows treats as the same file (trailing dots and spaces, the `::$DATA` suffix) are judged by "
     "the file name with these removed."),
    # Section 4: function line counts in refactoring suggestions
    ("M08", "only the file whose path sorts first lexicographically is considered",
     "the suggestions to split long functions (`large_function`) are based on these line counts and made file by file, "
     "as the function length check reports them: the functions of each file are judged on their own, so every long "
     "function of a name is listed with its file, and a name a file defines more than once (methods and nested "
     "functions included) is listed once for each definition over the limit; they cover the Python, JS/TS, Go, Java, Kotlin, "
     "Rust, PHP, C#, Swift, C++, and R files, the languages of the function length check;"),
    ("M08", "match the recognition results",
     "for JS/TS with tree-sitter installed, in files of at most `HEADRACE_TREE_SITTER_MAX_KB` (default 256 KB) after UTF-8 "
     "encoding, only functions whose name and line number both match a function recognized by the regex-based rules "
     "have a line count"),
    # Sections 5 and 6: duplicates and test files
    ("M09", "(Python, or JS/TS).",
     "; the other files come from the scan results, which hold the Python and JS/TS files of every project (a project "
     "may hold both), the Go files of a Go project, the Java and Kotlin files of a Java or Kotlin project, the Rust "
     "files of a Rust project, the PHP files of a PHP project, the C# files of a C# project, and the Swift files of a "
     "Swift project, so a Python file is "
     "compared with the other Python files, a JS/TS file with the other JS/TS files, a Go file with the other Go files, "
     "a Java or Kotlin file with the other Java and Kotlin files, a Rust file with the other Rust files, a PHP file with "
     "the other PHP files, a C# file with the other C# files, and a Swift file with the other Swift "
     "files; the scan results hold the C++ files of a C++ project as well, and a C++ file is compared with the other "
     "C++ files."),
    ("M10", "`*.test.*`",
     "or a file named `test_*.py`, `*_test.py`, or `conftest.py`; a file whose extension is not `.py` also counts when "
     "it is named `*.test.<extension>` or `*.spec.<extension>` (for example, `Button.test.tsx`)."),
    ("M11", "a source file `<stem>.<extension>` corresponds to",
     "a source file `<stem>.<extension>` (here the stem is everything before the last extension, for JS/TS as well: "
     "the stem of `Button.stories.tsx` is `Button.stories`, and `Button.stories.test.tsx` is one of its test file names; "
     "this differs from the JS/TS stem in the file name rules of section 3) corresponds to"),
    ("L15", "**Where to look**", "- **Where the tool looks**: the same directory as the source file"),
    ("L16", "it is treated as \"no test\"",
     "- When the name of an expected test file exceeds the file system's length limit, that test file is treated as "
     "absent (reported as \"no test file named after this file was found (the check goes by file name)\", or, for a language whose code the check reads as well, with what it reads, as `docs/LANGUAGES.md` says);"),
    ("L16", '("no test")', ""),
    # Section 7: violation types and suggestions for parse failures
    # (since the S0 list, row 31: R's package findings are warnings, and the row says so)
    ("L17", "Violates the layer rules",
     "| `dependency` | Violates the layer dependency rules; in R, also a package the code uses that its sub-project "
     "does not declare, or `library()` in package code (section 2, \"Undeclared R packages\") | error; warning for "
     "those R package findings |"),
    ("M12", "Shares a name with a top-level function",
     "| `duplication` | Shares a name with a function in another file (for Python, module-level functions are compared; "
     "see section 5) | Set by `duplication.severity` |"),
    ("L18", "is at least the built-in budget of 1 MB (the reason is",
     "- Import names rejected outright because their worst-case estimated memory is at least a built-in budget "
     "(for a single name, the budget is 1 MB and the reason is"),
    # The quoted reason is the program message
    ("L18", "(the reason is \"code too complex",
     "; for the total over the whole file, the budget is 16 MB and the reason is \"code too complex: the names in the "
     "import statements are estimated, in the worst case, to take N MB of memory in total, not below the built-in budget "
     "of 16 MB\"):"),
    ("L19", "- Except for import names that are too long and unexpected exits",
     "- Except for syntax errors and encoding problems, import names that are too long, import name estimates not below "
     "the built-in budget, and unexpected exits of the parse thread, the suggestions for the cases above also state that "
     "generated files (large data tables, resource files, etc.) can be exempted with `enforcement.ignore_patterns` "
     "(section 8)."),
    ("L20", "the check itself fails (see below)", "- Parsing succeeds but the check itself fails (see the last paragraph of this section):"),
    # Section 8: enforcement layer configuration
    ("X12", "When there is no valid rule at all, the default rules are used:",
     # a rules that is not a list is a refusal (design K1, line A1; finding k1a1-5): no rule list falls back now
     "When `rules` is omitted, `null`, or an empty list, the default rules are used without a message:"),
    ("X13", "recheck; as well as", "and the post-write recheck, as well as `go_ahead` and the pass threshold"),
    ("L23", "are discarded; a value of any other type",
     "and empty items and list items that are not strings are discarded; `null` is the same as omitting it, and a value "
     "of any other type is ignored with a warning."),
    ("L22", "also matches file names in any directory, for example",
     "a pattern without `/` also matches file names in any directory (in such patterns, write character-set negation as "
     "`[!...]`), for example"),
    ("L21", "matches only `migrations` under the root directory",
     "for example, `migrations/*` matches only the files directly inside the `migrations` directory at the project root; "
     "for a `migrations` directory at any depth, write `**/migrations/*`, and to exempt the files in its subdirectories "
     "as well, write `**/migrations/**`."),
    ("L24", "path errors are still reported, and the write-scope",
     "Exemption skips only the quality checks: path errors are still reported, a `file` violation is still recorded "
     "when the file to be checked does not exist, is not a regular file, or cannot be read, and the write-scope "
     "restrictions of `safe_write` still apply."),
    ("M13", "\"No overwriting files with an execute bit\"",
     "only three restrictions still apply to files with that extension (hidden paths, execute bits, and protected locations; "
     "see \"Pre-write check and `safe_write`\" in docs/GUIDE.md); for example, after `.yml` is allowed"),
    ("L25", "`check --config` or `HEADRACE_CONFIG` is not",
     "The rules file specified by `check --config`, `HEADRACE_CONFIG`, or `Headrace(config_path=...)` in the Python API is "
     "not a source for these settings."),
    ("X15", "it alone is read",
     "if `.headrace/enforcement.json` exists, it is the only source used, even if it cannot be read or omits a field;"),
]


def _wording_ids():
    ids, seen = [], {}
    for item, _, _ in WORDING:
        seen[item] = seen.get(item, 0) + 1
        ids.append(item if seen[item] == 1 else f"{item}-{seen[item]}")
    return ids


@pytest.mark.parametrize("item, stale, fixed", WORDING, ids=_wording_ids())
def test_config_wording_matches_code(item, stale, fixed):
    text = _read()
    if stale:
        assert stale not in text, f"{item}: {DOC} still contains {stale!r}"
    if fixed:
        assert fixed in text, f"{item}: {DOC} is missing {fixed!r}"



# ---------- Behavior assertions added in the rework review ----------

def test_unrecognized_style_name_takes_the_default_with_a_warning(tmp_path, caplog):
    """L06 until AZL-21 kept a style name in naming that is not recognized, unchecked and silent; since brief cfg of
    2026-11-23 (item 8) it is warned about and the default applies, as for a value of the wrong type."""
    root = _project(tmp_path, {"pyproject.toml": "", ".headrace/rules.yaml": "naming:\n  functions: Snake_Case\n"})
    with caplog.at_level(logging.WARNING, logger="headrace"):
        manager = ConfigManager(root)
        naming = manager.config["naming"]
    # a style the check does not know is a refusal now (design K1, line A1): the default styles apply
    assert manager.loaded_from is None and naming["functions"] == "snake_case"
    assert any("(naming.functions at line 2 is 'Snake_Case'" in r.getMessage() for r in caplog.records)
    assert NamingChecker(naming, "python").check("def getUser():\n    return 1\n", "src/a.py")


def test_default_layers_from_non_list_layers_do_not_warn_about_unmatched_layers(tmp_path, caplog):
    """L07: when the layers section is not a list the four built-in layers are used, and they do not warn when no file
    belongs to them."""
    root = _project(tmp_path, {"pyproject.toml": "", "src/app.py": "x = 1\n", ".headrace/rules.yaml": "layers: views\n"})
    with caplog.at_level(logging.WARNING, logger="headrace"):
        Headrace(str(root)).check_file("src/app.py")
    assert not [r for r in caplog.records if "matches none of the scanned files" in r.getMessage()]
