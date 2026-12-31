"""The changes of outputs a branch announces (guard 2 of the systemic guards): announced.json beside this file.

An entry: {"id", "outputs", "harness_outputs", "added", "removed", "changelog", "new_only"}.
- outputs: fnmatch patterns over the keys of the conformance outputs (`<variant>|<scope>|<entry point>|<path>`, see
  conformance.base_outputs), which the suite and scripts/outputs_diff.py read (the reader SUITE);
- harness_outputs: fnmatch patterns over the keys of the identity harness (`<env>/<copy>/<file>`, also matched as
  `<copy>/<file>`), which the gate's classifier and the pregate's identity lane read (the reader HARNESS). Each reader
  reads its own list and never the other: the reader is data, never guessed from a pattern's text (the lead's ruling
  M2 of 2026-12-01); an entry holds at least one of the two (schema_problems);
- added / removed: every line a matched output gains / loses (as multisets: a line that only moved is
  none) must match one of them (absent: any line); held where
  both texts exist (scripts/outputs_diff.py and the gate's classifier), the suite holds the keys alone;
- changelog: the text of the line of docs/CHANGELOG.md ([Unreleased], Changed or Added) that announces the change;
- environment: the one table of the suite (base_outputs.environment(): "tree-sitter" or "own") whose outputs the entry
  changes, for a change of one environment alone (rules check's line without the extra, class-methods-check); absent:
  both; the suite reader ignores the entry in the other environment (the harness keys name their environment);
- new_only: outputs that did not exist before (a change of the conformance harness, not of the program): the entry
  covers a key absent from the frozen table and nothing else, and needs no CHANGELOG line.

The file is empty on main: merge-to-main regenerates the frozen table from the merged head and empties it."""
import fnmatch
import json
import re
from collections import Counter
from pathlib import Path
from typing import Dict, List, Optional

FILE = Path(__file__).parent / "announced.json"
FIELDS = {"id", "outputs", "harness_outputs", "added", "removed", "changelog", "new_only", "why", "environment"}
# The readers: the list of an entry each reads (the suite and outputs_diff; the gate's classifier and the pregate)
SUITE, HARNESS = "outputs", "harness_outputs"


def load(path: Optional[Path] = None) -> List[Dict]:
    return json.loads(Path(path or FILE).read_text(encoding="utf-8"))["entries"]


FORM_WORDS = {SUITE: "a suite key's form (no harness key holds |)",
              HARNESS: "a harness key's form (every suite key holds |)"}


def entry_or_skip(name: str, path: Optional[Path] = None) -> Dict:
    """The entry of announced.json whose id is name, for a test that holds that entry's precision on its stream's
    branch; where it is absent (merge-to-main.sh empties the file at every merge, so on main it is gone), the test
    skips with the reason. The one road for every test that reads an entry by name
    (tests/test_announced_changes.py::test_every_test_that_reads_an_entry_by_name_goes_through_the_helper)"""
    import pytest
    found = [entry for entry in load(path) if entry.get("id") == name]
    if not found:
        pytest.skip(f"the entry {name} is not in announced.json: it was consumed by the merge; the test held the "
                    "entry's precision on the stream's branch")
    [entry] = found
    return entry


def form_of(key: str) -> str:
    """The reader whose keys have the form of key (or of a pattern): a suite key holds |, a harness key never does"""
    return SUITE if "|" in key else HARNESS


def schema_problems(entries: List[Dict]) -> List[str]:
    """The entries that name no reader's list, and every pattern whose form (form_of) is the other reader's, in either
    list, each as "<id>: <what>" naming the list it belongs in"""
    found = []
    for entry in entries:
        if not entry.get(SUITE) and not entry.get(HARNESS):
            found.append(f"{entry.get('id')}: neither outputs (the suite's) nor harness_outputs (the identity harness's)")
        found += [f"{entry.get('id')}: {reader} holds {pattern}, {FORM_WORDS[form_of(pattern)]}: it belongs in "
                  f"{form_of(pattern)}"
                  for reader in (SUITE, HARNESS) for pattern in entry.get(reader) or () if form_of(pattern) != reader]
    return found


