"""rule_id and rule_source where the review of the build found them unpinned (review of feat/rule-source, M1, L2, N1):
the entry a finding names travels as data, so an id or a layer name holding brackets, blanks, quotes or dots names
its own source; each choice of ruling S-a between two keys; and ruling S-b as refined (an overrides entry that sets
only the level is named by the suffix, the limit by rule_source)."""
import json

import pytest

from cycle_commits import committed, git, git_env, run  # noqa: F401  (git_env: the fixture)
from headrace import Headrace
from test_cli_cycles import _close

SHARED = ".headrace/rules.yaml"
FAMILY = ".headrace/rules.yaml: languages.python"
FAMILY_FILE = ".headrace/rules.python.yaml"


def _project(tmp_path, rules, files, family_files=None):
    (tmp_path / ".headrace").mkdir(parents=True, exist_ok=True)
    (tmp_path / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    for family, text in (family_files or {}).items():
        (tmp_path / ".headrace" / f"rules.{family}.yaml").write_text(text, encoding="utf-8")
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding="utf-8")
    return tmp_path


def _rules(root, path, kind):
    return sorted((v.__dict__.get("rule_id"), v.__dict__.get("rule_source"))
                  for v in Headrace(str(root)).check_file(path).violations if v.type == kind)


# ---------- M1: the entry of a list travels as data ----------

IDS = ["no-print[debug]", "x]y", "a[b", "a b", "it's", "a.b", "[]"]


def _custom(entry_id):
    return f"    - id: {json.dumps(entry_id)}\n      regex: 'print\\('\n"


@pytest.mark.parametrize("entry_id", IDS)
def test_a_custom_pattern_of_the_shared_file_names_it_whatever_its_id_holds(tmp_path, entry_id):
    root = _project(tmp_path, "layers: []\nforbidden_patterns:\n  custom:\n" + _custom(entry_id),
                    {"src/a.py": "print(1)\n"})
    assert _rules(root, "src/a.py", "pattern") == [(f"forbidden_patterns.custom[{entry_id}]", SHARED)]


@pytest.mark.parametrize("entry_id", IDS)
def test_a_custom_pattern_of_a_languages_section_names_it_whatever_its_id_holds(tmp_path, entry_id):
    root = _project(tmp_path, "layers: []\nlanguages:\n  python:\n    forbidden_patterns:\n      custom:\n"
                    + _custom(entry_id).replace("    ", "        ", 1).replace("\n      regex", "\n          regex"),
                    {"src/a.py": "print(1)\n"})
    assert _rules(root, "src/a.py", "pattern") == [(f"forbidden_patterns.custom[{entry_id}]", FAMILY)]


@pytest.mark.parametrize("entry_id", IDS)
def test_a_custom_pattern_overridden_by_id_in_a_family_file_names_the_file(tmp_path, entry_id):
    shared = "layers: []\nforbidden_patterns:\n  custom:\n" + _custom(entry_id)
    family = "forbidden_patterns:\n  custom:\n" + _custom(entry_id).replace("    -", "  -").replace("      re", "    re")
    root = _project(tmp_path, shared, {"src/a.py": "print(1)\n"}, {"python": family})
    assert _rules(root, "src/a.py", "pattern") == [(f"forbidden_patterns.custom[{entry_id}]", FAMILY_FILE)]


@pytest.mark.parametrize("name", ["v]iews", "v[iews", "vi ews", "vi'ews", "vi.ews"])
def test_a_layer_pair_names_its_layers_whatever_their_names_hold(tmp_path, name):
    rules = (f"layers:\n  - name: {json.dumps(name)}\n    pattern: 'src/views/**'\n    forbidden_dependencies: "
             f"[{json.dumps(name + ']r')}]\n  - name: {json.dumps(name + ']r')}\n    pattern: 'src/repositories/**'\n")
    root = _project(tmp_path, rules, {"src/repositories/store.py": "def load():\n    return 1\n",
                                      "src/views/show.py": "from src.repositories.store import load\n\n\n"
                                                           "def show():\n    return load()\n"})
    assert _rules(root, "src/views/show.py", "dependency") == [
        (f"layers[{name}].forbidden_dependencies[{name}]r]", SHARED)]


def test_a_package_entry_with_a_dot_names_its_entry(tmp_path):
    rules = ("layers:\n  - name: 'v]x'\n    pattern: 'src/**'\n    forbidden_packages: ['os.path']\n"
             "forbidden_packages: ['xml.dom']\n")
    root = _project(tmp_path, rules, {"src/a.py": "import os.path\nimport xml.dom\n\nVALUE = (os, xml)\n"})
    assert _rules(root, "src/a.py", "dependency") == [("forbidden_packages[xml.dom]", SHARED),
                                                      ("layers[v]x].forbidden_packages[os.path]", SHARED)]


# ---------- L2: each choice of ruling S-a between two keys ----------

