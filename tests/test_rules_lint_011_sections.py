"""headrace rules check knows the keys and sections added in 0.1.1: size.container_severity, forbidden_packages (top
level and per layer), forbidden_patterns (its entries in custom included), and unused_imports raise no unknown-key
warning, while a misspelled key in any of them, or in a layer entry, is reported"""
import re
import sys

import pytest

import _changelog
from headrace.cli import main

LINE = re.compile(r"^(error|warning|info): \S")


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    (root / "src" / "views").mkdir(parents=True)
    (root / "src" / "services").mkdir(parents=True)
    (root / "src" / "views" / "page.py").write_text("def show():\n    return 1\n", encoding="utf-8")
    (root / "src" / "services" / "user_service.py").write_text("def load():\n    return 2\n", encoding="utf-8")
    (root / ".headrace").mkdir()
    return root


def _lint(root, monkeypatch, capsys, text):
    (root / ".headrace" / "rules.yaml").write_text(text, encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["headrace", "rules", "check", str(root)])
    assert main() == 0
    lines = [line for line in capsys.readouterr().out.splitlines() if line.strip()]
    for line in lines:
        assert LINE.match(line), line
    return lines


def _problems(lines):
    return [line for line in lines if line.startswith(("warning: ", "error: "))]


def test_size_container_severity_is_a_known_key_of_the_size_section(project, monkeypatch, capsys):
    lines = _lint(project, monkeypatch, capsys, "size:\n  max_function_lines: 50\n  container_severity: warning\n")
    assert not _problems(lines), lines


ALL_SECTIONS = """\
layers:
  - name: views
    pattern: "src/views/**"
    forbidden_dependencies: [services]
    forbidden_packages: [sqlalchemy]
  - name: services
    pattern: "src/services/**"
forbidden_packages: [requests]
size:
  max_function_lines: 50
  container_severity: info
forbidden_patterns:
  dangerous_calls: true
  severity: warning
  custom:
    - id: no-print
      languages: [python]
      regex: '\\bprint\\('
      message: use logging instead
      severity: info
unused_imports:
  enabled: true
  severity: info
"""


def test_every_section_added_in_this_release_passes_the_lint(project, monkeypatch, capsys):
    lines = _lint(project, monkeypatch, capsys, ALL_SECTIONS)
    assert not _problems(lines), lines


# Each case misspells one key of the rules above; the lint names that key and where it sits
@pytest.mark.parametrize("old, new, where", [
    ("  enabled: true\n  severity: info\n", "  enable: true\n  severity: info\n", "the unused_imports section"),
    ("unused_imports:\n  enabled: true\n  severity: info\n", "unused_imports:\n  enabled: true\n  level: info\n",
     "the unused_imports section"),
    ("  dangerous_calls: true\n", "  dangerous_call: true\n", "the forbidden_patterns section"),
    ("  severity: warning\n  custom:", "  severities: warning\n  custom:", "the forbidden_patterns section"),
    ("      regex: ", "      regexp: '\\bprint\\('\n      regex: ", "forbidden_patterns.custom item 'no-print'"),
    ("      languages: [python]\n", "      language: [python]\n", "forbidden_patterns.custom item 'no-print'"),
    ("      message: use logging instead\n", "      msg: use logging instead\n",
     "forbidden_patterns.custom item 'no-print'"),
    ("      severity: info\n", "      level: info\n", "forbidden_patterns.custom item 'no-print'"),
    ("    forbidden_packages: [sqlalchemy]\n", "    forbidden_package: [sqlalchemy]\n", "layer 'views'"),
    ("    forbidden_dependencies: [services]\n", "    forbidden_deps: [services]\n", "layer 'views'"),
    ('    pattern: "src/services/**"\n', '    pattern: "src/services/**"\n    patterns: "src/x/**"\n',
     "layer 'services'"),
])
def test_a_misspelled_key_of_a_section_or_entry_added_in_this_release_is_reported(project, monkeypatch, capsys,
                                                                                   old, new, where):
    assert ALL_SECTIONS.count(old) == 1, old
    text = ALL_SECTIONS.replace(old, new)
    key = next(line.split(":")[0].strip().lstrip("- ") for line in new.splitlines()
               if line.strip() and line not in old.splitlines())
    lines = _lint(project, monkeypatch, capsys, text)
    assert _problems(lines) == [f"warning: unknown key '{key}' in {where} of .headrace/rules.yaml has no effect"], lines


def test_a_custom_entry_without_an_id_is_named_by_its_position(project, monkeypatch, capsys):
    """An entry without an id could check less: a refusal of the rules file (design K1, line A1), which names the
    entry by its position, as the warning of its unknown key did"""
    text = "forbidden_patterns:\n  custom:\n    - id: a\n      regex: 'x1'\n    - regex: 'x2'\n      langs: [python]\n"
    (project / ".headrace" / "rules.yaml").write_text(text, encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["headrace", "rules", "check", str(project)])
    assert main() == 1
    lines = capsys.readouterr().out.splitlines()
    assert any(line.startswith("error: rules file cannot be loaded, a mistake in it would loosen the gate: "
                               ".headrace/rules.yaml (forbidden_patterns.custom[2].id at line 5 is ")
               for line in lines), lines


def test_an_unknown_key_of_the_size_section_is_still_reported(project, monkeypatch, capsys):
    lines = _lint(project, monkeypatch, capsys, "size:\n  container_severities: info\n")
    assert _problems(lines) == [
        "warning: unknown key 'container_severities' in the size section of .headrace/rules.yaml has no effect"]


# ---------- headrace init and the documentation ----------

def test_init_header_names_forbidden_patterns_and_unused_imports():
    from headrace.cli_commands import RULES_YAML_HEADER
    lines = RULES_YAML_HEADER.splitlines()
    patterns = next(line for line in lines if line.startswith("#   forbidden_patterns "))
    assert "(CONFIG.md, section 11)" in patterns, patterns
    unused = next(line for line in lines if line.startswith("#   unused_imports "))
    assert "off by default" in unused and "(CONFIG.md, section 12)" in unused, unused


SECTIONS = ("`naming`", "`size`", "`duplication`", "`test_presence`", "`unused_imports`", "`forbidden_patterns`",
            "`layers`", "`forbidden_patterns.custom`")


def test_config_and_changelog_name_the_same_sections_for_unknown_keys():
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    config = (root / "CONFIG.md").read_text(encoding="utf-8")
    lint = config.split("### Checking the rules file\n", 1)[1].split("\n### ", 1)[0]
    warning = next(line for line in lint.splitlines() if line.startswith("- `warning`:"))
    keys = warning[warning.index("a top-level key that is not read"):]
    unreleased = _changelog.section("internal 0.1.1")
    entry = next(line for line in unreleased.splitlines() if line.startswith("- `headrace rules check`"))
    within = entry[entry.index("unknown keys within a section"):]
    for name in SECTIONS:
        assert name in keys, (name, keys)
        assert name.replace("test_presence", "test_coverage") in within, (name, within)  # the history (q32)
