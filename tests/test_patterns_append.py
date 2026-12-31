"""test_presence.patterns: {append: [...]} (the designer's answer 4.2 of 2026-11-29 and his Q1 of 2026-12-01): one word,
one meaning, "adds to what the next level down gives". In the shared rules the appended patterns add to the built-in
lookup of each family the shared list reaches (A2); in a family's rules they add to the shared list where it reaches the
family (A3), and to the family's built-in lookup where it does not (A4); over a shared append the next level down is
the built-in lookup with the shared entries (A5). The rows are those of the stream's requirement table
(REPORTS/append-report.md)."""
import pytest
import yaml

from headrace import Headrace

# (language, a source file, its test file under the built-in names, a source file, its test file under the appended
# pattern, the appended pattern, a source file without a test)
FAMILIES = {
    "python": ("pkg/alpha.py", "tests/test_alpha.py", "pkg/beta.py", "tests/check_beta.py", "check_{stem}.py",
               "pkg/gamma.py"),
    "javascript": ("src/alpha.js", "tests/alpha.test.js", "src/beta.js", "tests/beta.check.js", "{stem}.check.js",
                   "src/gamma.js"),
    "go": ("alpha.go", "alpha_test.go", "beta.go", "beta_check_test.go", "{stem}_check_test.go", "gamma.go"),
    "java": ("src/main/java/a/Alpha.java", "src/test/java/a/AlphaTest.java", "src/main/java/a/Beta.java",
             "src/test/java/a/BetaCheck.java", "{stem}Check.java", "src/main/java/a/Gamma.java"),
    "rust": ("src/alpha.rs", "tests/alpha.rs", "src/beta.rs", "tests/beta_check.rs", "{stem}_check.rs",
             "src/gamma.rs"),
    "php": ("src/Alpha.php", "tests/AlphaTest.php", "src/Beta.php", "tests/BetaCheck.php", "{stem}Check.php",
            "src/Gamma.php"),
    "csharp": ("src/Alpha.cs", "tests/AlphaTests.cs", "src/Beta.cs", "tests/BetaFixture.cs", "{stem}Fixture.cs",
               "src/Gamma.cs"),
    "swift": ("Sources/Alpha.swift", "Tests/AlphaTests.swift", "Sources/Beta.swift", "Tests/BetaChecks.swift",
              "{stem}Checks.swift", "Sources/Gamma.swift"),
    "cpp": ("src/alpha.cpp", "tests/alpha_test.cpp", "src/beta.cpp", "tests/beta_check.cpp", "{stem}_check.cpp",
            "src/gamma.cpp"),
}
CODE = {
    "py": "def run():\n    return 1\n", "js": "export function run() {\n  return 1;\n}\n",
    "go": "package p\n\nfunc Run() int {\n\treturn 1\n}\n", "java": "package a;\n\npublic class {s} {{\n    int run() {{ return 1; }}\n}}\n",
    "rs": "pub fn run() -> i32 {\n    1\n}\n", "php": "<?php\nclass {s} {{\n    public function run() {{ return 1; }}\n}}\n",
    "cs": "public class {s}\n{{\n    public int Run() {{ return 1; }}\n}}\n",
    "swift": "public struct {s} {{\n    public func run() -> Int {{ return 1 }}\n}}\n", "cpp": "int run() {\n  return 1;\n}\n",
}
PATTERN_MESSAGE = "no test file matching test_presence.patterns was found"


def appended_message(rel: str) -> str:
    """The finding under the append form (the lead's answer of 2026-12-03): both lookups named, and what the check
    reads of the file's code (language_checks.TEST_FILE_READS; tests/test_finding_words_by_form.py holds the words)"""
    from headrace.checkers.coverage_rules import code_read
    words = code_read(rel)
    return ("no test file named after this file or matching test_presence.patterns was found (the check goes by file "
            "name and by test_presence.patterns" + (f" and reads {words})" if words else ")"))


def _code(rel: str) -> str:
    stem, ext = rel.rsplit("/", 1)[-1].rsplit(".", 1)
    return CODE[ext].format(s=stem) if "{s}" in CODE[ext] else CODE[ext]


