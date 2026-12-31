"""rule_ui.holds_comments (defragmentation D, the designer's ruling 12 of 2026-12-14: a writer says before it writes a
rules file that holds comments) reads the rules file through the one reader of repository files (line R-C), with the
kind load_config reads the same file with: a link is refused and recorded, a named pipe is refused without being
opened, and the answer is False for every refusal as it was for every read error before."""
import os

import pytest

from headrace.repository_files import LINK, NOT_REGULAR, recorded_refusals
from headrace.rule_ui import holds_comments


def test_a_rules_file_with_a_comment_line_holds_comments(tmp_path):
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text("# kept by hand\nsize:\n  max_file_lines: 9\n", encoding="utf-8")
    assert holds_comments(tmp_path, ".headrace/rules.yaml") is True


def test_a_rules_file_with_crlf_and_an_indented_comment_holds_comments(tmp_path):
    (tmp_path / "rules.yaml").write_bytes(b"size:\r\n  # the team's limit\r\n  max_file_lines: 9\r\n")
    assert holds_comments(tmp_path, "rules.yaml") is True


def test_a_rules_file_without_a_comment_line_or_absent_holds_none(tmp_path):
    (tmp_path / "rules.yaml").write_text("size:\n  max_file_lines: 9  # trailing, not a comment line\n",
                                         encoding="utf-8")
    assert holds_comments(tmp_path, "rules.yaml") is False
    assert holds_comments(tmp_path, "missing.yaml") is False


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="no symbolic links")
def test_a_linked_rules_file_is_refused_by_the_one_reader_and_recorded(tmp_path):
    (tmp_path / "real.yaml").write_text("# a comment\n", encoding="utf-8")
    try:
        os.symlink(tmp_path / "real.yaml", tmp_path / "rules.yaml")
    except OSError:
        pytest.skip("cannot make a symbolic link here")
    with recorded_refusals() as refusals:
        assert holds_comments(tmp_path, "rules.yaml") is False
    assert [(refusal.kind, refusal.rel) for refusal in refusals] == [(LINK, "rules.yaml")]


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no named pipes")
def test_a_rules_file_that_is_a_named_pipe_is_refused_by_the_one_reader_and_recorded(tmp_path):
    os.mkfifo(tmp_path / "rules.yaml")  # refused by its stat, never opened
    with recorded_refusals() as refusals:
        assert holds_comments(tmp_path, "rules.yaml") is False
    assert [(refusal.kind, refusal.rel) for refusal in refusals] == [(NOT_REGULAR, "rules.yaml")]


def _over_the_cap(path):
    """A rules file one byte over the 1 MB the check loads (CONFIG.md: a rules file larger than 1 MB is not loaded)"""
    path.parent.mkdir(parents=True, exist_ok=True)
    line = b"# a comment line of the rules file, repeated\n"
    data = b"size:\n  max_file_lines: 9\n" + line * ((1 << 20) // len(line))
    path.write_bytes(data + b"#" * ((1 << 20) + 1 - len(data)))
    assert path.stat().st_size == (1 << 20) + 1


def test_the_writer_does_not_read_whole_a_rules_file_the_check_refuses_as_too_large(tmp_path):
    """The lead's ruling of 2026-12-17: the kind the writer reads a rules file with (rules_preview) has the 1 MB cap of
    the check's rules_file kind, so a file the check does not load is not read whole for a rewrite either"""
    from headrace.repository_files import FILE_KINDS, TOO_LARGE
    from headrace.rule_ui import RuleConfigError, RuleUI
    assert FILE_KINDS["rules_preview"].cap == FILE_KINDS["rules_file"].cap == 1 << 20
    _over_the_cap(tmp_path / ".headrace" / "rules.yaml")
    with recorded_refusals() as refusals:
        assert holds_comments(tmp_path, ".headrace/rules.yaml") is False
    assert [(refusal.kind, refusal.rel) for refusal in refusals] == [(TOO_LARGE, ".headrace/rules.yaml")]
    with pytest.raises(RuleConfigError, match=r"cannot read \.headrace/rules\.yaml \(.*1048576 bytes"):
        RuleUI(str(tmp_path)).load_config()
    assert RuleUI(str(tmp_path))._family_blocks() == {}