def test_a_layer_cycle_names_dependency_cycles_layers(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    layers = ("layers:\n  - name: low\n    pattern: app/alpha.py\n  - name: high\n    pattern: app/beta.py\n"
              "dependency_cycles:\n  layers: true\n")
    repo = committed(tmp_path / "repo", "python", {"alpha": [], "beta": ["alpha"]}, layers)
    _close(repo)
    git(repo, "add", "-A")
    found = json.loads(run(monkeypatch, capsys, repo, "check", ".", "--base", "HEAD", "--format", "json")[1])
    cycles = sorted(("between layers" in v["message"], v["rule_id"], v["rule_source"]) for v in found["violations"]
                    if v["type"] == "dependency_cycle")
    assert cycles == [(False, "dependency_cycles.enabled", "built-in defaults"),
                      (True, "dependency_cycles.layers", SHARED)]


_R = {"DESCRIPTION": "Package: demo\nVersion: 0.1\n"}


def _r_rules(tmp_path, rules, files):
    return _project(tmp_path, "language: r\nr:\n" + rules, {**_R, **files})


def test_a_write_into_a_read_only_directory_names_r_read_only_under_a_side_effects_entry(tmp_path):
    root = _r_rules(tmp_path, "  side_effects:\n    - paths: ['R/**']\n      scope: anywhere\n  read_only: ['data/**']\n",
                    {"R/w.R": "dump_it <- function(d) {\n  write.csv(d, 'data/out.csv')\n}\n"})
    assert _rules(root, "R/w.R", "side_effect") == [("r.read_only", SHARED)]


def test_a_closure_write_names_r_closure_writes(tmp_path):
    root = _r_rules(tmp_path, "  closure_writes: true\n",
                    {"R/c.R": "make <- function() {\n  n <- 0\n  function() n <<- n + 1\n}\n"})
    (root / ".headrace" / "rules.yaml").write_text((root / ".headrace" / "rules.yaml").read_text(encoding="utf-8")
                                                 + "forbidden_patterns:\n  dangerous_calls: true\n", encoding="utf-8")
    assert _rules(root, "R/c.R", "pattern") == [("r.closure_writes", SHARED)]


def test_a_numbered_r_file_names_r_numbered_files(tmp_path):
    root = _r_rules(tmp_path, "  numbered_files: ['analysis/**']\n",
                    {"analysis/02_clean.R": "clean_up <- function() {\n  1\n}\n"})
    assert ("r.numbered_files", SHARED) in _rules(root, "analysis/02_clean.R", "naming")


def test_top_level_statements_name_r_top_level(tmp_path):
    root = _r_rules(tmp_path, "  top_level:\n    - paths: ['analysis/**']\n      max_ratio: 0.0\n"
                              "  entry_points: [run.R]\n",
                    {"run.R": "main <- function() {\n  1\n}\n", "analysis/load.R": "raw <- read.csv('in.csv')\n"})
    assert ("r.top_level", SHARED) in _rules(root, "analysis/load.R", "script_structure")


def test_a_file_the_projects_patterns_judge_names_test_presence_patterns(tmp_path):
    root = _project(tmp_path, "layers: []\ntest_presence:\n  patterns: ['tests/test_{stem}.py']\n",
                    {"src/a.py": "def f():\n    return 1\n"})
    assert _rules(root, "src/a.py", "test_presence") == [("test_presence.patterns", SHARED)]


# ---------- N1: ruling S-b refined ----------

def test_an_entry_that_sets_only_the_level_is_named_by_the_suffix_and_the_limit_by_rule_source(tmp_path):
    root = _project(tmp_path, "layers: []\nsize:\n  max_function_lines: 3\noverrides:\n  - pattern: 'src/big.py'\n"
                              "    severity: error\n", {"src/big.py": "def f():\n" + "    x = 1\n" * 6})
    found = [v for v in Headrace(str(root)).check_file("src/big.py").violations if v.type == "size"]
    assert [(v.message.endswith("; set by overrides 'src/big.py'"), v.severity, v.rule_id, v.rule_source)
            for v in found] == [(True, "error", "size.max_function_lines", SHARED)]


@pytest.mark.parametrize("entry_id", IDS)
def test_a_shared_custom_pattern_beside_a_familys_own_list_names_the_shared_file(tmp_path, entry_id):
    """The family's list holds another id: the source of the list is the family's, the entry in effect the shared
    file's (ruling S8), whatever the id holds"""
    shared = "layers: []\nforbidden_patterns:\n  custom:\n" + _custom(entry_id)
    family = "forbidden_patterns:\n  custom:\n  - id: other\n    regex: 'zzz'\n"
    root = _project(tmp_path, shared, {"src/a.py": "print(1)\n"}, {"python": family})
    assert _rules(root, "src/a.py", "pattern") == [(f"forbidden_patterns.custom[{entry_id}]", SHARED)]
