"""The check of methods per class for the seven languages beyond Python (queue row AZ13-4; the design of 2026-12-04,
stream C; the designer's answer 13 of 2026-12-03, entry 4, and his answers of 2026-12-05, entries 1 and 2): R1 (every
function declared directly in a class-like type's body, each declaration on its own), off by default (switched on by a
value of size.max_class_methods written for the file, shared, in a family's rules or in an entry of the per-path
level), test code left out, generated files skipped, a named skip without the tree-sitter extra; one function makes it
for every check (core_class_methods), so check, check_bytes and check_new_code say one thing, and skipped_checks with them.
Python is unchanged (its test files keep their findings: the conformance entry of the difference)."""
import pytest

from _size_limits import CLASS, limit as size_limit, over
from headrace import Headrace, tree_sitter_parser
from headrace.skip_notes import FUNCTION_LENGTH_SKIPS

from class_methods_fixtures import LANGUAGES, SEVEN

HAS_TREE_SITTER = tree_sitter_parser.get_tree_sitter_parser().is_available()
needs_tree_sitter = pytest.mark.skipif(not HAS_TREE_SITTER, reason="the class records come from the tree-sitter tree")

OFF_NOTE = "methods per class: off by default for this language (set size.max_class_methods)"
TEST_NOTE = "methods per class (test code)"
GENERATED_NOTE = "methods per class (generated file)"
NOT_MADE_SEVEN = "unused imports: not made for this language"
NOT_MADE_BOTH = "methods per class and unused imports: not made for this language"


def _project(tmp_path, rules: str = "", files=None, family_files=None):
    """A project of every language of the seven, Go and Python, with the rules (YAML text after the language key)"""
    (tmp_path / ".headrace").mkdir(parents=True, exist_ok=True)
    (tmp_path / ".headrace" / "rules.yaml").write_text(LANGUAGES + rules, encoding="utf-8")
    for family, text in (family_files or {}).items():
        (tmp_path / ".headrace" / f"rules.{family}.yaml").write_text(text, encoding="utf-8")
    for rel, text in (files or {}).items():
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return Headrace(str(tmp_path))


def _classes(result):
    return [v.message for v in result.violations if v.type == "size" and "method" in v.message]


def _class_notes(result):
    return [str(note) for note in result.skipped_checks
            if str(note).startswith("methods per class") and "not made for" not in str(note)]


def _path(language, stem="big"):
    return f"src/{stem}{SEVEN[language][1]}"


def test_the_languages_of_the_class_walk_are_those_whose_grammars_it_reads():
    """language_checks.CLASS_WALK_LANGUAGES (the foundation layer, which may not import the scan layer) states the
    languages whose grammars have a table of the class walk (ts_languages.CLASS_RULES)"""
    from headrace.language_checks import CLASS_WALK_LANGUAGES
    from headrace.language_table import ROW
    from headrace.ts_languages import CLASS_RULES
    assert {grammar for name in CLASS_WALK_LANGUAGES for grammar in ROW[name].grammars} == set(CLASS_RULES)


# ---------- Off by default (entry 4: "Off for the seven languages") ----------

@pytest.mark.parametrize("language", sorted(SEVEN))
def test_off_by_default_no_finding_and_the_note_names_the_key(tmp_path, language):
    guard = _project(tmp_path, files={_path(language): SEVEN[language][2](25)})
    result = guard.check_file(_path(language))
    assert _classes(result) == []
    assert _class_notes(result) == [OFF_NOTE]
    assert NOT_MADE_SEVEN in result.skipped_checks and NOT_MADE_BOTH not in result.skipped_checks
    assert result.thresholds["max_class_methods"] is None  # O2: null while the check is off


def test_go_keeps_both_checks_in_its_not_made_note(tmp_path):
    guard = _project(tmp_path, "size:\n  max_class_methods: 2\n", files={"src/a.go": "package a\n\ntype T struct{}\n"})
    result = guard.check_file("src/a.go")
    assert NOT_MADE_BOTH in result.skipped_checks and _class_notes(result) == []


