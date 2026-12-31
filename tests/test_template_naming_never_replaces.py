"""A template's naming never replaces an inferred or a configured style (design H1): of a template's naming only the
styles it names for keys neither the rules file nor the inference decided are written (config_infer.generate_rules).
Since strict and relaxed name no style (the designer's answer 4.5 of 2026-11-29), the templates that name styles are
the language standards python_standard and javascript_standard; the review of designer10-small found the rule held by no
test any more (the mutant that writes every style of the template survived)."""
from pathlib import Path

from headrace.config import ConfigManager


def _write(root: Path, files) -> Path:
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def test_an_inferred_style_stays_and_a_key_nothing_decided_takes_the_template_s(tmp_path):
    files = {"DESCRIPTION": "Package: app\n"}
    for i in range(6):
        files[f"R/m{i}.R"] = f"renderPart{i} <- function(x) x\nappState{i} <- reactiveVal(0)\n"
    root = _write(tmp_path, files)
    plain = ConfigManager(root, language="r").generate_rules()["naming"]
    assert plain["functions"] == "camelCase" and "constants" not in plain  # inferred; constants not decided
    naming = ConfigManager(root, language="r").generate_rules(template="python_standard")["naming"]
    assert naming == dict(plain, constants="UPPER_SNAKE_CASE"), naming


def test_a_configured_style_stays(tmp_path):
    root = _write(tmp_path, {"pyproject.toml": "[project]\nname = 'app'\n", "app/a.py": "def run():\n    return 1\n",
                             ".headrace/rules.yaml": "naming:\n  functions: camelCase\n"})
    naming = ConfigManager(root).generate_rules(template="python_standard")["naming"]
    assert naming["functions"] == "camelCase", naming
    assert naming["constants"] == "UPPER_SNAKE_CASE"
