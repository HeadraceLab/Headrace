"""Which source file a test file belongs to (the designer's reply 12, Q2; the lead's ruling of 2026-12-01 21:35): a
test file that test_presence.patterns names for several source files of one family belongs to the longest stem
alone; among equal stems every source file keeps the test, as before (the lead's ruling (c) of 22:15). The built-in
test-file names hold no wildcard before the stem, so a project without patterns sees no change. Mutant: the ownership
left out of the check"""
from headrace import Headrace
from proposal_projects import write

_PHP = "<?php\n\nclass {name}\n{{\n}}\n"


def _test_findings(root, files, rules=None) -> dict:
    for rel, text in files.items():
        write(root, rel, text)
    if rules is not None:
        write(root, ".headrace/rules.yaml", rules)
    guard = Headrace(str(root))
    return {rel: [item.type for item in guard.check_file(str(root / rel)).violations].count("test_presence")
            for rel in files if not rel.startswith("tests/") and rel.endswith((".php", ".py"))}


PHP_ALIAS = {"composer.json": '{"name": "shop/shop"}\n', "src/AliasPackage.php": _PHP.format(name="AliasPackage"),
             "src/RootAliasPackage.php": _PHP.format(name="RootAliasPackage"),
             "tests/RootAliasPackageTest.php": _PHP.format(name="RootAliasPackageTest")}
PATTERNS = "test_presence:\n  patterns: ['{stem}Test.php', '*{stem}Test.php']\n"


def test_a_test_file_belongs_to_the_longest_stem_that_names_it(tmp_path):
    found = _test_findings(tmp_path, PHP_ALIAS, PATTERNS)
    assert found == {"src/AliasPackage.php": 1, "src/RootAliasPackage.php": 0}


def test_a_python_default_name_claims_its_test_file_from_a_shorter_stem(tmp_path):
    files = {"pyproject.toml": "[project]\nname = 'p'\n", "shop/package.py": "X = 1\n",
             "shop/alias_package.py": "X = 1\n", "tests/test_alias_package.py": "X = 1\n"}
    found = _test_findings(tmp_path, files, "test_presence:\n  patterns: ['test_{stem}.py', 'test_*_{stem}.py']\n")
    assert found == {"shop/package.py": 1, "shop/alias_package.py": 0}


def test_without_patterns_nothing_changes(tmp_path):
    files = {**PHP_ALIAS, "src/Package.php": _PHP.format(name="Package"),
             "tests/PackageTest.php": _PHP.format(name="PackageTest")}
    assert _test_findings(tmp_path, files) == {"src/AliasPackage.php": 1, "src/RootAliasPackage.php": 0,
                                               "src/Package.php": 0}


TIE = {"composer.json": '{"name": "shop/shop"}\n', "src/Billing/Invoice.php": _PHP.format(name="Invoice"),
       "src/Mail/Invoice.php": _PHP.format(name="Invoice")}


def test_equal_stems_in_two_directories_both_keep_the_test(tmp_path):
    """Mirrored or not, as before (the lead's ruling (c): a directory tie would change verdicts of projects without
    patterns)"""
    files = {**TIE, "tests/Billing/InvoiceTest.php": _PHP.format(name="InvoiceTest")}
    assert _test_findings(tmp_path, files, PATTERNS) == {"src/Billing/Invoice.php": 0, "src/Mail/Invoice.php": 0}


SCOPED = {"composer.json": '{"name": "shop/shop"}\n', "src/AliasPackage.php": _PHP.format(name="AliasPackage"),
          "tests/RootAliasPackageTest.php": _PHP.format(name="RootAliasPackageTest")}


def test_a_source_file_no_check_reads_still_owns_its_test(tmp_path):
    """Ownership is a property of names (the lead's ruling L4 of 2026-12-02): a source file the scope leaves out, or
    one in exemptions, still owns the test file named for it; a vendored directory, which the walk does not list,
    owns nothing. Mutant: the owners taken from the files a check reads"""
    legacy = {"legacy/RootAliasPackage.php": _PHP.format(name="RootAliasPackage")}
    for name, rules in (("scope", "scope: ['src/**', 'tests/**']\n"),
                        ("exempt", "exemptions:\n- pattern: legacy/**\n  reason: old code\n")):
        found = _test_findings(tmp_path / name, {**SCOPED, **legacy}, PATTERNS + rules)
        assert found["src/AliasPackage.php"] == 1, name
    vendored = {"vendor/acme/RootAliasPackage.php": _PHP.format(name="RootAliasPackage")}
    assert _test_findings(tmp_path / "vendored", {**SCOPED, **vendored}, PATTERNS)["src/AliasPackage.php"] == 0


# ---------- Under append the default names of every family count (the review's M1 of the stream append, class B) ----

import pytest  # noqa: E402

from headrace.checkers.coverage import TestCoverageChecker  # noqa: E402
from headrace.checkers.coverage_owner import TestOwners  # noqa: E402
from headrace.language_table import FAMILY_ROWS, ROW  # noqa: E402


@pytest.mark.parametrize("family", [row.name for row in FAMILY_ROWS])
def test_under_append_a_default_name_of_a_longer_stem_is_never_gained_in_any_family(family):
    """The owner rule asks the built-in lookup's own names (TestCoverageChecker.expected_test_names) for every family
    of the language table: a test file the built-in lookup gives to store_cache is not store's under an appended
    pattern with a wildcard after the stem (in Go store_cache_test.go under {stem}_*_test.go)"""
    ext = ROW[next(row for row in FAMILY_ROWS if row.name == family).languages[0]].extensions[0]
    short, longer = f"store{ext}", f"store_cache{ext}"
    names = sorted(name for name in TestCoverageChecker.expected_test_names(longer) if "store_cache" in name)
    assert names, f"the built-in lookup of {family} names no test file"
    owners = TestOwners([f"src/{short}", f"src/{longer}"], TestCoverageChecker.expected_test_names)
    for test_name in names:
        pattern = test_name.replace("store_cache", "{stem}_*", 1)
        assert not owners.owns(f"src/{short}", short, test_name, [pattern], with_defaults=True), (family, test_name)
        assert owners.owns(f"src/{longer}", longer, test_name, [pattern], with_defaults=True), (family, test_name)
        # a list names nothing but its patterns: the default names count under append alone
        assert owners.owns(f"src/{short}", short, test_name, [pattern], with_defaults=False), (family, test_name)