# ---------- Switched on by a written value (S1, L10) ----------

@needs_tree_sitter
@pytest.mark.parametrize("language", sorted(SEVEN))
def test_a_shared_limit_switches_the_check_on(tmp_path, language):
    guard = _project(tmp_path, "size:\n  max_class_methods: 20\n",
                     files={_path(language): SEVEN[language][2](23), _path(language, "small"): SEVEN[language][2](20)})
    big = guard.check_file(_path(language))
    assert _classes(big) == ["class 'Big' exceeds 20 methods (23 methods)"]  # above the range (22): a warning
    finding = [v for v in big.violations if "method" in v.message][0]
    assert finding.suggestion == ("look at whether the class holds more than one responsibility; if it is one unit, "
                                  "say so in overrides with a reason")
    assert _class_notes(big) == [] and big.thresholds["max_class_methods"] == 20
    assert _classes(guard.check_file(_path(language, "small"))) == []
    assert finding.severity == "warning" and finding.rule_source == ".headrace/rules.yaml"


@needs_tree_sitter
@pytest.mark.parametrize("language", sorted(SEVEN))
def test_a_family_file_switches_the_check_on_for_its_family_only(tmp_path, language):
    family = SEVEN[language][0]
    other = "cpp" if family != "cpp" else "typescript"
    guard = _project(tmp_path, family_files={family: "size:\n  max_class_methods: 10\n"},
                     files={_path(language): SEVEN[language][2](11), _path(other): SEVEN[other][2](30)})
    assert _classes(guard.check_file(_path(language))) == ["class 'Big' exceeds 10 methods (11 methods)"]
    assert _classes(guard.check_file(_path(other))) == [] and _class_notes(guard.check_file(_path(other))) == [OFF_NOTE]


@needs_tree_sitter
def test_a_languages_entry_and_an_overrides_entry_switch_it_on_where_they_reach(tmp_path):
    rules = ("languages:\n  jvm:\n    size:\n      max_class_methods: 5\n"
             "overrides:\n  - pattern: 'lib/**'\n    reason: one unit each\n    max_class_methods: 3\n")
    guard = _project(tmp_path, rules, files={"src/A.java": SEVEN["java"][2](6), "lib/b.ts": SEVEN["typescript"][2](4),
                                             "src/c.ts": SEVEN["typescript"][2](40)})
    assert _classes(guard.check_file("src/A.java")) == ["class 'Big' exceeds 5 methods (6 methods)"]
    assert _classes(guard.check_file("lib/b.ts")) == ["class 'Big' exceeds 3 methods (4 methods); set by overrides "
                                                      "'lib/**'"]
    assert _classes(guard.check_file("src/c.ts")) == []


@needs_tree_sitter
@pytest.mark.parametrize("value", ["0", "'x'", "null", "-5", "30.0", "[30]", "true"])
def test_a_wrong_value_refuses_the_file_and_no_limit_of_it_is_used(tmp_path, value):
    """A wrong value of the key refuses the rules file (design K1, line A1): every file fails with the rules_file
    finding, and no value of the refused file is in use (the designer's letter 11 (b) of 2026-12-22: a file that
    cannot be loaded is in force nowhere), so the check of TypeScript is off as built in, as with a file that cannot
    be parsed. Before line A1, S5 ran it at Python's built-in limit (his reading 3 of 2026-12-05, which was written of
    a wrong value in a file that is read, not of a refused file)"""
    count = over("python", CLASS)
    guard = _project(tmp_path, f"size:\n  max_class_methods: {value}\n",
                     files={"src/big.ts": SEVEN["typescript"][2](count)})
    result = guard.check_file("src/big.ts")
    assert _classes(result) == [] and [v.type for v in result.violations].count("rules_file") == 1


