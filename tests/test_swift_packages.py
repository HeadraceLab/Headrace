"""swift_packages: the module model places each file below the package directories at or above its directory, the
nearest first. _packages_above answers that per directory and remembers every directory on the way up in the memo
the caller holds (self-compliance design B-swift, section 7, the memo variant). The cases build the directory facts
by hand."""
from headrace import swift_packages

_PACKAGE = swift_packages._Directory(("Package.swift",), True, False, ())
_PLAIN = swift_packages._Directory((), False, True, ())


def _above(directory, facts, chains=None):
    chains = {} if chains is None else chains
    return swift_packages._packages_above(directory, chains, facts), chains


def test_nested_packages_are_listed_the_nearest_first():
    facts = {"": _PACKAGE, "A": _PACKAGE, "A/B": _PLAIN, "A/B/C": _PACKAGE}
    assert _above("A/B/C/D", facts)[0] == ("A/B/C", "A", "")
    assert _above("A/B", facts)[0] == ("A", "")


def test_the_root_counts_only_when_it_holds_a_manifest():
    facts = {"": _PLAIN, "X": _PACKAGE}
    assert _above("", facts)[0] == ()
    assert _above("X/Y", facts)[0] == ("X",)
    assert _above("Z", {"": _PACKAGE})[0] == ("",)


def test_every_directory_on_the_way_up_is_remembered():
    facts = {"": _PACKAGE, "A/B": _PACKAGE}
    packages, chains = _above("A/B/C", facts)
    assert chains == {"A/B/C": ("A/B", ""), "A/B": ("A/B", ""), "A": ("",), "": ("",)}
    assert _above("A/B/C", facts, chains)[0] is packages


def test_the_walk_up_stops_at_the_first_directory_it_remembers():
    chains = {"A": ("Remembered",)}
    assert _above("A/B/C", {"A/B": _PACKAGE}, chains)[0] == ("A/B", "Remembered")
    assert set(chains) == {"A", "A/B", "A/B/C"}
