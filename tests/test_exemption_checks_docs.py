"""The two examples of exemptions that name their checks in CONFIG.md, section 10 (W19, ruling D10 of 2026-11-20),
run as written: fork variants exempt from the duplicate checks (neither the forks nor their partner are reported),
and a directory where no test file is expected."""
import re
from pathlib import Path

from headrace import Headrace

ROOT = Path(__file__).resolve().parent.parent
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


def _example() -> str:
    section = (ROOT / "CONFIG.md").read_text(encoding="utf-8").split("## 10. ", 1)[1].split("\n## ", 1)[0]
    blocks = re.findall(r"```yaml\n(.*?)```", section, re.S)
    return next(block for block in blocks if "checks:" in block)


def test_the_example_names_both_cases():
    text = _example()
    assert "pattern: \"**/forks/**\"" in text and "checks: [duplication, duplicate_content]" in text
    assert "checks: [test_presence]" in text


def test_the_examples_work_as_the_section_says(tmp_path):
    files = {"pyproject.toml": "", "src/shared/flags.py": BODY.format(name="enable_thing"),
             "src/shared/forks/flags_www.py": BODY.format(name="enable_thing"),
             "scripts/once.py": "def run():\n    return 1\n", ".headrace/rules.yaml": _example()}
    for rel, text in files.items():
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    guard = Headrace(str(tmp_path))
    for rel in ("src/shared/flags.py", "src/shared/forks/flags_www.py"):
        assert not any(v.type in ("duplication", "duplicate_content") for v in guard.check_file(rel).violations)
    assert any(v.type == "test_presence" for v in guard.check_file("src/shared/forks/flags_www.py").violations)
    once = guard.check_file("scripts/once.py")
    assert not any(v.type == "test_presence" for v in once.violations)
    assert once.skipped_checks[-1] == "test_presence (file exempt from this check: one-off scripts, tested by hand)"
