"""`headrace check --base <ref>` and the findings that concern more than one file (designer's answer A4.2: a cycle or a
layer violation is reported when it involves at least one changed file). A finding is shown when the file check <dir>
gives it to is a changed file that is there: a layer violation is the importing file's, a project finding of the r
section its file's, and a dependency cycle the changes since the revision close is reported by --base, never by check
without it (README, bullet "Changed files"; design-cycle-followups.md, part 1).
For a layer violation, "involves" means the importing file (the lead's ruling, triage st-03): that of an unchanged
file importing a changed file is not shown. Real repositories under tmp_path.

Each docstring of a passing test names the mutant run against the implementation (killed, then restored byte for
byte).
"""
import json
import subprocess

import pytest

from conformance.entry_calls import cli

LAYERS = """layers:
  - name: views
    pattern: "app/views/**"
    forbidden_dependencies: [repos]
  - name: repos
    pattern: "app/repos/**"
test_presence:
  enabled: false
"""
PAGE = "from app.repos import store\n\n\ndef page():\n    return store\n"
LAYERED = {"pyproject.toml": "", ".headrace/rules.yaml": LAYERS, "app/__init__.py": "", "app/views/__init__.py": "",
           "app/repos/__init__.py": "", "app/views/page.py": PAGE, "app/repos/store.py": "def get():\n    return 1\n"}
FORBIDDEN = "dependency from the 'views' layer on the 'repos' layer is forbidden"
# A file cycle and a layer cycle, both closed by a change of store.py (dependency_cycles.layers on)
CYCLE_RULES = LAYERS.replace("    forbidden_dependencies: [repos]\n", "") + "dependency_cycles:\n  layers: true\n"
CLOSING = "from app.views import page\n\n\ndef get():\n    return page\n"
R_RULES = "r:\n  entry_points: [run.R]\n  require: {renv_lock: true, gitignored: ['output/']}\ntest_presence:\n  enabled: false\n"
R_PROJECT = {".headrace/rules.yaml": R_RULES, "run.R": "x <- 1\n", "R/helpers.R": "clean_data <- function(df) {\n  df\n}\n",
             "renv.lock": "{}\n", ".gitignore": "output/\n"}


def _git(root, *argv):
    subprocess.run(["git", "-C", str(root), *argv], check=True, capture_output=True, text=True)


@pytest.fixture
def make_repo(tmp_path, monkeypatch):
    """A git repository of the files, committed; git reads no configuration of the user's"""
    empty = tmp_path / "empty.gitconfig"
    empty.write_text("", encoding="utf-8")
    for key, value in {"GIT_CONFIG_GLOBAL": str(empty), "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "t",
                       "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t",
                       "GIT_COMMITTER_EMAIL": "t@example.invalid"}.items():
        monkeypatch.setenv(key, value)

    def make(files):
        root = tmp_path / "repo"
        _write(root, files)
        _git(tmp_path, "init", "-q", str(root))
        _git(root, "add", "-A")
        _git(root, "commit", "-qm", "first")
        return root
    return make


def _write(root, files):
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")


def _findings(root, *argv):
    """{file: [(type, message), ...]} of check . --format json, with argv"""
    found = {}
    for v in json.loads(cli(root, "check", ".", *argv, "--format", "json")[1])["violations"]:
        found.setdefault(v["file"], []).append((v["type"], v["message"]))
    return found


def _layer(found, rel):
    return [message for kind, message in found.get(rel, []) if kind == "dependency" and message.startswith(FORBIDDEN)]


def test_a_layer_violation_is_reported_when_the_importing_file_changed(make_repo):
    """The violation is the importing file's, as check <dir> gives it. Mutant: BaseSelection.keeps asks the deleted
    files in place of the changed ones"""
    root = make_repo(LAYERED)
    _write(root, {"app/views/page.py": PAGE + "\nVALUE = 1\n"})
    based = _layer(_findings(root, "--base", "HEAD"), "app/views/page.py")
    assert len(based) == 1 and based == _layer(_findings(root), "app/views/page.py")


def test_an_unchanged_importing_files_layer_violation_is_not_shown(make_repo):
    """A change of the imported file store.py: check <dir> gives page.py's violation, --base checks store.py alone
    and gives the violation on no file, as the importing file did not change (A4.2's "involves at least one changed
    file" read as the importing file: the lead's ruling, triage st-03, told to the designer as information; the
    superset, either end changed, would add results of unchanged files). Mutant: the superset in check's directory
    run (cli_commands.py: the unchanged files checked too, and a result kept when it holds a forbidden-dependency
    violation)"""
    root = make_repo(LAYERED)
    _write(root, {"app/repos/store.py": "def get():\n    return 2\n"})
    assert len(_layer(_findings(root), "app/views/page.py")) == 1
    data = json.loads(cli(root, "check", ".", "--base", "HEAD", "--format", "json")[1])
    assert data["base"] == {"revision": "HEAD", "files": 1}
    assert [v for v in data["violations"] if v["message"].startswith(FORBIDDEN)] == []


def _cycles(found):
    return [item for items in found.values() for item in items if item[0] == "dependency_cycle"]


def test_check_without_base_reports_no_dependency_cycle(make_repo):
    """A change of store.py closes a file cycle and a layer cycle: check of the files on disk compares nothing with
    the change, so it gives none. Mutant: map_with hands back an empty before-graph for a file on disk (check then
    reports the cycle)"""
    root = make_repo({**LAYERED, ".headrace/rules.yaml": CYCLE_RULES})
    _write(root, {"app/repos/store.py": CLOSING})
    assert _cycles(_findings(root)) == []


def test_a_cycle_through_a_changed_file_is_reported(make_repo):
    """A change of store.py closes a file cycle and a layer cycle: check --base reports the newly closed cycles (part
    1 of design-cycle-followups.md; A4.2). Whether A4.2 also reports an existing cycle through a file that changed for
    another reason is a question for the designer; its test waits for the answer"""
    root = make_repo({**LAYERED, ".headrace/rules.yaml": CYCLE_RULES})
    _write(root, {"app/repos/store.py": CLOSING})
    assert _cycles(_findings(root, "--base", "HEAD"))


def test_a_project_finding_of_the_r_section_is_shown_when_its_file_changed_and_is_there(make_repo):
    """renv.lock and the entry point run.R deleted, .gitignore changed so that output/ is no longer ignored: check
    <dir> gives the three findings, --base the one of .gitignore alone (a deleted file is not shown). Mutant:
    BaseSelection.keeps also true for the deleted files"""
    root = make_repo(R_PROJECT)
    (root / "renv.lock").unlink()
    (root / "run.R").unlink()
    _write(root, {".gitignore": "other/\n"})
    assert {"renv.lock", "run.R", ".gitignore"} <= set(_findings(root))
    assert sorted(_findings(root, "--base", "HEAD")) == [".gitignore"]