@needs_tree_sitter
def test_the_presets_limits_switch_it_on(tmp_path):
    """His reading 3 of 2026-12-05: "The presets keep the shared key, relaxed included" (strict 15, relaxed 50)"""
    for limit in (15, 50):
        guard = _project(tmp_path / str(limit), f"size:\n  max_class_methods: {limit}\n",
                         files={"src/big.swift": SEVEN["swift"][2](limit + 1)})
        assert _classes(guard.check_file("src/big.swift")) == [
            f"class 'Big' exceeds {limit} methods ({limit + 1} methods)"]


# ---------- Each declaration on its own; the keyword (L5) ----------

@needs_tree_sitter
@pytest.mark.parametrize("language, keyword, text", [
    ("swift", "extension", SEVEN["swift"][2](21, "extension", "Foo")),
    ("php", "trait", SEVEN["php"][2](21, "trait", "T")),
    ("java", "interface", "interface I {\n" + "\n".join(f"    default void m{i}() {{}}" for i in range(21)) + "\n}\n"),
    ("cpp", "struct", SEVEN["cpp"][2](21, "struct", "S")),
])
def test_the_finding_names_the_declarations_keyword(tmp_path, language, keyword, text):
    guard = _project(tmp_path, "size:\n  max_class_methods: 20\n", files={_path(language): text})
    [message] = _classes(guard.check_file(_path(language)))
    assert message.startswith(f"{keyword} '") and message.endswith("exceeds 20 methods (21 methods)")


@needs_tree_sitter
def test_an_anonymous_class_is_named_by_its_keyword(tmp_path):
    text = "export const C = class {\n" + "\n".join(f"  m{i}() {{}}" for i in range(21)) + "\n};\n"
    guard = _project(tmp_path, "size:\n  max_class_methods: 20\n", files={"src/a.ts": text})
    assert _classes(guard.check_file("src/a.ts")) == ["anonymous class exceeds 20 methods (21 methods)"]


@needs_tree_sitter
def test_a_type_and_its_extension_count_each_on_their_own(tmp_path):
    text = SEVEN["swift"][2](15, "class", "Foo") + SEVEN["swift"][2](15, "extension", "Foo").replace("m", "n")
    guard = _project(tmp_path, "size:\n  max_class_methods: 20\n", files={"src/foo.swift": text})
    assert _classes(guard.check_file("src/foo.swift")) == []


@needs_tree_sitter
def test_an_interface_of_typescript_and_a_protocol_are_not_counted(tmp_path):
    interface = "export interface I {\n" + "\n".join(f"  m{i}(): void;" for i in range(30)) + "\n}\n"
    protocol = "protocol P {\n" + "\n".join(f"    func m{i}()" for i in range(30)) + "\n}\n"
    guard = _project(tmp_path, "size:\n  max_class_methods: 20\n", files={"src/i.ts": interface, "src/p.swift": protocol,
                                                                         "src/d.d.ts": "declare " + SEVEN["typescript"][2](30)[7:]})
    for rel in ("src/i.ts", "src/p.swift", "src/d.d.ts"):
        result = guard.check_file(rel)
        assert _classes(result) == [] and _class_notes(result) == [], rel


# ---------- Test code left out (entry 4), Python unchanged (rule 1) ----------

@needs_tree_sitter
@pytest.mark.parametrize("language, rel", [
    ("typescript", "src/big.test.ts"), ("java", "src/test/java/BigTest.java"), ("kotlin", "src/test/kotlin/BigTest.kt"),
    ("csharp", "tests/BigTests.cs"), ("swift", "Tests/BigTests.swift"), ("php", "tests/BigTest.php"),
    ("cpp", "test/big_test.hpp")])
def test_test_code_is_left_out_and_says_so(tmp_path, language, rel):
    guard = _project(tmp_path, "size:\n  max_class_methods: 20\n", files={rel: SEVEN[language][2](30)})
    result = guard.check_file(rel)
    assert _classes(result) == [] and _class_notes(result) == [TEST_NOTE]


