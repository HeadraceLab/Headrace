"""The duplicate checks and exemptions (W19, ruling D5 of 2026-11-20): two-sided.

A file exempt from duplication (by name, or by an exemption from every check) leaves the comparison of names on both
sides: its names are not reported, and other files are not reported for sharing a name with it. The same for
duplicate_content and bodies. The fork case of the designer's reports (probe p19): the fork variants and their partner.
"""
import pytest

from headrace import Headrace

BODY = '''def {name}(items, limit):
    total = 0
    seen = set()
    for item in items:
        if item.key in seen:
            continue
        seen.add(item.key)
        total += item.size * 2
        if total > limit:
            return total
    return total
'''
JS = "export function enableThing(flags) {\n  return flags.thing === true;\n}\n"


def _project(root, exemption: str, js: bool = False):
    (root / "package.json" if js else root / "pyproject.toml").write_text("{}" if js else "", encoding="utf-8")
    suffix, text = (".js", JS) if js else (".py", BODY.format(name="enable_thing"))
    for rel in ("src/shared/flags", "src/shared/forks/flags_www", "src/shared/forks/flags_native"):
        path = root / (rel + suffix)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    (root / ".headrace").mkdir(exist_ok=True)
    (root / ".headrace" / "rules.yaml").write_text(
        "test_presence:\n  enabled: false\n"
        + (f"exemptions:\n  - pattern: 'src/shared/forks/**'\n    reason: fork variants by design\n{exemption}"
           if exemption is not None else ""), encoding="utf-8")
    return Headrace(str(root))


def _types(guard, rel):
    return sorted(v.type for v in guard.check_file(rel).violations)


def test_without_exemptions_the_partner_and_the_forks_are_reported(tmp_path):
    guard = _project(tmp_path, None)
    assert _types(guard, "src/shared/flags.py") == ["duplicate_content", "duplication"]
    assert _types(guard, "src/shared/forks/flags_www.py") == ["duplicate_content", "duplication"]


@pytest.mark.parametrize("exemption", ["    checks: [duplication, duplicate_content]\n", ""],
                         ids=["by-name", "every-check"])
def test_the_partner_is_not_reported_for_the_exempt_forks(tmp_path, exemption):
    guard = _project(tmp_path, exemption)
    assert _types(guard, "src/shared/flags.py") == []
    if exemption:
        assert _types(guard, "src/shared/forks/flags_www.py") == []


def test_an_exemption_from_names_keeps_the_bodies_compared(tmp_path):
    guard = _project(tmp_path, "    checks: [duplication]\n")
    assert _types(guard, "src/shared/flags.py") == ["duplicate_content"]
    found = guard.check_file("src/shared/forks/flags_www.py")
    assert [v.type for v in found.violations] == ["duplicate_content"]
    assert "src/shared/flags.py" in found.violations[0].message


def test_an_exemption_from_bodies_keeps_the_names_compared(tmp_path):
    guard = _project(tmp_path, "    checks: [duplicate_content]\n")
    found = guard.check_file("src/shared/flags.py")
    assert [v.type for v in found.violations] == ["duplication"]
    assert "src/shared/forks/flags_native.py" in found.violations[0].message


def test_a_partner_listed_beside_an_exempt_file_stays_listed(tmp_path):
    guard = _project(tmp_path, "    checks: [duplication]\n")
    (tmp_path / "src" / "other.py").write_text(BODY.format(name="enable_thing"), encoding="utf-8")
    guard = Headrace(str(tmp_path))
    found = [v for v in guard.check_file("src/shared/flags.py").violations if v.type == "duplication"]
    assert len(found) == 1 and found[0].message.endswith("already defined in other files: src/other.py")


def test_the_fork_case_in_javascript(tmp_path):
    guard = _project(tmp_path, "    checks: [duplication, duplicate_content]\n", js=True)
    assert _types(guard, "src/shared/flags.js") == []
    assert _types(guard, "src/shared/forks/flags_www.js") == []


# ---------- rework RW10 of 2026-11-20: enforcement.ignore_patterns, as an exemption from every check ----------

def test_a_file_under_ignore_patterns_is_no_partner_either(tmp_path):
    import json
    guard = _project(tmp_path, None)
    (tmp_path / ".headrace" / "enforcement.json").write_text(
        json.dumps({"enforcement": {"ignore_patterns": ["src/shared/forks/**"]}}), encoding="utf-8")
    guard = Headrace(str(tmp_path))
    assert _types(guard, "src/shared/flags.py") == []
    assert guard.check_file("src/shared/forks/flags_www.py").risk_level == "not_checked"


def test_sections_5_8_and_10_say_so():
    from pathlib import Path
    config = (Path(__file__).resolve().parent.parent / "CONFIG.md").read_text(encoding="utf-8")
    assert "so does a file that `enforcement.ignore_patterns` (section 8) leaves out." in config
    assert ("Such a file takes no part in the duplicate checks either, on both sides, as a file exempt from every "
            "check (sections 5 and 10)") in config
    assert "a file either leaves out of every check takes no part in the duplicate checks on either side." in config
