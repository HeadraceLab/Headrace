"""The candidates of a template at the edges of init and in the MCP tool (stream init-candidates; the brief's tests 9 and
10; the rules carried from the first build): the standard error of init --template django equals that of
--no-proposals; a refused template exits 2 and measures nothing (the engine refuses before any proposal, so this test
holds the order and no mutant of this stream reaches it); a rules file that cannot be loaded gives no proposal; init
--force over hand-written exemptions proposes as for a new file; the MCP tool generate_rules with template django
returns the item. A second init computes nothing: held by tests/test_init_notes_second_run.py (main's), not here (the
review: a spy on the proposals cannot see it). Each test names the mutant it kills."""
import os
import subprocess
import sys

from headrace import Headrace, cli
from headrace import config_proposals
from proposal_projects import make_framework_project, write
from test_cli_init_families import controlled_path  # noqa: F401  (autouse: init's last lines do not depend on the host)
from test_init_proposals_trial import run

SOURCE = os.path.dirname(os.path.dirname(os.path.abspath(cli.__file__)))
PARTS = ("manage", "migration", "own_finding")


def _stderr(root, *flags):
    env = dict(os.environ, PYTHONPATH=SOURCE, PYTHONWARNINGS="", PYTHONDONTWRITEBYTECODE="1")
    done = subprocess.run([sys.executable, "-m", "headrace", "init", "--template", "django", *flags, str(root)],
                          env=env, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    return done.stderr.replace(str(root), "<root>").splitlines()


def test_the_measurement_adds_nothing_to_standard_error(tmp_path):
    """A Python file with an invalid escape in a migration (a warning when it is parsed) and a template layer that
    matches no file (a warning of the measuring guard). Mutant: the measurement outside the silent block"""
    roots = []
    for label in ("with", "without"):
        root = make_framework_project(tmp_path / label, "django", PARTS)
        write(root, "shop/migrations/0002_pattern.py", 'PATTERN = "\\d+"\n')
        roots.append(root)
    assert _stderr(roots[0]) == _stderr(roots[1], "--no-proposals")


def _spied(monkeypatch):
    calls = []
    real = config_proposals.propose
    monkeypatch.setattr(config_proposals, "propose", lambda *args, **kwargs: calls.append(1) or real(*args, **kwargs))
    return calls


def test_a_refused_template_exits_2_and_measures_nothing(tmp_path, monkeypatch, capsys):
    """Mutant: the proposals measured before the template is refused"""
    calls = _spied(monkeypatch)
    root = make_framework_project(tmp_path / "p", "django", PARTS)
    assert run(monkeypatch, capsys, "init", "--template", "go_standard", str(root))[0] == 2
    assert calls == [] and not (root / ".headrace" / "rules.yaml").exists()


def test_a_rules_file_that_cannot_be_loaded_gives_no_candidate(tmp_path):
    """Mutant: the candidates proposed while no key of the file can be known as held"""
    root = make_framework_project(tmp_path / "p", "django", PARTS)
    write(root, ".headrace/rules.yaml", "exemptions: [\n")
    answer = Headrace(str(root)).generate_rules(template="django")
    assert "proposals" not in answer and "exemptions" not in answer


def test_force_over_hand_written_exemptions_proposes_as_for_a_new_file(tmp_path, monkeypatch, capsys):
    """init reads no rules file when it writes one: the kept file's exemptions do not count (ruling 12; the first
    build's named case). Mutant: the kept file's keys taken as held"""
    root = make_framework_project(tmp_path / "p", "django", PARTS)
    write(root, ".headrace/rules.yaml", "exemptions:\n- pattern: shop/views.py\n  reason: kept by hand\n")
    assert run(monkeypatch, capsys, "init", "--template", "django", "--force", str(root))[0] == 0
    text = (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8")
    assert "- pattern: manage.py\n  reason: no test file expected (django)" in text and "kept by hand" not in text


def test_the_tool_returns_the_candidates_item(tmp_path):
    """Mutant: the tool's template not passed on to the proposals"""
    from headrace.tools.refactor_tools import GenerateRulesTool
    guard = Headrace(str(make_framework_project(tmp_path / "p", "django", PARTS)))
    answer = GenerateRulesTool().execute_tool(guard, {"template": "django"})
    assert [item["proposal"] for item in answer["proposals"]] == ["template_candidates"]
    assert [entry["pattern"] for entry in answer["exemptions"]] == ["**/migrations/**", "manage.py"]
    assert "proposals" not in GenerateRulesTool().execute_tool(guard, {"template": "django", "proposals": False})