def _forms(key: str, reader: str):
    """A key as written, and for the harness reader `<env>/<copy>/<file>` also without its environment"""
    yield key
    if reader == HARNESS and key.count("/") >= 2:
        yield key.split("/", 1)[1]


def matching(key: str, entries: List[Dict], reader: str = SUITE) -> List[Dict]:
    """The entries whose list of reader matches key (for the suite, those of this interpreter's environment)"""
    return [entry for entry in entries if (reader != SUITE or _of_this_environment(entry))
            and any(fnmatch.fnmatchcase(form, pattern) for pattern in entry.get(reader) or () for form in _forms(key, reader))]


def _of_this_environment(entry: Dict) -> bool:
    """Whether the entry's suite outputs change in this interpreter's environment (its environment field, absent: both)"""
    if not entry.get("environment"):
        return True
    from conformance.base_outputs import environment
    return entry["environment"] == environment()


def unannounced(frozen: Dict[str, str], now: Dict[str, str], entries: List[Dict], reader: str = SUITE) -> List[str]:
    """The keys whose digest differs from the frozen one, or that are new or gone, and match no entry that covers them
    (an entry new_only covers a new key alone), by the list of reader"""
    found = []
    for key in sorted(set(frozen) | set(now)):
        if frozen.get(key) == now.get(key):
            continue
        new = key not in frozen
        if not any(new or not entry.get("new_only") for entry in matching(key, entries, reader)):
            found.append(key)
    return found


def too_wide(frozen: Dict[str, str], now: Dict[str, str], entries: List[Dict], reader: str = SUITE) -> List[str]:
    """The entries that are not exact (the lead's ruling L1 of 2026-11-30) by the list of reader: one that matches no
    key (stale), one that matches a key whose output did not change, or a new_only entry that matches a key the frozen
    table holds; each as "<id>: <the first such key>". An entry without a list of reader is the other reader's to
    judge (the lead's ruling M2 of 2026-12-01)"""
    found = []
    every = sorted(set(frozen) | set(now))
    for entry in entries:
        if not entry.get(reader) or (reader == SUITE and not _of_this_environment(entry)):
            continue  # the other reader's, or the other environment's (its own table judges it)
        keys = [key for key in every if matching(key, [entry], reader)]
        if not keys:
            found.append(f"{entry['id']}: matches no output")
            continue
        loose = [key for key in keys if (key in frozen) if entry.get("new_only") or frozen.get(key) == now.get(key)]
        if loose:
            found.append(f"{entry['id']}: matches {len(loose)} outputs that are not its change, the first {loose[0]}")
    return found


def stray_lines(before: str, after: str, entries: List[Dict]) -> List[str]:
    """The lines added (+) or removed (-) between before and after, as multisets (a line that only moved is no
    change: a finding sorted elsewhere by its new level), that no pattern of the entries allows; an entry without
    patterns of a direction allows every line of it"""
    allowed = {}
    for sign, field in (("+", "added"), ("-", "removed")):
        lists = [entry.get(field) for entry in entries]
        allowed[sign] = None if any(item is None for item in lists) else [re.compile(p) for item in lists for p in item]
    old, new = Counter(before.splitlines()), Counter(after.splitlines())
    changed = [("-", line) for line in _in_order(before, old - new)] + \
        [("+", line) for line in _in_order(after, new - old)]
    return [sign + text for sign, text in changed
            if allowed[sign] is not None and not any(p.search(text) for p in allowed[sign])]


def _in_order(text: str, counts: Counter) -> List[str]:
    """The lines of counts in the order they stand in text"""
    left, found = Counter(counts), []
    for line in text.splitlines():
        if left[line] > 0:
            left[line] -= 1
            found.append(line)
    return found