def write(root, files, rules=None, family_files=None):
    for rel in files:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        text = files[rel] if isinstance(files, dict) else ("" if rel.split("/")[0] in ("tests", "Tests") or
                                                           "/test/" in rel or rel.endswith("_test.go") else _code(rel))
        (root / rel).write_text(text if text or not rel.endswith(".go") else "package p\n", encoding="utf-8")
    (root / ".headrace").mkdir(exist_ok=True)
    if rules is not None:
        (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules, sort_keys=False), encoding="utf-8")
    for family, data in (family_files or {}).items():
        (root / ".headrace" / f"rules.{family}.yaml").write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return root


def findings(root, rels, language):
    """{rel: the message of its test-file finding} for the files of rels that have one"""
    guard = Headrace(str(root), language=language, baseline=False)
    found = {}
    for rel in rels:
        found.update((rel, v.message) for v in guard.check_file(rel).violations if v.type == "test_presence")
    return found


def _family_project(tmp_path, language, patterns):
    alpha, alpha_test, beta, beta_test, pattern, gamma = FAMILIES[language]
    rules = None if patterns is None else {"test_presence": {"patterns": patterns(pattern)}}
    return write(tmp_path, [alpha, alpha_test, beta, beta_test, gamma], rules), (alpha, beta, gamma)


# ---------- A2: the shared rules, each family ----------

@pytest.mark.parametrize("language", sorted(FAMILIES))
def test_a2_a_shared_append_adds_to_the_built_in_lookup_of_the_family(tmp_path, language):
    root, files = _family_project(tmp_path, language, lambda pattern: {"append": [pattern]})
    assert findings(root, files, language) == {files[2]: appended_message(files[2])}


@pytest.mark.parametrize("language", sorted(FAMILIES))
def test_a8_without_the_key_the_appended_name_finds_nothing_and_a_list_replaces(tmp_path, language):
    """The control of A2 (A8): without patterns the pattern's test file is no test; a list of the pattern alone
    replaces the built-in names, so the file with the default test loses it"""
    root, files = _family_project(tmp_path / "none", language, None)
    assert set(findings(root, files, language)) == {files[1], files[2]}
    root, files = _family_project(tmp_path / "list", language, lambda pattern: [pattern])
    assert set(findings(root, files, language)) == {files[0], files[2]}


def test_a2_a_shared_append_keeps_the_lookup_no_list_can_say(tmp_path):
    """The designer's example: JArray.Async.cs is tested by JArrayTests.cs under the built-in lookup, JToken.cs by
    JTokenFixture.cs under the appended name; a list of the names loses the first"""
    files = ["src/JArray.Async.cs", "src/JToken.cs", "tests/JArrayTests.cs", "tests/JTokenFixture.cs"]
    write(tmp_path, {rel: (_code("src/JArray.cs") if rel.startswith("src") else "") for rel in files},
          {"test_presence": {"patterns": {"append": ["{stem}Fixture.cs"]}}})
    assert findings(tmp_path, files[:2], "csharp") == {}
    (tmp_path / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(
        {"test_presence": {"patterns": ["{stem}Tests.cs", "{stem}Fixture.cs"]}}), encoding="utf-8")
    assert set(findings(tmp_path, files[:2], "csharp")) == {"src/JArray.Async.cs"}


def test_a2_a_shared_append_reaches_python_and_js_files_beside_another_primary(tmp_path):
    files = ["main.go", "main_check_test.go", "tool/b.py", "tests/check_b.py", "web/c.js", "tests/c.check.js"]
    write(tmp_path, files, {"test_presence": {"patterns": {"append": ["{stem}_check_test.go", "check_{stem}.py",
                                                                      "{stem}.check.js"]}}})
    assert findings(tmp_path, ["main.go", "tool/b.py", "web/c.js"], "go,python,javascript") == {}


def test_a2_a_shared_append_does_not_reach_another_family(tmp_path):
    """A Go file beside a Python primary keeps its built-in names alone: the shared list does not reach it"""
    files = ["pkg/a.py", "tests/test_a.py", "svc/b.go", "svc/b_check_test.go"]
    write(tmp_path, files, {"test_presence": {"patterns": {"append": ["{stem}_check_test.go"]}}})
    assert set(findings(tmp_path, ["pkg/a.py", "svc/b.go"], "python,go")) == {"svc/b.go"}


