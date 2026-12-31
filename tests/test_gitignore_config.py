"""The scan section of the rules file and its lint (gitignore design, section 6; tests 40-41 of section 11): the
normalized values and warnings, get_scan_config readable before the language and logging once, detection seeing the
switch, and the findings of headrace rules check."""
import logging
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.cli_commands import lint_rules
from headrace.config import ConfigManager
from headrace.gitignore import MAX_CHAIN_FILES

# A wrong scan section or gitignore is a refusal (design K1, line A1: its fallback, true, leaves the ignored files
# unchecked): the words of the reason, by the place they name
MAPPING = "(scan at line 1 is "
BOOLEAN = "(scan.gitignore at line 2 is "
REFUSED = "rules file cannot be loaded, a mistake in it would loosen the gate: "


def write_tree(root: Path, files: dict) -> Path:
    for rel, content in files.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    return root


def _rules(root: Path, text: str) -> Path:
    return write_tree(root, {".headrace/rules.yaml": text})


# ---------- 40. normalization ----------

@pytest.mark.parametrize("text, expected, warning", [
    ("", True, None),
    ("scan:\n  gitignore: false\n", False, None),
    ("scan:\n  gitignore: true\n", True, None),
    ("scan: null\n", True, None),
    ("scan:\n  gitignore: null\n", True, None),
    ("scan: [gitignore]\n", True, MAPPING),
    ("scan: off\n", True, MAPPING),
    ("scan:\n  gitignore: 'yes'\n", True, BOOLEAN),
    ("scan:\n  gitignore: 1\n", True, BOOLEAN),
])
def test_the_scan_section_is_normalized(tmp_path, caplog, text, expected, warning):
    root = _rules(tmp_path, text)
    manager = ConfigManager(root)
    with caplog.at_level(logging.WARNING, logger="headrace"):
        # the section's other switches, scan.js_workspaces and scan.js_aliases, keep their defaults
        assert manager.get_scan_config() == {"gitignore": expected, "js_workspaces": True, "js_aliases": True}
        manager.language = "go"
        assert manager.config["scan"] == {"gitignore": expected, "js_workspaces": True, "js_aliases": True}
        assert manager.get_scan_config() == {"gitignore": expected, "js_workspaces": True, "js_aliases": True}
    messages = [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]
    if warning is None:
        assert messages == []
    else:
        assert len(messages) == 1 and messages[0].startswith(f"{REFUSED}{root / '.headrace' / 'rules.yaml'} {warning}"), \
            messages
        assert manager.loaded_from is None  # the file cannot be loaded


def test_without_a_rules_file_the_switch_is_on(tmp_path):
    assert ConfigManager(tmp_path).get_scan_config() == {"gitignore": True, "js_workspaces": True, "js_aliases": True}


def test_the_language_set_after_the_scan_config_decides_the_defaults(tmp_path):
    root = _rules(tmp_path, "scan:\n  gitignore: false\n")
    manager = ConfigManager(root)
    manager.get_scan_config()
    manager.language = "go"
    assert manager.get_naming_config()["functions"] != "snake_case"


def test_detection_sees_the_switch(tmp_path):
    # the only C++ source lies in an ignored directory: no C++ project with the switch on
    root = write_tree(tmp_path, {"CMakeLists.txt": "", ".gitignore": "gen/\n", "gen/x.cc": ""})
    assert Headrace(str(root)).language == "python"
    _rules(root, "scan:\n  gitignore: false\n")
    assert Headrace(str(root)).language == "cpp"
    assert Headrace(str(root), gitignore=True).language == "python"


# ---------- 41. rules check ----------

def _findings(root: Path):
    return [(f["level"], f["message"]) for f in lint_rules(root)]


def test_rules_check_reports_a_wrong_value_as_an_error_once(tmp_path):
    root = _rules(tmp_path, "scan:\n  gitignore: 'yes'\n")
    findings = _findings(root)
    errors = [m for level, m in findings if level == "error"]
    assert len(errors) == 1 and errors[0].startswith(f"{REFUSED}.headrace/rules.yaml {BOOLEAN}"), errors


def test_rules_check_reports_a_yaml_error_once(tmp_path):
    root = _rules(tmp_path, "scan: [\n")
    errors = [m for level, m in _findings(root) if level == "error" and m.startswith("rules file ")]
    assert len(errors) == 1 and "cannot be parsed" in errors[0]


def test_rules_check_names_an_unknown_key_of_the_scan_section(tmp_path):
    root = _rules(tmp_path, "scan:\n  gitignore: true\n  hidden: true\n")
    findings = _findings(root)
    assert ("warning", "unknown key 'hidden' in the scan section of .headrace/rules.yaml has no effect") in findings
    assert not any("unknown top-level key 'scan'" in m for _, m in findings)


def test_rules_check_gives_an_info_when_the_switch_is_off(tmp_path):
    findings = _findings(_rules(tmp_path, "scan:\n  gitignore: false\n"))
    assert ("info", "scan.gitignore is false: the files the .gitignore files ignore are scanned and checked") \
        in findings
    assert not any("scan.gitignore is false" in m for _, m in _findings(_rules(tmp_path / "on", "")))


def test_rules_check_reports_a_cap_once_as_a_warning(tmp_path):
    files = {"pyproject.toml": "", "a.py": ""}
    chain = ""
    for depth in range(MAX_CHAIN_FILES + 2):
        chain = f"{chain}/d{depth}" if chain else f"d{depth}"
        files[f"{chain}/.gitignore"] = "x.py\n"
    root = write_tree(tmp_path, files)
    findings = _findings(root)
    caps = [(level, m) for level, m in findings if ".gitignore files on one path" in m]
    assert len(caps) == 1 and caps[0][0] == "warning", findings
    assert not any(level == "error" for level, _ in findings), findings


def test_rules_check_adds_the_hint_to_an_exemption_of_ignored_files(tmp_path):
    root = write_tree(tmp_path, {"pyproject.toml": "", ".gitignore": "gen/\n", "gen/a.py": "", "src/b.py": "",
                                 ".headrace/rules.yaml": "exemptions:\n  - pattern: 'gen/**'\n    reason: generated\n"
                                                       "  - pattern: 'old/**'\n    reason: gone\n"})
    findings = _findings(root)
    assert ("warning", "exemption 'gen/**' matches no scanned file (the files may be ignored by .gitignore)") \
        in findings
    assert ("info", "exemptions[].pattern 'old/**' names nothing in the project: old is not in the "
                       "project") in findings
