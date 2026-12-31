"""The top-level overrides list in the checks (the designer's answer 41; design-rules-forms section 2, tests 1 to 4
and 9; rulings D6 and D7): for a file and a group of keys (size, naming), the first entry whose pattern matches the
file and that writes a key of the group applies; an entry with both groups counts for both; a naming key reaches
every file the pattern matches, and a naming finding under such an entry names it."""
from headrace import Headrace

LONG_FUNCTION = "def f():\n" + "    x = 1\n" * 60
CAMEL = "def doThing():\n    return 1\n"


def _project(tmp_path, rules, files):
    (tmp_path / ".headrace").mkdir(parents=True, exist_ok=True)
    (tmp_path / ".headrace" / "rules.yaml").write_text("layers: []\n" + rules, encoding="utf-8")
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding="utf-8")
    return str(tmp_path)


def _found(result, kind):
    return [(v.message, v.severity) for v in result.violations if v.type == kind]


def _sizes(root, path):
    result = Headrace(root).check_file(path)
    return _found(result, "size"), result.thresholds


# ---------- 1. The size group under overrides equals size.overrides but the key's name ----------

def test_size_results_equal_those_under_size_overrides_but_the_name(tmp_path):
    entries = ("    - pattern: 'tests/**'\n      max_function_lines: 80\n      warn_function_lines: 40\n"
               "    - pattern: 'src/**'\n      max_file_lines: 5\n")
    files = {"tests/test_a.py": LONG_FUNCTION, "src/a.py": LONG_FUNCTION, "lib/b.py": LONG_FUNCTION}
    old = _project(tmp_path / "old", "size:\n  overrides:\n" + entries, files)
    new = _project(tmp_path / "new", "overrides:\n" + entries.replace("    -", "  -").replace("      ", "    "), files)
    for path in files:
        old_found, old_thresholds = _sizes(old, path)
        new_found, new_thresholds = _sizes(new, path)
        assert new_found == [(message.replace("size.overrides '", "overrides '"), level)
                             for message, level in old_found], path
        assert new_thresholds == old_thresholds, path
    assert any("; set by overrides 'tests/**'" in message for message, _ in _sizes(new, "tests/test_a.py")[0])


# ---------- 2. A naming-only entry does not hide a size entry, and the reverse ----------

def test_a_naming_entry_before_a_size_entry_hides_nothing(tmp_path):
    root = _project(tmp_path, "overrides:\n  - pattern: 'tests/**'\n    functions: camelCase\n"
                              "  - pattern: 'tests/**'\n    max_function_lines: 80\n",
                    {"tests/test_a.py": LONG_FUNCTION.replace("def f", "def doIt")})
    result = Headrace(root).check_file("tests/test_a.py")
    assert _found(result, "size") == []
    assert _found(result, "naming") == []
    assert result.thresholds["max_function_lines"] == 80 and result.thresholds["override"] == "tests/**"


def test_a_size_entry_before_a_naming_entry_hides_nothing(tmp_path):
    root = _project(tmp_path, "overrides:\n  - pattern: 'tests/**'\n    max_function_lines: 80\n"
                              "  - pattern: 'tests/**'\n    functions: camelCase\n",
                    {"tests/test_a.py": CAMEL})
    assert _found(Headrace(root).check_file("tests/test_a.py"), "naming") == []


# ---------- 3. An entry with both groups applies both; a later entry of either group does not ----------

def test_an_entry_with_both_groups_takes_its_files_for_both(tmp_path):
    root = _project(tmp_path, "overrides:\n  - pattern: 'tests/**'\n    max_file_lines: 3\n    functions: camelCase\n"
                              "  - pattern: 'tests/**'\n    max_file_lines: 900\n"
                              "  - pattern: 'tests/**'\n    functions: snake_case\n",
                    {"tests/test_a.py": "def do_thing():\n    return 1\n\n\n# five lines\n"})
    result = Headrace(root).check_file("tests/test_a.py")
    assert _found(result, "size") == [("file exceeds 3 lines (5 lines); set by overrides 'tests/**'", "warning")]
    assert _found(result, "naming") == [
        ("function name 'do_thing' does not follow the naming convention; set by overrides 'tests/**'", "warning")]


# ---------- 4. A naming key changes the verdict of a matching file and of no other (Python and Go) ----------

def test_a_naming_key_reaches_the_matching_python_file_only(tmp_path):
    root = _project(tmp_path, "overrides:\n  - pattern: 'legacy/**'\n    functions: camelCase\n",
                    {"legacy/a.py": CAMEL, "src/b.py": CAMEL})
    guard = Headrace(root)
    assert _found(guard.check_file("legacy/a.py"), "naming") == []
    assert _found(guard.check_file("src/b.py"), "naming") == [
        ("function name 'doThing' does not follow the naming convention", "warning")]


def test_a_naming_key_reaches_a_go_file_of_a_python_project(tmp_path):
    go = "package a\n\nfunc do_thing() int {\n\treturn 1\n}\n"
    root = _project(tmp_path, "language: [python, go]\noverrides:\n  - pattern: 'legacy/**'\n    functions: snake_case\n",
                    {"main.py": "x = 1\n", "go.mod": "module m\n", "legacy/a.go": go, "src/b.go": go})
    guard = Headrace(root)
    assert _found(guard.check_file("legacy/a.go"), "naming") == []
    assert [message for message, _ in _found(guard.check_file("src/b.go"), "naming")] == [
        "function name 'do_thing' does not follow the naming convention"]


# ---------- 9. A family's naming rules are overlaid by the entry; check_naming with a path and not without ----------

