"""CONFIG.md's "Rules per language" (ruling L8 of step D1 of rules per language): its example runs as it says, and its
table of what family rules may hold is the table of keys"""
import re
from pathlib import Path

import yaml

from headrace.config_keys import size_default
from headrace import Headrace
from headrace.cli_rules import lint_rules
from headrace.config_keys import FAMILY_SECTIONS, SHARED, children, family_keys, row

ROOT = Path(__file__).resolve().parent.parent


def _section() -> str:
    text = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
    start = text.index("### Rules per language (`languages`)")
    return text[start:text.index("\n---\n", start)]


def test_the_example_checks_go_and_javascript_files_with_their_family_s_rules(tmp_path):
    example = re.search(r"```yaml\n(.*?)```", _section(), re.S).group(1)
    files = {"pyproject.toml": "", "src/core.py": "def compute_total(a):\n    return a\n",
             "svc/go.mod": "module ex/svc\n", "svc/calc.go": "package calc\n\nfunc computeTotal(a int) int {\n"
             + "\ta = a + 1\n" * 60 + "\treturn a\n}\n", "web/app_main.js": "function doIt() { return 1; }\n"}
    for rel, text in files.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text, encoding="utf-8")
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text(example, encoding="utf-8")
    assert [f for f in lint_rules(tmp_path) if f["level"] == "error"] == []
    guard = Headrace(str(tmp_path), language="python,go,javascript", baseline=False)
    go = guard.check_file("svc/calc.go")
    assert [v for v in go.violations if v.type in ("naming", "size")] == []  # camelCase, 62 lines within 80
    assert go.thresholds["sources"]["max_function_lines"] == ".headrace/rules.yaml: languages.go"
    js = [v.message for v in guard.check_file("web/app_main.js").violations if v.type == "naming"]
    assert js == ["file name 'app_main.js' does not follow the naming convention"]
    assert [v for v in guard.check_file("src/core.py").violations if v.type == "naming"] == []  # snake_case


def _cell_keys(cell: str):
    return re.findall(r"`([a-z_]+)`", cell)


def test_the_table_of_what_family_rules_may_hold_is_the_table_of_keys():
    rows = [line.split("|")[1:-1] for line in _section().splitlines() if line.startswith("| `")
            and not line.startswith(("| `primary", "| `all`"))]  # the reach table has rows of its own
    by_section = {_cell_keys(cells[0])[0]: cells for cells in rows}
    assert list(by_section) == list(FAMILY_SECTIONS)
    for section in FAMILY_SECTIONS:
        allowed, shared = by_section[section][1], by_section[section][2]
        if section == "r":
            assert allowed.strip() == "every key" and set(family_keys("r")) == set(children("r"))
        else:
            assert _cell_keys(allowed) == list(family_keys(section)), section
        assert _cell_keys(shared) == [name for name in children(section) if name not in family_keys(section)]
    other = next(line for line in _section().splitlines() if line.startswith("| every other section"))
    assert _cell_keys(other) == [name for name in children("")
                                 if row(name).scope == SHARED and name != "languages"]


def test_the_names_are_the_family_names():
    """The designer's answer E1: the registry's family names, and the reserved names, each list as the program has it"""
    from headrace.languages import FAMILY_NAMES, RESERVED_FAMILY_NAMES
    names = [f"`{name}`" for name in FAMILY_NAMES]
    flat = re.sub(r" \([^)]*\)", "", _section())
    assert ", ".join(names[:-1]) + f", and {names[-1]}" in flat
    reserved = [f"`{name}`" for name in RESERVED_FAMILY_NAMES]
    assert ", ".join(reserved[:-1]) + f", and {reserved[-1]}" in flat


def _examples():
    return re.findall(r"```yaml\n(.*?)```", _section(), re.S)


