"""
Coverage owner - which source file a test file belongs to, under test_presence.patterns (the designer's reply 12,
Q2; the lead's ruling of 2026-12-01): a test file that the project's patterns name for several source files of one
language family belongs to the longest stem that names it alone (RootAliasPackageTest.php is the test of
RootAliasPackage.php, not of AliasPackage.php, although *{stem}Test.php fits both); among source files of equal stems
every one keeps it, as before (the lead's ruling (c): a directory tie would change verdicts of projects without
patterns). The built-in test-file names hold no wildcard before the stem, so they name one stem per test file and
this is used only for a project's own patterns (TestCoverageChecker._configured_match); under the append form the
built-in lookup's names (TestCoverageChecker.expected_test_names, every family) count among them. headrace init's names
proposal reads the check's answer (config_proposal_names).
"""
import posixpath
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Set, Tuple

from .base import is_test_path
from .coverage_rules import _fill
from .path_globs import name_matches
from ..languages import EXTENSION_MAP, language_family

_FAMILY_OF_SUFFIX = {suffix: language_family(language) for language, suffixes in EXTENSION_MAP.items()
                     for suffix in suffixes}


def family_of_name(name: str) -> Optional[str]:
    return _FAMILY_OF_SUFFIX.get(posixpath.splitext(name)[1].lower())


class TestOwners:
    """The source files of a project by (family, stem), from the paths the test-file index walk lists"""

    __test__ = False  # not a pytest test class

    def __init__(self, paths: Iterable[str], default_names: Callable[[str], Set[str]]):
        # default_names: the built-in lookup's names of a source file (TestCoverageChecker.expected_test_names)
        self.default_names = default_names
        self.by_stem: Dict[Tuple[str, str], List[str]] = {}
        for path in paths:
            name = posixpath.basename(path)
            family = family_of_name(name)
            if family is not None and not is_test_path(path):
                self.by_stem.setdefault((family, posixpath.splitext(name)[0]), []).append(name)

    def owns(self, rel: str, name: str, test_name: str, patterns: Sequence[str], with_defaults: bool = False) -> bool:
        """Whether the test file named test_name, which a pattern names for the source file rel (named name), belongs
        to rel: no source file of its family with a longer stem is named by a pattern for it. with_defaults: the
        patterns are an append form, so the built-in lookup's own names (default_names, the one function of the
        default names of every family) name a test file too (the lead's ruling of 2026-12-01 15:25 on init-names:
        under any pattern, a default name included; the review's M1 of the stream append: every family)"""
        family = family_of_name(name)
        if family is None:
            return True
        stem = posixpath.splitext(name)[0]
        names = [pattern for pattern in patterns if "/" not in pattern]
        for start in range(len(test_name)):
            for end in range(start + len(stem) + 1, len(test_name) + 1):
                others = self.by_stem.get((family, test_name[start:end]), ())
                if any(name_matches(_fill(pattern, other), test_name) for other in others for pattern in names) or \
                        (with_defaults and any(test_name in self.default_names(other) for other in others)):
                    return False
        return True
