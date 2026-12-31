"""The built-in default layers that match no file of the project (claims op-06 and wo-17 of 2026-11-20): with no
rules file, the default layers (src/views/** and the rest) match no file of most projects, and the layer check of
each file only said "the file matches no layer". The skip note, the directory note of check and the MCP instructions
now say that the default layers match no file of this project and point to headrace init. A project with its own rules
file, or with files in a default layer, sees the notes it saw before.
"""
import json
import sys
from pathlib import Path

import pytest

from headrace import Headrace, cli
from headrace.mcp_server import server_instructions

PLAIN_NOTE = "layer dependencies (the file matches no layer)"
DEFAULT_NOTE = ("layer dependencies (the file matches no layer, and the built-in default layers match no file of "
                "this project; run headrace init to write layers for it)")
INSTRUCTION = ("None of these built-in default layers matches a file of this project, so no layer rule applies; run "
               "headrace init to write layers for it.")
FLAT = {
    "pyproject.toml": "[project]\nname = 'flat'\n",
    "app/main.py": "from core import engine\n\n\ndef run():\n    return engine.go()\n",
    "core/engine.py": "def go():\n    return 1\n",
    "core/__init__.py": "",
    "app/__init__.py": "",
}
RULES = "layers:\n  - name: app\n    pattern: 'app/**'\n    forbidden_dependencies: []\n"


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def test_the_note_says_the_default_layers_match_no_file(tmp_path):
    """No rules file and no file in a default layer: the note points to headrace init"""
    root = _write(tmp_path, FLAT)
    skipped = Headrace(str(root)).check_file("core/engine.py").skipped_checks
    assert DEFAULT_NOTE in skipped and PLAIN_NOTE not in skipped


def test_a_project_with_its_own_rules_file_keeps_the_plain_note(tmp_path):
    root = _write(tmp_path, {**FLAT, ".headrace/rules.yaml": RULES})
    skipped = Headrace(str(root)).check_file("core/engine.py").skipped_checks
    assert PLAIN_NOTE in skipped and DEFAULT_NOTE not in skipped


def test_a_project_with_a_file_in_a_default_layer_keeps_the_plain_note(tmp_path):
    root = _write(tmp_path, {**FLAT, "src/models/item.py": "def make():\n    return 1\n"})
    skipped = Headrace(str(root)).check_file("core/engine.py").skipped_checks
    assert PLAIN_NOTE in skipped and DEFAULT_NOTE not in skipped


def test_the_directory_note_of_check_points_to_init(tmp_path, monkeypatch, capsys):
    root = _write(tmp_path, FLAT)
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", ".", "--format", "json"])
    cli.main()
    data = json.loads(capsys.readouterr().out)
    notes = [note for note in data["skipped_checks"] if note.startswith("layer dependencies")]
    assert notes == ["layer dependencies: 4 files match no layer (app/__init__.py, app/main.py, core/__init__.py, "
                     "...); the built-in default layers match no file of this project; run headrace init to write "
                     "layers for it"]


def test_the_instructions_say_the_default_layers_match_no_file(tmp_path):
    root = _write(tmp_path, FLAT)
    lines = server_instructions(Headrace(str(root))).splitlines()
    assert lines[3] == INSTRUCTION  # after the rules sentence, the sentence that rules files are written by hand, the layers


def test_the_instructions_stay_as_they_were_when_a_default_layer_has_a_directory(tmp_path):
    root = _write(tmp_path, {**FLAT, "src/services/pay.py": "def pay():\n    return 1\n"})
    assert INSTRUCTION not in server_instructions(Headrace(str(root)))


def test_the_instructions_stay_as_they_were_with_a_rules_file(tmp_path):
    root = _write(tmp_path, {**FLAT, ".headrace/rules.yaml": RULES})
    assert INSTRUCTION not in server_instructions(Headrace(str(root)))


def test_the_documents_give_the_note_and_the_sentence():
    """GUIDE, CONFIG.md and docs/API.md give the note; GUIDE and docs/API.md the sentence of the instructions"""
    root = Path(__file__).resolve().parent.parent
    texts = {name: (root / name).read_text(encoding="utf-8") for name in ("docs/GUIDE.md", "CONFIG.md", "docs/API.md")}
    for name, text in texts.items():
        assert DEFAULT_NOTE in text, name
    for name in ("docs/GUIDE.md", "docs/API.md"):
        assert INSTRUCTION in texts[name], name


@pytest.mark.parametrize("extra, unmatched", [
    pytest.param({"src/views/": None}, True, id="empty-directory"),
    pytest.param({"src/views/README.md": "# Views\n", "src/views/logo.svg": "<svg/>\n"}, True, id="no-source-file"),
    pytest.param({".gitignore": "src/views/\n", "src/views/page.py": "x = 1\n"}, True, id="ignored-by-gitignore"),
    pytest.param({"src/views/page.py": "x = 1\n"}, False, id="a-source-file"),
    pytest.param({"src/views/deep/er/page.py": "x = 1\n"}, False, id="a-source-file-deeper"),
    pytest.param({"src/Views/page.py": "x = 1\n"}, True, id="a-directory-in-another-case"),
    pytest.param({"src/views/node_modules/x.py": "x = 1\n"}, True, id="a-skipped-directory"),
    pytest.param({"src/views/node_modules/x.py": "x = 1\n", "src/models/m.py": "x = 1\n"}, False,
                 id="another-layer"),
])
def test_the_instructions_decide_as_the_skip_note(tmp_path, extra, unmatched):
    """Low finding on fix/designer-b: the instructions decided from directory names and the skip note from the scanned
    files, so an empty or non-source src/views made them disagree. Planted change: the instructions decide from
    directory names again"""
    root = _write(tmp_path, {rel: text for rel, text in {**FLAT, **extra}.items() if text is not None})
    for rel, text in extra.items():
        if text is None:
            (root / rel).mkdir(parents=True)
    guard = Headrace(str(root))
    assert (INSTRUCTION in server_instructions(guard)) is unmatched
    skipped = guard.check_file("core/engine.py").skipped_checks
    assert (DEFAULT_NOTE in skipped) is unmatched


