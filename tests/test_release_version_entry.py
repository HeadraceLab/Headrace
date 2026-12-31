"""The precision of the release's announcement (tests/conformance/announced.json, the entry release-0.1.0-version):
the version Headrace reports moves from 0.1.3 to 0.1.0 in three outputs of the conformance projects (the SARIF driver's
`version` of `check --format sarif`, the line `Headrace <version> (<root>)` of `rules check` in text and in JSON) and in
one output of the identity harness (`rules.out`, the JSON of `rules check`, where the package directory reads
`<SRC>/headrace`), and the entry allows exactly that change of those lines: no other key, no other word of the message,
no version other than 0.1.0. The entry is read through conformance.announced.entry_or_skip (merge-to-main empties
announced.json, so on main the test skips)."""
from conformance import announced

# The real pairs: scripts/outputs_diff.py from main before the release (967b6afd) to the release, 66 outputs in each
# environment, 22 of each form; and the 84 copies of rules.out of the identity harness that hold the line
PAIRS = {
    "check sarif": ('          "version": "0.1.3",', '          "version": "0.1.0",'),
    "rules check": ("info: Headrace 0.1.3 (<root>)", "info: Headrace 0.1.0 (<root>)"),
    "rules check json": ('    "message": "Headrace 0.1.3 (<root>)",', '    "message": "Headrace 0.1.0 (<root>)",'),
    "harness rules.out": ('  "message": "Headrace 0.1.3 (<SRC>/headrace)"', '  "message": "Headrace 0.1.0 (<SRC>/headrace)"'),
}


def _stray(before: str, after: str) -> list:
    entry = announced.entry_or_skip("release-0.1.0-version")
    return announced.stray_lines(before + "\n", after + "\n", [entry])


def test_the_entry_allows_the_real_pairs_of_lines():
    for name, (old, new) in PAIRS.items():
        assert _stray(old, new) == [], name


def test_the_entry_allows_no_other_change_of_those_lines():
    """A pair whose new line names another version, another key, another word of the message or another indent, and
    a pair whose old line is not 0.1.3, are each stray"""
    for name, (old, new) in PAIRS.items():
        assert _stray(old, new.replace("0.1.0", "0.1.4")) != [], name
        assert _stray(old.replace("0.1.3", "0.1.2"), new) != [], name
        assert _stray(old, new.replace("Headrace", "Lumex").replace('"version"', '"versions"')) != [], name
        assert _stray(old, " " + new) != [], name
        assert _stray(old, new + " ") != [], name


def test_the_entry_names_the_outputs_of_both_readers():
    entry = announced.entry_or_skip("release-0.1.0-version")
    assert entry["outputs"] == ["*|other|check sarif", "*|other|rules check", "*|other|rules check json"]
    assert entry["harness_outputs"] == ["*/*/rules.out"]
