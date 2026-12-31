"""cli_init_proposals: the comment helper and the review step that counts the proposals (stream init-paths)."""
from headrace.cli_init_proposals import comment_above_key, counted_review_step


def test_a_comment_goes_above_a_key_at_any_depth():
    text = "naming:\n  files: x\n  override_bases:\n  - a\nexemptions:\n- pattern: p\n"
    assert comment_above_key(text, ("naming", "override_bases"), "  # c\n") == (
        "naming:\n  files: x\n  # c\n  override_bases:\n  - a\nexemptions:\n- pattern: p\n")
    assert comment_above_key(text, ("exemptions",), "# e\n").endswith("# e\nexemptions:\n- pattern: p\n")


def test_the_review_step_counts_the_proposals():
    steps = ("next steps:", "  - review the layers in .headrace/rules.yaml, then run headrace rules check", "  - commit")
    assert counted_review_step(steps, 2)[1] == ("  - review the layers and the 2 proposals in .headrace/rules.yaml, then "
                                                "run headrace rules check")
    assert counted_review_step(steps, 0) == steps
