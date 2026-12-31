"""Ruling W30 narrowed after the review of wave 2 (item 1): a nested root is taken only for a linked worktree of the
outer project's own repository, proved by Git's two files (the checkout's .git file names a directory under the outer
git directory's worktrees/, whose gitdir file names that .git file back). Every other .git entry below the project
answers as on main 6cb3bd28, byte for byte: a submodule, a nested repository, an empty or broken .git file, a .git
file naming a directory outside the outer git directory (also one whose gitdir file names it back), one whose named
directory does not name it back, a real linked worktree of another repository (pinned on main f924e98e), and .git
entries planted in .github/ and src/ or a clone under .venv/src/ (the review's W1 and M2)."""
import hashlib
import json

import pytest

from _mcp_client import close_all
from _nested_session import SESSIONS, TOOLS, Session, arguments, as_before_points
from _nested_tree import BAD, NESTED_REPOS, VIEW, build, git, rules

# The mark and recommendation check_dependency gives a source left unchecked since W30 item 2 and follow-up (a)
_MAIN_RECOMMENDATION = "the dependency follows the layer rules"


@pytest.fixture(autouse=True)
def _servers_end():
    yield
    close_all()


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _submodule(outer, base):
    source = base / "subsource"
    _write(source / "README.txt", "x\n")
    git(source, "init", "-q")
    git(source, "add", "-A")
    git(source, "commit", "-qm", "s")
    git(outer, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(source), "modsub")
    return "modsub/src/views/bad.py"


def _elsewhere(outer, base):
    (base / "elsewhere").mkdir()
    git(base / "elsewhere", "init", "-q")
    _write(outer / "outside/.git", f"gitdir: {base / 'elsewhere' / '.git'}\n")
    return "outside/src/views/bad.py"


def _forged(outer, base):
    """Both files written, but the named directory lies outside the outer git directory's worktrees/"""
    forge = base / "forge"
    _write(forge / "gitdir", f"{outer / 'forged' / '.git'}\n")
    _write(outer / "forged/.git", f"gitdir: {forge}\n")
    return "forged/src/views/bad.py"


def _other_repository_worktree(outer, base):
    """A real linked worktree of ANOTHER repository, lying inside the project: its .git file names a directory under
    that repository's worktrees/, which names it back, but not under the outer repository's (recheck R3)"""
    other = base / "other"
    _write(other / "README.txt", "x\n")
    git(other, "init", "-q")
    git(other, "add", "-A")
    git(other, "commit", "-qm", "other")
    git(other, "worktree", "add", "-q", "--detach", str(outer / "otherwt"))
    _write(outer / "otherwt/.headrace/rules.yaml", rules(30))
    return "otherwt/src/views/bad.py"