def test_python_keeps_reading_its_test_files(tmp_path):
    """The conformance entry: Python counts the classes of test files; the seven do not"""
    count = over("python", CLASS)  # past the range of Python's class limit (design A)
    body = "class Big:\n" + "".join(f"    def m{i}(self):\n        pass\n" for i in range(count))
    guard = _project(tmp_path, files={"tests/test_big.py": body, "src/big.pyi": body})
    for rel in ("tests/test_big.py", "src/big.pyi"):
        assert _classes(guard.check_file(rel)) == [
            f"class 'Big' exceeds {size_limit('python', CLASS)} methods ({count} methods)"], rel


# ---------- Generated files (entry 4: "skipped, as the other checks skip them") ----------

def test_a_generated_file_is_skipped_with_its_note_where_the_check_is_on(tmp_path):
    guard = _project(tmp_path, "size:\n  max_class_methods: 20\n", files={"src/Big.g.cs": SEVEN["csharp"][2](30)})
    result = guard.check_file("src/Big.g.cs")
    assert _classes(result) == [] and _class_notes(result) == [GENERATED_NOTE]
    off = _project(tmp_path / "off", files={"src/Big.g.cs": SEVEN["csharp"][2](30)}).check_file("src/Big.g.cs")
    assert _class_notes(off) == [OFF_NOTE]


# ---------- Without the extra: a named skip (his answer A of 2026-12-05, entry 1) ----------

class _NoTreeSitter:
    def is_available(self):
        return False

    def get_supported_languages(self):
        return []

    def supports_file(self, file_path):
        return False


@pytest.mark.parametrize("language", sorted(SEVEN))
def test_without_the_extra_the_check_is_a_named_skip(tmp_path, monkeypatch, language):
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", _NoTreeSitter())
    guard = _project(tmp_path, "size:\n  max_class_methods: 20\n", files={_path(language): SEVEN[language][2](30)})
    result = guard.check_file(_path(language))
    label = SEVEN[language][3]
    expected = FUNCTION_LENGTH_SKIPS[label][tree_sitter_parser.NOT_INSTALLED].replace(
        "function length for ", "methods per class for ", 1)
    assert _classes(result) == [] and _class_notes(result) == [expected]
    from headrace.skip_notes import Unmeasured
    assert isinstance([n for n in result.skipped_checks if str(n) == expected][0], Unmeasured)


# ---------- One function for every road (T-roads) ----------

@pytest.mark.parametrize("rules, count", [("", 30), ("size:\n  max_class_methods: 20\n", 30)])
@pytest.mark.parametrize("language", sorted(SEVEN))
def test_every_road_says_the_same(tmp_path, language, rules, count):
    if rules and not HAS_TREE_SITTER:
        pytest.skip("the class records come from the tree-sitter tree")
    text = SEVEN[language][2](count)
    rel = _path(language)
    guard = _project(tmp_path, rules, files={rel: text})
    results = [guard.check_file(rel), guard.check_bytes(rel, text.encode("utf-8")), guard.check_new_code(rel, text)]
    for result in results:
        assert _classes(result) == _classes(results[0]) and result.skipped_checks == results[0].skipped_checks
    assert guard.skipped_checks(rel, text) == results[0].skipped_checks


def test_without_scan_results_only_the_path_rule_tells_a_csharp_test_project(tmp_path):
    """NS6 A: as duplicate bodies, a C# file of a test project is test code by the scan's model (check, and Headrace's
    skipped_checks, which reads the scan when a note needs it); without scan results (CoreChecker.skipped_checks with
    no project map) only the path rule decides"""
    files = {"Lib.Verify/Lib.Verify.csproj": ('<Project Sdk="Microsoft.NET.Sdk"><ItemGroup><PackageReference '
                                            'Include="xunit" Version="2.4.2" /></ItemGroup></Project>\n'),
             "Lib.Verify/Big.cs": SEVEN["csharp"][2](30)}
    guard = _project(tmp_path, "size:\n  max_class_methods: 20\n", files=files)
    assert _class_notes(guard.check_file("Lib.Verify/Big.cs")) == [TEST_NOTE]
    assert TEST_NOTE in guard.skipped_checks("Lib.Verify/Big.cs", files["Lib.Verify/Big.cs"])
    assert TEST_NOTE not in guard._checker.skipped_checks("Lib.Verify/Big.cs", files["Lib.Verify/Big.cs"])


