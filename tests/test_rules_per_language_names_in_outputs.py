"""Test 15 of the design (0.3.3): no output, message, document or schema carries a name of the section other than
languages, nor the earlier names of the keys of thresholds; and every source string has the format of section 6,
taken from every place that writes one (each result's thresholds.sources, a directory's thresholds.by_family,
rules_for) on a project whose rules set every level."""
import re
from pathlib import Path

import headrace
from headrace.config import BUILT_IN_RULES
from test_rules_per_language_sources import EXAMPLE, _guard

ROOT = Path(headrace.__file__).parents[2]
# The retired source string of an override entry (design answer A2: the program's form, size.overrides '<pattern>')
# and the retired family name javascript (answer E1: the family is js, javascript a reserved name)
OLD_NAMES = re.compile(r"\bper_language\b|\blanguage_sources?\b|thresholds\.family_rules|\"family_rules\"|"
                       r"size\.overrides: [^\s`]|languages\.javascript\b|javascript = JavaScript|"
                       r"^ +javascript:|\{javascript: ", re.MULTILINE)
SOURCE = re.compile(r"^(?:built-in defaults|\.headrace/rules\.yaml|\.headrace/rules\.yaml: languages\.(?:python|js|go|"
                    r"jvm|rust|php|csharp|swift|cpp|r)|size\.overrides '\S.*')$")


def test_no_source_document_or_schema_carries_an_old_name():
    places = [*sorted((ROOT / "src" / "headrace").rglob("*.py")), ROOT / "README.md", ROOT / "CONFIG.md",
              *sorted((ROOT / "docs").glob("*.md"))]
    assert [str(path.relative_to(ROOT)) for path in places
            if OLD_NAMES.search(path.read_text(encoding="utf-8"))] == []


def test_a_section_source_is_written_by_the_one_function_only():
    writers = [path.name for path in sorted((ROOT / "src" / "headrace").rglob("*.py"))
               if re.search(r"f\"[^\"]*: languages\.\{", path.read_text(encoding="utf-8"))]
    assert writers == ["config_family.py"]


def test_every_source_string_has_the_format_of_the_design(tmp_path):
    rules = {**EXAMPLE, "size": {**EXAMPLE["size"], "max_file_lines": 300},
             "languages": {**EXAMPLE["languages"], "python": {"size": {"warn_file_lines": 10}},
                           "js": {"naming": {"files": "kebab-case"}}}}
    guard = _guard(tmp_path, rules)
    found = []
    for rel in ("internal/gen/gen.go", "internal/svc/svc.go", "src/core.py", "web/app.js"):
        found += list((guard.check_file(rel).thresholds.get("sources") or {}).values())
        found += list(guard.rules_for(rel).sources.values())
        found.append(guard.check_file(rel).thresholds["source"])
    for entry in guard.directory_thresholds()["by_family"].values():
        found += list(entry["sources"].values())
    assert {source for source in found if not SOURCE.match(source)} == set()
    assert {"size.overrides 'internal/gen/**'", ".headrace/rules.yaml: languages.go", ".headrace/rules.yaml",
            BUILT_IN_RULES, ".headrace/rules.yaml: languages.python"} <= set(found)