# Each shape: (outer, base) -> the target path, relative to the outer project; its bad file is written there
SHAPES = {
    "submodule": _submodule,
    "nested_repo": lambda outer, base: f"{NESTED_REPOS[0]}/{VIEW}",
    "empty_git_file": lambda outer, base: _write(outer / "plain/.git", "") or "plain/src/views/bad.py",
    "broken_git_file": lambda outer, base: _write(outer / "broken/.git", "no pointer\n") or "broken/src/views/bad.py",
    "gitdir_outside": _elsewhere,
    "forged_outside": _forged,
    "not_named_back": lambda outer, base: _write(outer / "fake/.git", f"gitdir: {outer / '.git/worktrees/wtplain'}\n")
    or "fake/src/views/bad.py",
    "planted_github": lambda outer, base: _write(outer / ".github/.git", "") or ".github/scripts/bad.py",
    "planted_src": lambda outer, base: _write(outer / "src/.git", "") or "src/views/planted.py",
    "venv_clone": lambda outer, base: git((outer / ".venv/src/pkg").mkdir(parents=True) or outer / ".venv/src/pkg",
                                         "init", "-q") or ".venv/src/pkg/pkg/bad.py",
    "other_repository_worktree": _other_repository_worktree,
}
# sha256 of the six answers' texts per shape on main 6cb3bd28 (check_dependency without the mark of a source left
# unchecked and with main's recommendation); the same in both kinds of session. The texts name the rules file's
# directory, so the digests are of main's texts read under the product's name of today (taken again from main's
# own program at a rename, never from the renamed one)
# Taken again from the head of design A (2026-12-12): every answer's thresholds gained range_percent and Python's
# built-in limits (announced in the CHANGELOG)
MAIN = {
    "submodule": "9827e6511364214d2219f464ecd16ec160d19b0df95c2d0f20dcdfcd2c0e290f",
    "nested_repo": "193843a0497140fd630a14e6871b00ae6a6078f7c9dcdb4f0afdf6cfc4a57efc",
    "empty_git_file": "8a038251f475a3402b3472ecc8904717427a798833dece43c4b2c8f0bc0fb133",
    "broken_git_file": "981f0cc25098d361e033f08441bcbf272435caa0333b744d5c604c29d0c7f23c",
    "forged_outside": "e24cfecc35b71b9b3623065462a28b5e114dd31a46d2e76e2616ed2e907970bf",
    "gitdir_outside": "fdb5f8c4d12502988d6c370d55cd8d8dcd9c2f4ab1bf88508b5dda6d3b8afbe0",
    "not_named_back": "b1017ff5b8ffadfe53fa2e0f832726938442386bd4cbfd53999da5a3e38c54fd",
    "planted_github": "da3a623427c8cdc8a53e3bff4c6d2736dd6e4c9640dc268b0163df48dc499c54",
    "planted_src": "5dedc6746b38c393bf5435f62c504faa31d5e4c8d98e0f0753da86038cf3fdba",
    "venv_clone": "606080191634336d5d3e6833fe78f97b98d08b3fbbeb8d594805f95d009adc78",
    # taken on main f924e98e (the integration of wave 2)
    "other_repository_worktree": "f54fc78f6b05a01059862b87e14ffcf33dbafe46c9fbd9cdc8c14ff21b0df096",
}


def _main_form(tool, text):
    """The text as main gave it: check_dependency's answer without the not-checked mark added since, and with the
    answer main gave for a side in no layer (worded since claim op-35 of 2026-11-20)"""
    if tool != "check_dependency":
        return text
    payload = json.loads(text)
    if payload["recommendation"].startswith("no layer dependency rule applies: "):
        payload["recommendation"] = _MAIN_RECOMMENDATION
    if payload.pop("risk_level", None) is not None:
        payload.pop("skipped_checks", None)
        assert payload.pop("summary") == payload["recommendation"]
        payload["recommendation"] = _MAIN_RECOMMENDATION
    return json.dumps(payload, indent=2, ensure_ascii=False)


def _main_wording(text):
    """The text with the test-file finding in main's wording (reworded by W14a, ruling C1 of 2026-11-20) and name,
    and the file-size suggestion in main's words"""
    return text.replace("no test file named after this file was found (the check goes by file name)",
                        "no corresponding test file found").replace(
        "), or name the project's test files in test_presence.patterns", ")").replace(
        "test_presence", "test_coverage").replace(  # the kind's name on main (the designer's answer 32)
        "look at whether the file holds more than one responsibility; if it is one unit, say so in overrides with a "
        "reason", "consider splitting it into several files")  # the file-size sentence (size-words), main's words


def answers(session, outer, path):
    written = path.rsplit("/", 1)[0] + "/pinned_w.py"
    texts = [_main_wording(_main_form(tool, as_before_points(session.text(tool, arguments(tool, path, written=written)))))
             for tool in TOOLS]
    return hashlib.sha256("\n\x00\n".join(texts).encode("utf-8")).hexdigest(), texts


@pytest.mark.parametrize("shape", SHAPES)
@pytest.mark.parametrize("session", SESSIONS)
def test_every_other_git_entry_answers_as_on_main(tmp_path, monkeypatch, session, shape):
    outer = build(tmp_path / "t")
    path = SHAPES[shape](outer, tmp_path / "t")
    _write(outer / path, BAD)
    client = Session(session, outer, monkeypatch, tmp_path / "start")
    digest, texts = answers(client, outer, path)
    client.close()
    assert all('"project_path"' not in text for text in texts)
    assert digest == MAIN[shape], texts