# AZL-56 (review of fix/azl-56-skipped-checks-state): the note follows the scan results of each call, on a reused
# object as on a fresh one; skipped_checks reads them always, as the check it makes does
ENGINE = "def go():\n    return 1\n"


def test_a_reused_object_follows_a_file_added_to_a_default_layer(tmp_path):
    """Mutant: the memo of the default layers answers without checking that the scanned files are the same"""
    root = _write(tmp_path, FLAT)
    guard = Headrace(str(root))
    assert DEFAULT_NOTE in guard.skipped_checks("core/engine.py", ENGINE)
    _write(root, {"src/models/item.py": "x = 1\n"})
    assert PLAIN_NOTE in guard.skipped_checks("core/engine.py", ENGINE)
    assert PLAIN_NOTE in guard.check_new_code("core/engine.py", ENGINE).skipped_checks


def test_a_check_whose_scan_has_no_files_answers_as_a_fresh_object(tmp_path):
    """Mutant: scan results without files keep the answer of an earlier scan"""
    root = _write(tmp_path, FLAT)
    guard = Headrace(str(root))
    assert DEFAULT_NOTE in guard.check_file("core/engine.py").skipped_checks
    for rel in FLAT:
        if rel.endswith(".py"):
            (root / rel).unlink()
    fresh = Headrace(str(root)).check_new_code("core/engine.py", ENGINE).skipped_checks
    assert guard.check_new_code("core/engine.py", ENGINE).skipped_checks == fresh
    assert PLAIN_NOTE in fresh


@pytest.mark.parametrize("no_body_check", [
    pytest.param("duplication:\n  content:\n    enabled: false\n", id="the duplicate body check off"),
    pytest.param("exemptions:\n  - pattern: core/engine.py\n    reason: x\n    checks: [duplicate_content]\n",
                 id="the file exempt from it"),
])
def test_skipped_checks_scans_whatever_its_notes_depend_on(tmp_path, no_body_check):
    """The list makes the check, which always reads the scan results (the designer's answer I2 (a) of 2026-12-25). Before, it
    read them only where a note depended on them, and what the scan had recorded was missing from it"""
    root = _write(tmp_path, {**FLAT, ".headrace/rules.yaml": RULES + no_body_check})
    assert PLAIN_NOTE in Headrace(str(root)).skipped_checks("core/engine.py", ENGINE)
    assert (root / ".headrace" / "cache").exists()


def test_skipped_checks_scans_for_a_python_file_the_duplicate_body_check_reads(tmp_path):
    """The twin (k13l1b-x1): the scan is read for the file, by whether that check applies to it, not by what the content
    holds. This content has no body long enough to compare, so no cut of a compared file can be named for it; what
    the scan recorded as leaving the dependency edges short is named for it all the same
    (tests/test_unlexed_partner_named.py holds both notes)"""
    root = _write(tmp_path, {**FLAT, ".headrace/rules.yaml": RULES})
    assert PLAIN_NOTE in Headrace(str(root)).skipped_checks("core/engine.py", ENGINE)
    assert (root / ".headrace" / "cache").exists()


def test_the_twin_content_the_scan_cannot_read_reads_the_scan_and_has_its_note(tmp_path, monkeypatch):
    """The dependency cycle step's note of such content depends on the scan (ledger row N-17): a fresh object gives it"""
    from headrace.scanner import ProjectScanner
    original = ProjectScanner._extract_symbols

    def refusing(self, info, content):
        if "REFUSED" in content:
            raise ValueError("refused by the test")
        return original(self, info, content)
    monkeypatch.setattr(ProjectScanner, "_extract_symbols", refusing)
    root = _write(tmp_path, {**FLAT, ".headrace/rules.yaml": RULES})
    notes = Headrace(str(root)).skipped_checks("core/engine.py", ENGINE + "REFUSED = 1\n")
    assert [note for note in notes if note.startswith("core/engine.py: the scan cannot read this content (")], notes
    assert PLAIN_NOTE in notes and (root / ".headrace" / "cache").exists()


def test_a_rules_file_whose_layers_match_no_file_keeps_the_plain_note(tmp_path):
    """Mutant: the default-layers note without the test that the layers are the built-in defaults"""
    rules = "layers:\n  - name: web\n    pattern: 'web/**'\n    forbidden_dependencies: []\n"
    root = _write(tmp_path, {**FLAT, ".headrace/rules.yaml": rules})
    skipped = Headrace(str(root)).check_file("core/engine.py").skipped_checks
    assert PLAIN_NOTE in skipped and DEFAULT_NOTE not in skipped
