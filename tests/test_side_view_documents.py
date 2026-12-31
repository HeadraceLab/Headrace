"""What the documents say of the view of a side of git, before any command reads one (the designer's condition 3 of
2026-12-22: letter case and Unicode form taken from git's record of the volume "is written down with its one known blind
spot"; his letters of 2026-12-23 on the narrowing for a key that is not set and on a revision git cannot check out).

What the view does is held by tests/test_views_conform.py, and each sentence here against its rows there: the record's keys
by SPELLINGS under every record of the two keys (test_a_name_folding_could_change_is_answered_by_gits_record_of_the_volume),
the revision by test_a_name_git_refuses_to_check_out_is_not_told_and_every_other_path_is_answered. The blind spot is no row:
it speaks of a volume that is not the one git recorded."""
from pathlib import Path

from headrace import cli_side_view

ROOT = Path(__file__).resolve().parents[1]
KEYS = ("`core.ignorecase`", "`core.precomposeunicode`")
BLIND_SPOT = "A repository moved to a volume whose folding differs from git's record is read by the record."


def _item(document: str, title: str) -> str:
    """The one item of a list of the document that has this title"""
    found = [line for line in (ROOT / document).read_text(encoding="utf-8").splitlines()
             if line.startswith(f"- **{title}**: ")]
    assert len(found) == 1, f"{document}: {len(found)} items named {title}"
    return found[0]


def test_the_readme_says_by_which_record_the_names_of_a_side_are_read_and_the_blind_spot():
    """K1"""
    said = _item("docs/GUIDE.md", "A side of git and the volume's folding")
    assert all(key in said for key in KEYS)
    assert "the names are not compared, never a pass" in said and said.endswith(BLIND_SPOT)


def test_the_readme_says_that_a_revision_git_cannot_check_out_is_read_entry_by_entry():
    """K2"""
    said = _item("docs/GUIDE.md", "A revision git cannot check out")
    assert "a revision git cannot check out at all is read entry by entry" in said
    assert "git 2.54.0 (macOS) and git 2.47.3 (Linux)" in said


def test_the_configuration_says_the_narrowing_for_a_key_that_is_not_set():
    """K3. It says too that no command reads a side: the day one does, READS_A_SIDE of
    tests/test_loader_asks_only_the_view.py grows, and this item with it"""
    said = _item("CONFIG.md", "The letter case of a side of git")
    assert all(key in said for key in KEYS) and BLIND_SPOT in said
    assert "That holds only where the key is set: where it is not set, the record does not say whether the volume folds" in said
    assert "no command reads the rules of a side of git (a revision, or the index) yet" in said
    assert "is not set" in cli_side_view.UNSET_KEY  # the words of the view's own limit
