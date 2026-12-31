"""What the documents say of the one exemption of Headrace's own rules file, held to the file (the designer's answer of
2026-12-06, section 5: "the product's check is switched off for Headrace's own tree in .headrace/rules.yaml, with a reason
that says why (the suite is organised by behaviour, and the reachability test asks the question that fits it)").

The GUIDE, the CHANGELOG's entry "Headrace meets its own rules" and CONTRIBUTING name the exemption and its reason
beside the recorded exceptions to the size limits. The reason they give is read from the rules file, so the record and
the sentences change together. tests/test_self_rules.py holds the entry itself, and the sentences before these are
held by tests/test_self_size.py (GUIDE) and tests/test_self_compliance_docs.py (CHANGELOG, CONTRIBUTING); each
sentence here is held with the end of the one before it, so that it stays where it is."""
import re
from pathlib import Path

import yaml

import _changelog

ROOT = Path(__file__).resolve().parent.parent


def the_exemption() -> tuple:
    """The reason of the rules file's one exemption, which switches the test-file check off for every file, and the
    test that the reason names"""
    entries = yaml.safe_load(ROOT.joinpath(".headrace", "rules.yaml").read_text(encoding="utf-8")).get("exemptions")
    assert isinstance(entries, list) and len(entries) == 1, (
        "the rules file records one exemption, the test-file check's, with its reason: change the sentences of "
        "GUIDE.md, docs/CHANGELOG.md and docs/CONTRIBUTING.md, and this test, with the record")
    entry = entries[0]
    assert (entry["pattern"], entry["checks"]) == ("**", ["test_presence"]), entry
    # The reason closes with its review date (the designer's point 5 of 2026-12-07), after the test it names
    reason, test = re.fullmatch(r"(.+) \((tests/test_\w+\.py)\); looked at again by \d{4}-\d{2}-\d{2}",
                                " ".join(entry["reason"].split())).groups()
    assert ROOT.joinpath(test).is_file(), test
    return reason, test


def _text(*parts: str) -> str:
    return " ".join(ROOT.joinpath(*parts).read_text(encoding="utf-8").split())


def test_the_readme_names_the_exemption_and_its_reason_after_the_exceptions():
    reason, reached = the_exemption()
    readme = _text("docs/GUIDE.md")
    from test_self_size import COMPARED_TOO  # the sentence between them (the look at defrag/f, L5)
    sentence = ("(how many files carry one is read from a run). " + COMPARED_TOO[0].upper() + COMPARED_TOO[1:] + ". "
                "One entry of the rules file's `exemptions` switches "
                f"the test-file check off for the repository's own code, with its reason there: {reason}. `{reached}` "
                "holds that every module of the package is reached, through the package's own imports, from a module "
                "a test file imports, and each file's result names the test-file check as not run, with that reason "
                "(`skipped_checks`).")
    assert sentence in readme
    start = readme.index("Headrace checks itself: ")
    assert start < readme.index("recorded in the `overrides` of the rules file", start) < readme.index(
        sentence)
    # The paragraph says before it which check does not run, and no longer speaks of the check's notes
    assert ("with the checks the built-in defaults run but the test-file check, which the repository's rules file "
            "switches off for its own code (below);") in readme[start:readme.index(sentence)]
    assert "no test file named after this file was found" not in readme[start:]


def test_the_changelog_names_the_exemption_and_its_reason_in_the_entry_of_the_own_rules():
    reason, reached = the_exemption()
    changelog = _text("docs", "CHANGELOG.md")
    sentence = ("and every other setting at the built-in defaults. The test-file check is off for the repository's "
                f"own code by one entry of the rules file's `exemptions`, with its reason there ({reason}); "
                f"`{reached}` holds instead that every module of the package is reached, through the package's own "
                "imports, from a module a test file imports.")
    assert sentence in changelog
    entry = changelog.rindex(" - ", 0, changelog.index(sentence))
    assert changelog[entry:].startswith(" - Headrace meets its own rules: ")
    assert sentence in " ".join(_changelog.since("internal 0.1.2").split())


def test_contributing_names_the_exemption_its_reason_and_what_a_new_module_needs():
    reason, reached = the_exemption()
    contributing = _text("docs", "CONTRIBUTING.md")
    assert ("and the one entry of its `exemptions`; `tests/test_self_rules.py` holds it to them. That entry switches "
            "the test-file check, which goes by file name, off for the repository's own code, with its reason there "
            f"({reason}): `{reached}` asks instead whether the suite reaches a module, so a new module of "
            "`src/headrace` is imported by a test file or by a module that one reaches through the package's own "
            "imports.") in contributing
    # The two lists of what the full suite names for a new module (a new checker module, a tool in a new module) name
    # the reachability test, and neither asks for a test file named after the module
    assert contributing.count(f"`{reached}` names the module while no test file reaches it") == 2
    assert "tests/test_<module>.py" not in contributing
