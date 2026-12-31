"""
Config proposal names - the test-file names proposal of headrace init and generate_rules (design-init-proposals.md,
the model and its section on several families, H11 to H13 of the designer's decisions; the refresh of 2026-11-29: L2, L6, L11, 1.4 e; the lead's
rulings N1 to N7 of 2026-11-30 and of 2026-12-01 on the pairing)

For the family the shared rules reach, when it is one of those ruling 6 allows (the family row's test_names_list:
Python, JS/TS, PHP), and for such a family with a project of its own beside it (PHP), the proposal is the append form
(the stream append, the designer's answer 4.2): {append: [the family's candidates (test_name_candidates) that each give
a test file to at least one more source file of the family and change no file of another family]}, added to the
built-in lookup of every family the list reaches. It is written only when, measured by the test-file check itself
under the rules being written held in memory (the path proposals in place, N3), no source file loses its test file and
at least THRESHOLD source files gain one (N1); a test file belongs to the longest stem that names it in the check
itself (checkers/coverage_owner, the designer's reply 12), so a test file of a longer stem gives no gain. The count
said is every test-file finding the list takes away in the first check after init.

A rules file (its family file, its languages section) that holds test_presence.patterns or test_coverage.patterns at
all gets none for that family (L2); so does one with a section on the way to the key that is not a mapping (a string,
a list, null, a number, a boolean), and a note of generate_rules says so (class C); a family file that cannot be loaded:
none for its family (N7). The guard is an argument, as in config_proposals: the engine imports no guard.
"""
import copy
from pathlib import Path
from typing import Dict, List, NamedTuple, Optional, Sequence, Set, Tuple

from .config_form import appended
from .core_findings import KIND
from .language_table import FAMILY_ROW, FAMILY_ROWS, ROW, read_by_ast
from .languages import language_family
from .repository_files import FILE_KINDS, read_repository_file
from .source_decoding import read_source
from .visible import bounded_names, count_noun

NAMES, KEY = "test_file_names", "test_presence.patterns"
THRESHOLD = 1  # the lead's ruling N1: at least one gain, and none lost
# The section that holds the key: the old name test_coverage is held too (D-h), since the reader of a rules file and of
# a family file reads it as test_presence (config_keys.RENAMED)
_HELD = ("test_presence",)
# The families whose files every scan holds, which a shared list reaches (the design, "Several families")
_EVERY_SCAN = tuple(row.name for row in FAMILY_ROWS if not row.own_project)


class NamesProposal(NamedTuple):
    """A names proposal made: the list (entries), the family whose candidates it holds, whether it is the shared list
    (else the family's own rules), files (= findings): the source files that gain a test file in the first check"""
    name: str
    key: str
    entries: List[str]
    files: int
    findings: int
    family: str
    shared: bool
    not_named: int = 0

    def report(self) -> Dict:
        """The item of generate_rules' proposals key"""
        return {"proposal": self.name, "key": self.key, "files": self.files, "findings": self.findings,
                "entries": list(self.entries), "not_named": 0, "family": self.family}

    def sentence(self, shown=str) -> str:
        """The sentence of config_proposals.proposal_sentence (names_sentence)"""
        return names_sentence(self, shown)


_KEY = ("test_presence", "patterns")  # the place of the shared list; a family's own: under languages.<family>


def _held_at(data, path: Tuple[str, ...]) -> Optional[str]:
    """Whether data (a level of a rules file as read; None: no such file) holds the place path: None when it leaves the
    place open, an empty append form ({append: []}) included, which adds nothing and is read as if the line were not
    written (the designer's note on reading 14 of 2026-12-03; the review's M1 of readings-13); "" when it holds the key
    itself, in any other form, null included (L2); else the name of the section on the way that is not a mapping (a
    string, a list, null, a number, a boolean), as the file writes it, which holds every key under it (class C: the
    lead's message of 2026-12-02)"""
    from .config_renamed import written_name
    value, names = data, []
    for part in path:
        if value is None and not names:
            return None
        if not isinstance(value, dict):
            return ".".join(names)
        if part not in value:
            return None
        names.append(written_name(value, part))
        value = value[part]
    return None if appended(value) == [] else ""


def _held(manager, rules: Dict, family: str, shared: bool, shown=str) -> Optional[str]:
    """Whether family's list (the shared one, or the family's own) is held: None when no place holds it; "" when the
    rules being written or the rules file in effect hold the key (the shared file for the shared list, its languages
    entry, the family's file), or the family file cannot be loaded (N7); else the note that says the section that is not
    a mapping which holds it (class C), a rules file named at launch through shown (its path is the user's word; a
    file at Headrace's default place keeps its own fixed name bare, as the MCP instructions write it)"""
    lang = ("languages", family) + _KEY
    places = [(rules, lang, None)] + ([(rules, _KEY, None)] if shared else [])
    if manager.loaded_from is not None:
        if family in manager.family_files.unreadable:
            return ""
        raw = manager._raw_rules()
        data, file = (raw[0] if raw else None), manager._shown(manager.loaded_from)
        places += [(data, lang, file)] + ([(data, _KEY, file)] if shared else [])
        places += [(_family_file_data(manager, family), _KEY, manager.family_files.shown(family))]
    for data, path, file in places:
        held = _held_at(data, path)
        if held is not None:
            given = file is not None and manager.rules_named_at_launch
            return held and skipped_sentence(family, held, bounded_names([file], shown) if given else file)
    return None