def _write(tmp_path, files: dict, rules: str) -> Headrace:
    for rel, text in files.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text, encoding="utf-8")
    (tmp_path / ".headrace").mkdir(exist_ok=True)
    (tmp_path / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    assert [f for f in lint_rules(tmp_path) if f["level"] == "error"] == []
    return Headrace(str(tmp_path), language="python,go", baseline=False)


def test_the_list_example_runs_as_it_says(tmp_path):
    example = next(text for text in _examples() if "append:" in text)
    go = ("package svc\n\nimport \"fmt\"\n\nfunc legacy_one() {\n\tfmt.Println(\"x\")\n}\n\nfunc Test_two() {\n"
          "\ttoken = \"abc\"\n}\n")
    guard = _write(tmp_path, {"svc/a.go": go, "b.py": "token = \"abc\"\n"}, example)
    found = guard.check_file("svc/a.go").violations
    assert not [v for v in found if v.type == "naming"]  # legacy_* stays, Test* is added
    assert sorted({v.message for v in found if v.type == "pattern"}) == ["forbidden pattern 'no-println': use the logger"]
    assert [v.message for v in guard.check_file("b.py").violations if v.type == "pattern"] == [
        "forbidden pattern 'no-hardcoded-token'"]


def test_the_path_example_runs_as_it_says(tmp_path):
    example = next(text for text in _examples() if "internal/gen/**" in text)
    go = "package gen\n\nfunc F() int {\n\treturn 1\n}\n"
    guard = _write(tmp_path, {"internal/gen/a.go": go, "internal/svc/b.go": go.replace("gen", "svc"),
                              "c.py": "X = 1\n"}, example)
    limits = {rel: (guard.check_file(rel).thresholds["max_function_lines"],
                    guard.check_file(rel).thresholds["max_file_lines"])
              for rel in ("internal/gen/a.go", "internal/svc/b.go", "c.py")}
    assert limits == {"internal/gen/a.go": (100, 400), "internal/svc/b.go": (40, 400),  # c.py: Python's built-ins (A)
                      "c.py": (size_default("max_function_lines", "python"), size_default("max_file_lines", "python"))}


def test_the_reach_table_is_the_reach_column():
    from headrace.config_keys import ALL_REACH, ROWS
    rows = {cells[0].strip(" `"): re.findall(r"`([a-z_.]+)`", cells[1]) for cells in
            (line.split("|")[1:-1] for line in _section().splitlines()) if cells and cells[0].strip().startswith("`p")}
    narrow = {}
    for key in ROWS:
        if key.reach is not None and key.reach != ALL_REACH:
            narrow.setdefault(key.reach, []).append(key.path)
    assert rows == narrow


def test_the_section_says_what_is_no_level_of_the_chain():
    text = " ".join(_section().split())
    # the designer's answers E-b and E-c (step D3): where the enforcement settings come from; what family rules change
    assert "the `enforcement` section of `.headrace/rules.yaml`, never from a rules file given with `--config`" in text
    assert "are not a level of this chain" in text and "cannot be changed by family rules" in text
    assert "Team rules (`.headrace/team_rules.json`) take no part in a check" in text


FAMILY_LINE = "In the rules of a language family (section 1, \"Rules per language\")"


def test_each_section_that_may_be_in_family_rules_says_so_in_one_line_held_to_the_table():
    """RR8 (review finding 15; design 6, documents; T-63)"""
    text = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
    for section in FAMILY_SECTIONS:
        start = text.index(f"## {row(section).doc}\n")
        end = text.find("\n## ", start + 3)  # the last section ends with the document
        body = text[start:end if end >= 0 else len(text)]
        lines = [line for line in body.splitlines() if line.startswith(FAMILY_LINE)]
        assert len(lines) == 1, section
        allowed, _, shared = lines[0].partition("read from the shared rules only:")
        if section == "r":
            assert "every key, in R's rules only" in allowed and not shared
        else:
            assert _cell_keys(allowed.split("may hold", 1)[1]) == list(family_keys(section)), section
            assert _cell_keys(shared) == [name for name in children(section) if name not in family_keys(section)]


def _family_table(text: str):
    """The rows of the table of families to languages (| Languages | Family |) of a document, in its order"""
    start = text.index("| Languages | Family |")
    rows = []
    for line in text[start:].splitlines()[2:]:
        if not line.startswith("|"):
            break
        rows.append(tuple(cell.strip(" `") for cell in line.split("|")[1:-1]))
    return rows


def test_config_md_and_api_md_carry_the_table_of_families_held_to_the_registry():
    """The designer's answer G7: a table of family to languages in CONFIG.md and docs/API.md, held to the registry"""
    from headrace.languages import FAMILY_NAMES, LANGUAGE_NAMES, LANGUAGE_TITLES, language_family
    expected = [(", ".join(LANGUAGE_TITLES[name] for name in LANGUAGE_NAMES if language_family(name) == family), family)
                for family in FAMILY_NAMES]
    assert _family_table(_section()) == expected
    assert _family_table((ROOT / "docs" / "API.md").read_text(encoding="utf-8")) == expected


def test_every_key_of_a_custom_entry_is_a_row_of_the_section_s_field_table_and_named_as_a_key():
    """The designer's answer B4: enabled of a custom entry is a key of the rules file, in the key table and in
    CONFIG.md's table of section 11 and its sentence that names the keys of an entry"""
    from headrace.config_keys import children
    text = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
    section = text[text.index("## 11. Forbidden patterns"):text.index("## 12. ")]
    fields = {line.split("|")[1].strip(" `") for line in section.splitlines() if line.startswith("| `")}
    keys = children("forbidden_patterns.custom[]")
    assert "enabled" in keys and set(keys) <= fields
    sentence = next(line for line in section.splitlines() if "are the keys of each entry in `custom`" in line)
    assert all(f"`{key}`" in sentence for key in keys)


def test_the_api_descriptions_of_rules_for_and_directory_thresholds_say_what_the_program_does():
    """The check of round 3, finding 6: rules_for gives a source only for a value it gives (RR2); a directory's
    thresholds are the shared values (A5) and every value of an entry has its source (G2)"""
    from headrace import Headrace
    api = " ".join((ROOT / "docs" / "API.md").read_text(encoding="utf-8").split())
    assert "`sources`, for each value that `rules` gives of a key that rules per language may hold" in api
    assert "for each key that rules per language may hold (" not in api
    doc = " ".join(Headrace.directory_thresholds.__doc__.split())
    assert "the shared values" in doc and "primary family" not in doc and "the source of each" in doc
    assert "for each value rules gives" in " ".join(Headrace.rules_for.__doc__.split())


def test_the_family_file_example_runs_as_it_says(tmp_path):
    """Step D2: the example of a family file gives Go's files its rules, named after the file, and the same content
    under languages gives the same rules"""
    section = _section()
    example = re.search(r"```yaml\n(.*?)```", section[section.index("**Family files.**"):], re.S).group(1)
    assert example.startswith("# .headrace/rules.go.yaml\n")
    files = {"pyproject.toml": "", "src/core.py": "def compute_total(a):\n    return a\n",
             "svc/go.mod": "module ex/svc\n", "svc/calc.go": "package calc\n\nfunc computeTotal(a int) int {\n"
             + "\ta = a + 1\n" * 60 + "\treturn a\n}\n"}
    for rel, text in files.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text, encoding="utf-8")
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text("{}\n", encoding="utf-8")
    (tmp_path / ".headrace" / "rules.go.yaml").write_text(example, encoding="utf-8")
    assert [f for f in lint_rules(tmp_path) if f["level"] == "error"] == []
    guard = Headrace(str(tmp_path), language="python,go", baseline=False)
    go = guard.check_file("svc/calc.go")
    assert [v for v in go.violations if v.type in ("naming", "size")] == []  # camelCase, 62 lines within 80
    assert go.thresholds["sources"]["max_function_lines"] == ".headrace/rules.go.yaml"
    in_section = {"languages": {"go": yaml.safe_load(example)}}
    (tmp_path / ".headrace" / "rules.go.yaml").unlink()
    (tmp_path / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(in_section), encoding="utf-8")
    again = Headrace(str(tmp_path), language="python,go", baseline=False)
    assert again.rules_for("svc/calc.go").rules == guard.rules_for("svc/calc.go").rules