# ---------- A3, A4, A5: a family's rules ----------

PY = ["pkg/alpha.py", "tests/test_alpha.py", "pkg/beta.py", "tests/check_beta.py", "pkg/gamma.py",
      "tests/gamma_spec.py"]
PY_SOURCES = ["pkg/alpha.py", "pkg/beta.py", "pkg/gamma.py"]


@pytest.mark.parametrize("where", ["section", "file"])
def test_a3_a_family_append_adds_to_the_shared_list_that_reaches_it(tmp_path, where):
    """The shared list replaces the built-in names for Python; the family's append adds to that list, so test_alpha.py
    (a built-in name, not in the shared list) still counts for nothing"""
    shared = {"test_presence": {"patterns": ["check_{stem}.py"]}}
    own = {"test_presence": {"patterns": {"append": ["{stem}_spec.py"]}}}
    write(tmp_path, PY, {**shared, "languages": {"python": own}} if where == "section" else shared,
          {"python": own} if where == "file" else None)
    assert findings(tmp_path, PY_SOURCES, "python") == {"pkg/alpha.py": PATTERN_MESSAGE}


GO = ["svc/alpha.go", "svc/alpha_test.go", "svc/beta.go", "svc/beta_check_test.go", "svc/gamma.go"]
GO_SOURCES = ["svc/alpha.go", "svc/beta.go", "svc/gamma.go"]


@pytest.mark.parametrize("where", ["section", "file"])
@pytest.mark.parametrize("shared", [None, ["check_{stem}.py"], {"append": ["check_{stem}.py"]}],
                         ids=["no-shared-list", "a-shared-list", "a-shared-append"])
def test_a4_a_family_append_adds_to_the_built_in_lookup_where_the_shared_list_does_not_reach(tmp_path, where, shared):
    """Q1: a Go family's append beside a Python primary adds to Go's built-in lookup, not a mistake"""
    rules = {"test_presence": {"patterns": shared}} if shared is not None else {}
    own = {"test_presence": {"patterns": {"append": ["{stem}_check_test.go"]}}}
    if where == "section":
        rules["languages"] = {"go": own}
    write(tmp_path, ["pkg/a.py", "tests/check_a.py"] + GO, rules, {"go": own} if where == "file" else None)
    assert findings(tmp_path, GO_SOURCES, "python,go") == {"svc/gamma.go": appended_message("svc/gamma.go")}


def test_a4_a_primary_family_append_without_a_shared_list_adds_to_the_built_in_lookup(tmp_path):
    write(tmp_path, PY, {"languages": {"python": {"test_presence": {"patterns": {"append": ["check_{stem}.py"]}}}}})
    assert findings(tmp_path, PY_SOURCES, "python") == {"pkg/gamma.py": appended_message("pkg/gamma.py")}


@pytest.mark.parametrize("where", ["section", "file"])
def test_a5_a_family_append_over_a_shared_append_adds_to_both(tmp_path, where):
    shared = {"test_presence": {"patterns": {"append": ["check_{stem}.py"]}}}
    own = {"test_presence": {"patterns": {"append": ["{stem}_spec.py"]}}}
    write(tmp_path, PY, {**shared, "languages": {"python": own}} if where == "section" else shared,
          {"python": own} if where == "file" else None)
    assert findings(tmp_path, PY_SOURCES, "python") == {}
    guard = Headrace(str(tmp_path), language="python", baseline=False)
    assert guard.rules_for_language("python")["test_presence"]["patterns"] == {
        "append": ["check_{stem}.py", "{stem}_spec.py"]}


def test_a5_a_family_list_over_a_shared_append_replaces_it(tmp_path):
    shared = {"test_presence": {"patterns": {"append": ["check_{stem}.py"]}}}
    write(tmp_path, PY, {**shared, "languages": {"python": {"test_presence": {"patterns": ["{stem}_spec.py"]}}}})
    assert set(findings(tmp_path, PY_SOURCES, "python")) == {"pkg/alpha.py", "pkg/beta.py"}


# ---------- A10: the finding, its example and the longest stem ----------