def skipped_sentence(family: str, section: str, file: Optional[str]) -> str:
    """The note of generate_rules on a list a section that is not a mapping holds (class C)"""
    label = ROW[FAMILY_ROW[family].languages[0]].label
    return f"test_presence.patterns is not proposed for the {label} files: {section} in {file} is not a mapping"


def _family_file_data(manager, family: str) -> Optional[Dict]:
    path = manager.family_files.loaded.get(family)
    if path is None:
        return None
    from .config_family_files import FILE_MESSAGES
    return manager._load_yaml(path, FILE_MESSAGES, log=lambda *message: None)


def _targets(guard, rules: Dict, families: Sequence[str], notes: List[str], shown=str) -> List[Tuple[str, bool]]:
    """(family, shared) of each list to measure: the reach family's shared list, then each other project family with
    a project of its own whose list can stand (L6: never Python or JS/TS beside another primary); notes receives the
    sentence of each list a section that is not a mapping holds (_held, through shown)"""
    manager = guard._config_manager
    reach = language_family(guard.reach_language)
    wanted = [(reach, True)] if FAMILY_ROW[reach].test_names_list else []
    for family in families:
        row = FAMILY_ROW.get(family)
        if family != reach and row is not None and row.own_project and row.test_names_list:
            wanted.append((family, False))
    found = []
    for family, shared in wanted:
        held = _held(manager, rules, family, shared, shown)
        if held:
            notes.append(held)
        elif held is None:
            found.append((family, shared))
    return found


def _rules_in_effect(manager) -> Dict:
    """The rules file in effect as a mapping held in memory: the shared file, each loaded family file as its
    languages entry"""
    raw = manager._raw_rules()
    data = copy.deepcopy(raw[0]) if raw else {}
    for family in manager.family_files.loaded:
        read = _family_file_data(manager, family)
        if isinstance(read, dict):
            data.setdefault("languages", {})[family] = read
    return data


def appended_list(patterns: Sequence[str]) -> Dict:
    """The value written: the append form of patterns (config_lists; the stream append)"""
    from .config_form import append_form
    return append_form(patterns)


def _with_list(rules: Dict, family: str, shared: bool, patterns: Sequence[str]) -> Dict:
    """rules with patterns as the family's test_presence.patterns (the shared one, or under languages), the append
    form, as it is written"""
    written = copy.deepcopy(rules)
    place = written if shared else written.setdefault("languages", {}).setdefault(family, {})
    place.setdefault("test_presence", {})["patterns"] = appended_list(patterns)
    return written


class _Measure:
    """The test-file check over the source files the first check tests for a test file, under rules held in memory"""

    def __init__(self, guard, rules: Dict):
        from .core_directory_listing import directory_listing
        self.guard, self.rules = guard, rules
        base = self.under(rules)
        root = Path(guard.project_path)
        listed, _ = directory_listing(base, root, root)
        self.project_map = base.project_map
        self.files = dict(self._checked(base, root, listed))
        self.before = self.failing(base)

    def under(self, rules: Dict):
        from .config import rules_in_memory
        with rules_in_memory(rules):
            return type(self.guard)(str(self.guard.project_path))

    def _checked(self, guard, root: Path, listed):
        """(path, (language, code)) of each listed file the first check tests for a test file: a file of a language,
        not left out of the checks, not exempt from test_presence, not generated (core._check_source)"""
        from .checkers.base import is_generated, strip_bom
        checker = guard._checker
        for rel in listed:
            language = checker.language_of(rel)
            if language is None or checker._left_out(rel) is not None or KIND.test_presence in checker.partly_exempt(rel):
                continue
            try:
                data = read_repository_file(root, rel, FILE_KINDS["source"]).raise_for_refusal()
                # Python as UTF-8, whatever it declares (its check reads the declared encoding), since what is asked
                # of a Python file here goes by its path; another language as its check reads it, by source_decoding
                # (a file that cannot be decoded still gets the test-file check, beside its parse_error)
                code = data.decode("utf-8", errors="replace") if read_by_ast(language) else read_source(data, language,
                                                                                                         rel).text
            except (OSError, ValueError):
                continue
            code = code if read_by_ast(language) else strip_bom(code)
            if not is_generated(code, language, rel):
                yield rel, (language, code)

    def failing(self, guard, families: Optional[Set[str]] = None) -> Set[str]:
        """The files with a test-file finding under guard's rules (of families only, when given)"""
        failed = set()
        for rel, (language, code) in self.files.items():
            if families is not None and language_family(language) not in families:
                continue
            checker = guard._checker.checker_of(language, "test")
            if any(item.type == KIND.test_presence for item in checker.check(rel, code, self.project_map)):
                failed.add(rel)
        return failed

    def family_of(self, rel: str) -> str:
        return language_family(self.files[rel][0])

    def gains_and_losses(self, rules: Dict, families: Set[str]) -> Tuple[Set[str], Set[str], object]:
        guard = self.under(rules)
        after = self.failing(guard, families)
        before = {rel for rel in self.before if language_family(self.files[rel][0]) in families}
        return before - after, after - before, guard