def test_the_documents_say_what_the_program_does_with_family_files():
    """The review of D2, findings 1 and 2: GUIDE's protected locations name the rules.*.yaml beside an explicit
    rules file; CONFIG.md's "Checking the rules file" says that a file of an unknown name is a warning and names the
    family files' info; CONFIG.md's first sentence counts the files of its table; the CHANGELOG entry says what an
    existing project with a file rules.<name>.yaml beside its rules file meets"""
    readme = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
    protected = next(line for line in readme.splitlines() if line.startswith("4. **No protected locations**"))
    assert "every `rules.*.yaml` in the directory of a rules file given explicitly" in protected
    config = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
    checking = config[config.index("### Checking the rules file"):config.index("### Built-in default rules")]
    assert "`rules file of the family <family>: <family file>`" in checking
    assert "except a file `rules.<name>.yaml` whose name is no family's, which is a warning" in checking
    table = config[:config.index("\n---\n")]
    rows = [line for line in table.splitlines() if line.startswith("| `.headrace/")]
    assert len(rows) == 4 and table.startswith("# Configuration\n\nHeadrace reads the files in `.headrace/` the table "
                                               "lists, all of which can be omitted")
    changelog = (ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    assert ("A project that already keeps a file named `rules.<name>.yaml` beside its rules file meets this: from "
            "this version it is read as a family's rules when the name is a family's, reported as reserved when it "
            "is a language's, and warned about otherwise.") in changelog