def test_a10_the_finding_under_append_names_the_patterns_and_the_default_name(tmp_path):
    write(tmp_path, ["pkg/gamma.py"], {"test_presence": {"patterns": {"append": ["check_{stem}.py"]}}})
    (finding,) = [v for v in Headrace(str(tmp_path), language="python", baseline=False).check_file(
        "pkg/gamma.py").violations if v.type == "test_presence"]
    assert finding.message == appended_message("pkg/gamma.py")
    assert finding.rule_id == "test_presence.patterns"
    assert finding.suggestion == ("consider adding a test file (for example test_gamma.py), or adjust "
                                  "test_presence.patterns")


def test_a10_a_test_file_of_a_longer_stem_is_not_gained_under_append(tmp_path):
    """The longest-stem rule (one function, coverage_owner) for the appended names, the default names counted:
    test_alias_package.py is alias_package.py's (a default name), not package.py's under test_*_{stem}.py"""
    files = ["pkg/package.py", "pkg/alias_package.py", "tests/test_alias_package.py"]
    write(tmp_path, files, {"test_presence": {"patterns": {"append": ["test_*_{stem}.py"]}}})
    assert findings(tmp_path, files[:2], "python") == {"pkg/package.py": appended_message("pkg/package.py")}


def test_a10_in_go_a_test_file_of_a_longer_stem_is_not_gained_under_append(tmp_path):
    """The review's M1: store_cache_test.go is store_cache.go's by the built-in lookup, so {stem}_*_test.go appended
    does not make store.go tested by it, as the same names written as a list do not"""
    files = ["store/store.go", "store/store_cache.go", "store/store_cache_test.go"]
    write(tmp_path, files, {"test_presence": {"patterns": {"append": ["{stem}_*_test.go"]}}})
    assert findings(tmp_path, files[:2], "go") == {"store/store.go": appended_message("store/store.go")}


def test_a2_an_r_package_file_keeps_its_lookup_under_append(tmp_path):
    files = {"DESCRIPTION": "Package: app\n", "NAMESPACE": "", "R/clean.R": "clean <- function(x) x\n",
             "R/tidy.R": "tidy <- function(x) x\n", "R/plain.R": "plain <- function(x) x\n",
             "tests/testthat/test-clean.R": "", "tests/checks/check_tidy.R": ""}
    write(tmp_path, files, {"test_presence": {"enabled": True, "patterns": {"append": ["tests/checks/check_{stem}.R"]}}})
    assert findings(tmp_path, ["R/clean.R", "R/tidy.R", "R/plain.R"], "r") == {"R/plain.R": appended_message("R/plain.R")}


# ---------- L4 of the review: "none loses" holds by construction under append ----------

def _variants(pattern: str) -> list:
    """Candidate names around a family's appended pattern: as written, a wildcard before the stem, after it, both"""
    return [pattern, "*" + pattern, pattern.replace("{stem}", "{stem}*"), pattern.replace("{stem}", "*{stem}*")]


@pytest.mark.parametrize("language", sorted(FAMILIES))
def test_l4_under_append_no_source_file_loses_its_test_file(tmp_path, language):
    """The construction behind init's "none loses" (the designer's threshold, reply 12 Q2): the built-in lookup runs
    first under append, so for generated candidate sets the files tested under {append: X} include the files tested
    under no key, a longer stem with its own default test file beside the shorter included"""
    alpha, alpha_test, beta, beta_test, pattern, gamma = FAMILIES[language]
    stem = alpha.rsplit("/", 1)[-1].rsplit(".", 1)[0]
    longer = stem + ("Extra" if stem[0].isupper() else "_extra")
    files = [alpha, alpha_test, beta, beta_test, gamma, alpha.replace(stem, longer), alpha_test.replace(stem, longer)]
    sources = [alpha, beta, gamma, alpha.replace(stem, longer)]
    variants = _variants(pattern)
    for index, candidates in enumerate([[variant] for variant in variants] + [variants]):
        root = write(tmp_path / f"none-{index}", files)
        before = set(sources) - set(findings(root, sources, language))
        write(root, files, {"test_presence": {"patterns": {"append": candidates}}})
        after = set(sources) - set(findings(root, sources, language))
        assert before <= after, (candidates, before - after)