def _proposal_for(measure: "_Measure", base_rules: Dict, family: str, shared: bool) -> Optional[NamesProposal]:
    """The names proposal of family's list, or None. The append form keeps the built-in lookup of every family the
    list reaches, so no default name is written and none can take a file of another family (the review's H1 needs no
    measure of its own any more); each candidate is kept when it gives a test file to a file of family and changes no
    file of another family; the list is written when no file loses its test file, every gain is a file of family, and
    at least THRESHOLD files gain"""
    reached = ({family} | set(_EVERY_SCAN)) if shared else {family}
    kept = []
    for candidate in FAMILY_ROW[family].test_name_candidates:
        gains, losses, _ = measure.gains_and_losses(_with_list(base_rules, family, shared, [candidate]), reached)
        # not losses: the designer's rule (reply 12 Q2), kept although no project reaches it: the append form keeps
        # the built-in lookup, which the check runs first, so an appended name only adds test files (the construction:
        # tests/test_patterns_append.py, test_l4_under_append_no_source_file_loses_its_test_file)
        if gains and not losses and all(measure.family_of(rel) == family for rel in gains):
            kept.append(candidate)
    if not kept:
        return None
    patterns = kept
    # each candidate kept gains only files of family and adds no loss, so the list's gains are theirs together; a test
    # file belongs to the longest stem that names it in the check itself (checkers/coverage_owner), so each gain is one
    gains, _, _ = measure.gains_and_losses(_with_list(base_rules, family, shared, patterns), reached)
    return NamesProposal(NAMES, KEY, patterns, len(gains), len(gains), family, shared) if len(gains) >= THRESHOLD else None


def propose_names(guard, rules: Dict, families: Sequence[str], notes: Optional[List[str]] = None,
                  shown=str) -> List[NamesProposal]:
    """The names proposals for guard's project: without a rules file measured under rules (the rules being written,
    the path proposals placed, without the report keys), held in memory; with one, under the rules in effect, for the
    families whose key it leaves unwritten. families: the project's families (config_infer_families.families_of); notes,
    a list, receives the sentence of each list a section that is not a mapping holds (class C; a name of the repository
    in it through shown)"""
    from .config_proposals import _below_errors_unsaid
    manager = guard._config_manager
    targets = _targets(guard, rules, families, notes if notes is not None else [], shown)
    if not targets:
        return []
    base_rules = _rules_in_effect(manager) if manager.loaded_from is not None else rules
    found: List[NamesProposal] = []
    with _below_errors_unsaid():
        measure = _Measure(guard, base_rules)
        for family, shared in targets:
            item = _proposal_for(measure, base_rules, family, shared)
            found += [item] if item is not None else []
    return found


def placed_names(rules: Dict, proposals: Sequence[NamesProposal]) -> Dict:
    """rules with each list at its place: the shared test_presence.patterns, or the family's under languages; each
    list an object of its own (no YAML anchor), the keys in the table's order (L11)"""
    from .config_keys import children
    order = {name: index for index, name in enumerate(children(""))}
    for item in proposals:
        place = rules if item.shared else rules.setdefault("languages", {}).setdefault(item.family, {})
        place["test_presence"] = {**(place.get("test_presence") or {}), "patterns": appended_list(item.entries)}
        ranked = sorted(place, key=lambda key, keys=list(place): (order.get(key, len(order)), keys.index(key)))
        reordered = {key: place[key] for key in ranked}
        place.clear()
        place.update(reordered)
    return rules


def names_counts(item: NamesProposal) -> str:
    """"2 more source files have a test file under these names" (a test file belongs to the longest stem that names it,
    in the check itself: checkers/coverage_owner)"""
    counted = count_noun(item.files, "more source file", "has", plural="more source files")
    return f"{counted} a test file under these names"


def names_sentence(item: NamesProposal, shown=str) -> str:
    """The sentence of a names proposal (a note of generate_rules; headrace init prints it after note: )"""
    label = ROW[FAMILY_ROW[item.family].languages[0]].label
    return (f"proposed test_presence.patterns for the {label} files: {names_counts(item)}, and the names are added "
            f"to the default test-file names ({bounded_names(item.entries, shown)})")