def test_the_entry_lies_over_the_family_rules(tmp_path):
    root = _project(tmp_path, "languages:\n  python:\n    naming:\n      functions: camelCase\n      classes: snake_case\n"
                              "overrides:\n  - pattern: 'legacy/**'\n    functions: snake_case\n",
                    {"legacy/a.py": "def do_thing():\n    return 1\n\n\nclass my_box:\n    pass\n",
                     "src/b.py": "def do_thing():\n    return 1\n"})
    guard = Headrace(root)
    assert _found(guard.check_file("legacy/a.py"), "naming") == []  # classes: snake_case of the family stays
    assert [m for m, _ in _found(guard.check_file("src/b.py"), "naming")] == [
        "function name 'do_thing' does not follow the naming convention"]


def test_check_naming_reads_the_entry_with_a_path_only(tmp_path):
    root = _project(tmp_path, "overrides:\n  - pattern: 'legacy/**'\n    functions: camelCase\n", {"main.py": "x = 1\n"})
    guard = Headrace(root)
    assert guard.check_naming(CAMEL, "legacy/a.py") == []
    assert [v.message for v in guard.check_naming(CAMEL)] == [
        "function name 'doThing' does not follow the naming convention"]


def test_rules_for_names_the_entry_as_the_source_of_its_keys(tmp_path):
    root = _project(tmp_path, "overrides:\n  - pattern: 'legacy/**'\n    functions: camelCase\n    max_file_lines: 9\n",
                    {"legacy/a.py": "x = 1\n"})
    rules, sources = Headrace(root).rules_for("legacy/a.py")
    assert rules["naming"]["functions"] == "camelCase" and rules["size"]["max_file_lines"] == 9
    assert sources["naming.functions"] == "overrides 'legacy/**'"
    assert sources["size.max_file_lines"] == "overrides 'legacy/**'"


def test_a_naming_finding_outside_an_entry_reads_as_today(tmp_path):
    root = _project(tmp_path, "overrides:\n  - pattern: 'legacy/**'\n    max_file_lines: 900\n", {"legacy/a.py": CAMEL})
    assert _found(Headrace(root).check_file("legacy/a.py"), "naming") == [
        ("function name 'doThing' does not follow the naming convention", "warning")]


# ---------- D7: only a finding whose style key the entry sets names the entry ----------

def test_a_finding_of_a_key_the_entry_does_not_set_reads_as_without_the_entry(tmp_path):
    root = _project(tmp_path, "overrides:\n  - pattern: 'tests/**'\n    functions: camelCase\n",
                    {"tests/test_a.py": "def do_thing():\n    return 1\n\n\nclass my_box:\n    pass\n"})
    assert _found(Headrace(root).check_file("tests/test_a.py"), "naming") == [
        ("function name 'do_thing' does not follow the naming convention; set by overrides 'tests/**'", "warning"),
        ("class name 'my_box' does not follow the naming convention", "warning")]


def test_with_both_groups_only_the_naming_key_it_sets_and_the_size_finding_name_it(tmp_path):
    root = _project(tmp_path, "overrides:\n  - pattern: 'legacy/**'\n    max_file_lines: 3\n    classes: snake_case\n",
                    {"legacy/a.py": "def doThing():\n    return 1\n\n\nclass MyBox:\n    pass\n"})
    result = Headrace(root).check_file("legacy/a.py")
    assert _found(result, "size") == [("file exceeds 3 lines (6 lines); set by overrides 'legacy/**'", "warning")]
    assert _found(result, "naming") == [
        ("function name 'doThing' does not follow the naming convention", "warning"),
        ("class name 'MyBox' does not follow the naming convention; set by overrides 'legacy/**'", "warning")]


def test_a_go_finding_names_the_entry_only_for_its_key(tmp_path):
    go = "package a\n\nconst bad_const = 1\n\nfunc do_thing() int {\n\treturn 1\n}\n"
    root = _project(tmp_path, "language: [python, go]\noverrides:\n  - pattern: 'legacy/**'\n    functions: MixedCaps\n",
                    {"main.py": "x = 1\n", "go.mod": "module m\n", "legacy/a.go": go})
    found = [message for message, _ in _found(Headrace(root).check_file("legacy/a.go"), "naming")]
    assert "function name 'do_thing' does not follow the naming convention; set by overrides 'legacy/**'" in found
    assert not [message for message in found if "constant" in message and "set by" in message]


def test_under_a_size_only_entry_no_naming_finding_names_it(tmp_path):
    root = _project(tmp_path, "overrides:\n  - pattern: 'legacy/**'\n    max_file_lines: 900\n",
                    {"legacy/a.py": "def doThing():\n    return 1\n\n\nclass my_box:\n    pass\n"})
    assert all("set by" not in message for message, _ in _found(Headrace(root).check_file("legacy/a.py"), "naming"))


def test_a_finding_keeps_no_attribute_of_the_key(tmp_path):
    root = _project(tmp_path, "overrides:\n  - pattern: 'legacy/**'\n    functions: camelCase\n",
                    {"legacy/a.py": "def do_thing():\n    return 1\n\n\nclass my_box:\n    pass\n", "src/b.py": CAMEL})
    guard = Headrace(root)
    for path in ("legacy/a.py", "src/b.py"):
        # the key a naming finding was judged by is its rule, and nothing else is left on it (answer 2)
        assert all(set(vars(v)) == {"type", "severity", "message", "line", "file", "suggestion", "rule_id",
                                    "rule_source"} for v in guard.check_file(path).violations), path