# ---------- The directory ----------

def test_a_directory_folds_the_off_note_per_language(tmp_path, monkeypatch, capsys):
    import json
    import sys
    from headrace import cli
    _project(tmp_path, files={"src/a.ts": SEVEN["typescript"][2](3), "src/b.ts": SEVEN["typescript"][2](3),
                              "src/C.java": SEVEN["java"][2](3)})
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", "src", "--format", "json"])
    cli.main()
    notes = [note for note in json.loads(capsys.readouterr().out)["skipped_checks"]
             if note.startswith("methods per class")]
    assert notes == ["methods per class: off by default for Java (set size.max_class_methods) (1 file)",
                     "methods per class: off by default for TypeScript (set size.max_class_methods) (2 files)"]


@pytest.mark.parametrize("language, rel", [("typescript", "src/big.test.ts"), ("cpp", "test/big_test.hpp")])
def test_a_test_file_of_a_project_that_writes_no_key_says_the_check_is_off(tmp_path, language, rel):
    """The order of the design (C-1): off first (None -> N1), then test code (N2); a test file of a project that writes
    no max_class_methods says the check is off, and a directory counts it among the off files (the look's L1, its
    mutant r10: test code checked first)"""
    guard = _project(tmp_path, files={rel: SEVEN[language][2](30)})
    assert _class_notes(guard.check_file(rel)) == [OFF_NOTE]
    assert [str(note) for note in guard.skipped_checks(rel, SEVEN[language][2](30))
            if str(note).startswith("methods per class") and "not made" not in str(note)] == [OFF_NOTE]



def test_no_document_says_the_wide_reading_of_the_sentence_of_2026_12_04():
    """A3: his answer 1 of 2026-12-05, "The documents must not say what the sentence says in its wide reading": the
    sentence of 2026-12-04 speaks of the JS/TS class-method note only, so no document says that the two environments'
    outputs differ only in that note, or that no verdict and no measured value differs (the look's L2)"""
    import re
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    documents = [root / "README.md", root / "CONFIG.md", *sorted((root / "docs").glob("*.md"))]
    # the sentence's own words (the CHANGELOG's "For this note the two environments differ only in the note itself"
    # is the narrow reading, which stays)
    wide = re.compile(r"environments'? outputs differ only|no verdict and no measured value differs?|"
                      r"(?:outputs|results) of the two environments differ only", re.IGNORECASE)
    said = [f"{path.name}: {match.group(0)}" for path in documents
            for match in wide.finditer(path.read_text(encoding="utf-8"))]
    assert said == []


def test_without_scan_results_composers_test_paths_are_not_read(tmp_path):
    """NS6 A and CONFIG.md: without scan results (CoreChecker.skipped_checks with no project map) only the path rule
    decides, as for duplicate bodies; Headrace.skipped_checks and the check read the scan results, which hold the
    autoload-dev paths of composer.json (the look's L5: CONFIG.md said Composer's file decides there too)"""
    files = {"composer.json": '{"autoload-dev": {"psr-4": {"Spec\\\\": "spec2/"}}}\n', "spec2/Foo.php": SEVEN["php"][2](30)}
    guard = _project(tmp_path, "size:\n  max_class_methods: 20\n", files=files)
    assert _class_notes(guard.check_file("spec2/Foo.php")) == [TEST_NOTE]
    assert TEST_NOTE in guard.skipped_checks("spec2/Foo.php", files["spec2/Foo.php"])
    assert TEST_NOTE not in guard._checker.skipped_checks("spec2/Foo.php", files["spec2/Foo.php"])
