"""Every word the package passes to the rule of number, with the words it writes at 1 and at 2 (guard 8 of the systemic
guards plan, class K; the lead's ruling on the review's L1, 2026-12-02: a wrong form is never written in silence).

The search walks the syntax tree of every module of src/headrace (as tests/test_counted_nouns_hygiene.py does; the helper
headrace/visible.py left out) for the calls of count_noun, noun_for, verb_for, counted_rest and named_then_counted (K6: the tail "and
N more" of a list a sentence names in part takes its noun through the same rule; of named_then_counted only its
noun and plural are words, its row written as the tail counted_rest writes), and reads the words of each call: the
noun, its plural, the verb and its plural, as the helper's signature binds them (the count left out). A call whose
words are not literals is listed in NOT_LITERAL with the literals it can take, or with the reason why they cannot be
listed. EXPECTED holds, for the words of every call, what the helper writes at 1 and at 2: a new caller's words that
are not in it fail here until its row is added, so that a person reads the two forms before a sentence ships. A row
or a listed call that no caller uses any more fails too (the table stays the list of today's words).

The rows were made from the head before the ruling (63b8e959): every caller kept its bytes, a noun of several words
now with its plural given (the rule refuses it)."""
import ast
import inspect
from pathlib import Path

import pytest

from headrace.visible import count_noun, counted_rest, named_then_counted, noun_for, verb_for

PACKAGE = Path(__file__).resolve().parent.parent / "src" / "headrace"
HELPERS = {"count_noun": count_noun, "noun_for": noun_for, "verb_for": verb_for, "counted_rest": counted_rest,
           "named_then_counted": lambda count, noun="", plural="": counted_rest(count, noun, plural)}
# The helpers whose signature holds more than words: the parameters that are words (the items, the number named and the
# joiner of named_then_counted are not); every other helper's words are its parameters after the count
SIGNATURES = {"named_then_counted": named_then_counted}
WORD_PARAMETERS = {"named_then_counted": ("noun", "plural")}

# A call whose words are not literals: (file, the call as written) -> the words it can take, or the reason why they
# cannot be listed
NOT_LITERAL = {
    ("source_links.py", "count_noun(len(links), noun, plural=noun + 's')"):  # links_line: the two nouns of its line
        [("directory symbolic link", "", "directory symbolic links"), ("symbolic link", "", "symbolic links")],
    ("baseline.py", "count_noun(known, 'known ' + noun, plural='known ' + noun_for(2, noun))"):
        [("known error", "", "known errors"), ("known warning", "", "known warnings")],  # group_header: cli_report's
    ("baseline.py", "count_noun(new, noun)"): [("error",), ("warning",)],  # two severities of pre-commit
    ("baseline.py", "noun_for(2, noun)"): [("error",), ("warning",)],
    ("cli_baseline.py", "count_noun(len(broken), noun, plural=plural)"):
        [("parse error", "", "parse errors"), ("file or path error", "", "file or path errors")],
    ("cli_check_output.py", "count_noun(thresholds[key], noun)"): [("line",), ("method",), ("level",)],  # _limits
    ("cli_not_checked.py", "count_noun(files, word + ' file', plural=word + ' files')"):
        [("staged file", "", "staged files"), ("changed file", "", "changed files")],
    ("config_proposals.py", "count_noun(item.not_named, f'more {kind} file', plural=f'more {kind} files')"):
        [("more test file", "", "more test files"), ("more vendored file", "", "more vendored files")],
    ("core_score.py", "noun_for(2, name)"): [("error",), ("warning",), ("info",)],  # SEVERITY_NAMES
    ("core_score.py", "count_noun(n, name)"): [("error",), ("warning",), ("info",)],
    ("cli_init_proposals.py", "count_noun(item.findings, f'{checks} finding', 'lies', plural=f'{checks} findings', "
                              "verb_plural='lie')"):
        [("test_presence finding", "lies", "test_presence findings", "lie")],  # the checks a template's candidates name
    ("project_map.py", "count_noun(count, f'{name} file', plural=f'{name} files')"):
        "every language name of the scan (Python, C++, ...): the plural is given with it, the rule decides nothing",
}

# The words of a call (noun, verb, plural, verb_plural as the signature orders them, the empty ones at the end left
# out) -> what the helper writes at 1 and at 2
EXPECTED = {
    ('count_noun', 'changed file', '', 'changed files'): ('1 changed file', '2 changed files'),
    ('count_noun', 'checked file', '', 'checked files'): ('1 checked file', '2 checked files'),
    ('count_noun', 'class', '', 'classes'): ('1 class', '2 classes'),
    ('count_noun', 'custom pattern', '', 'custom patterns'): ('1 custom pattern', '2 custom patterns'),
    ('count_noun', 'custom pattern', 'was', 'custom patterns'): ('1 custom pattern was', '2 custom patterns were'),
    ('count_noun', 'directory'): ('1 directory', '2 directories'),
    ('count_noun', 'more directory', '', 'more directories'): ('1 more directory', '2 more directories'),
    ('count_noun', 'directory symbolic link', '', 'directory symbolic links'):
        ('1 directory symbolic link', '2 directory symbolic links'),
    ('count_noun', 'edge'): ('1 edge', '2 edges'),
    ('count_noun', 'entry'): ('1 entry', '2 entries'),
    ('count_noun', 'error'): ('1 error', '2 errors'),
    ('count_noun', 'failing file', '', 'failing files'): ('1 failing file', '2 failing files'),
    ('count_noun', 'file or path error', '', 'file or path errors'): ('1 file or path error', '2 file or path errors'),
    ('count_noun', 'file'): ('1 file', '2 files'),
    ('count_noun', 'file', 'does'): ('1 file does', '2 files do'),
    ('count_noun', 'finding'): ('1 finding', '2 findings'),
    ('count_noun', 'function'): ('1 function', '2 functions'),
    ('count_noun', 'finding', 'lies', '', 'lie'): ('1 finding lies', '2 findings lie'),
    ('count_noun', 'size finding', 'lies', 'size findings', 'lie'): ('1 size finding lies', '2 size findings lie'),
    ('count_noun', 'test_presence finding', 'lies', 'test_presence findings', 'lie'):
        ('1 test_presence finding lies', '2 test_presence findings lie'),
    ('noun_for', 'file'): ('file', 'files'),
    ('noun_for', 'this entry', 'these entries'): ('this entry', 'these entries'),
    ('noun_for', 'this file', 'these files'): ('this file', 'these files'),
    ('verb_for', 'holds', 'hold'): ('holds', 'hold'),
    ('verb_for', 'runs', 'run'): ('runs', 'run'),
    ('verb_for', 'skips', 'skip'): ('skips', 'skip'),
    ('verb_for', 'takes'): ('takes', 'take'),
    ('count_noun', 'info'): ('1 info', '2 info'),
    ('count_noun', 'item'): ('1 item', '2 items'),
    ('count_noun', 'known error', '', 'known errors'): ('1 known error', '2 known errors'),
    ('count_noun', 'known finding', '', 'known findings'): ('1 known finding', '2 known findings'),
    ('count_noun', 'known warning', '', 'known warnings'): ('1 known warning', '2 known warnings'),
    ('count_noun', 'level'): ('1 level', '2 levels'),
    ('count_noun', 'line'): ('1 line', '2 lines'),
    ('count_noun', 'link'): ('1 link', '2 links'),
    ('count_noun', 'method'): ('1 method', '2 methods'),
    ('count_noun', 'setting'): ('1 setting', '2 settings'),
    ('count_noun', 'more extension', '', 'more extensions'): ('1 more extension', '2 more extensions'),
    ('count_noun', 'more function', '', 'more functions'): ('1 more function', '2 more functions'),
    ('count_noun', 'more pair', '', 'more pairs'): ('1 more pair', '2 more pairs'),
    ('count_noun', 'more source file', 'has', 'more source files'):
        ('1 more source file has', '2 more source files have'),
    ('count_noun', 'more test file', '', 'more test files'): ('1 more test file', '2 more test files'),
    ('count_noun', 'more vendored file', '', 'more vendored files'): ('1 more vendored file', '2 more vendored files'),
    ('count_noun', 'nested function', '', 'nested functions'): ('1 nested function', '2 nested functions'),
    ('count_noun', 'repeated link', '', 'repeated links'): ('1 repeated link', '2 repeated links'),
    ('count_noun', 'node'): ('1 node', '2 nodes'),
    ('count_noun', 'note'): ('1 note', '2 notes'),
    ('count_noun', 'pair', 'imports'): ('1 pair imports', '2 pairs import'),
    ('count_noun', 'path'): ('1 path', '2 paths'),
    ('count_noun', 'pattern', 'is'): ('1 pattern is', '2 patterns are'),
    ('count_noun', 'parse error', '', 'parse errors'): ('1 parse error', '2 parse errors'),
    ('count_noun', 'problem'): ('1 problem', '2 problems'),
    ('count_noun', 'project finding', '', 'project findings'): ('1 project finding', '2 project findings'),
    ('count_noun', 'root'): ('1 root', '2 roots'),
    ('count_noun', 'size finding', '', 'size findings'): ('1 size finding', '2 size findings'),
    ('count_noun', 'size override', '', 'size overrides'): ('1 size override', '2 size overrides'),
    ('count_noun', 'symbolic link', '', 'symbolic links'): ('1 symbolic link', '2 symbolic links'),
    ('count_noun', 'snapshot'): ('1 snapshot', '2 snapshots'),
    ('count_noun', 'source file', '', 'source files'): ('1 source file', '2 source files'),
    ('count_noun', 'staged file', '', 'staged files'): ('1 staged file', '2 staged files'),
    ('count_noun', 'test file', '', 'test files'): ('1 test file', '2 test files'),
    ('count_noun', 'violation'): ('1 violation', '2 violations'),
    ('count_noun', 'warning'): ('1 warning', '2 warnings'),
    ('noun_for', 'Language'): ('Language', 'Languages'),
    ('noun_for', 'directory'): ('directory', 'directories'),
    ('noun_for', 'error'): ('error', 'errors'),
    ('counted_rest',): ('and 1 more', 'and 2 more'),
    ('counted_rest', 'note recorded by the snapshots', 'notes recorded by the snapshots'):
        ('and 1 more note recorded by the snapshots', 'and 2 more notes recorded by the snapshots'),
    ('counted_rest', 'unknown argument', 'unknown arguments'): ('and 1 more unknown argument', 'and 2 more unknown arguments'),
    ('named_then_counted',): ('and 1 more', 'and 2 more'),
    ('named_then_counted', 'item with a problem', 'items with a problem'):
        ('and 1 more item with a problem', 'and 2 more items with a problem'),
    ('noun_for', 'family'): ('family', 'families'),
    ('noun_for', 'finding'): ('finding', 'findings'),
    ('noun_for', 'import'): ('import', 'imports'),  # "1 more import likewise", "2 more imports likewise" (checkers/stated_imports)
    ('noun_for', 'info'): ('info', 'info'),
    ('noun_for', 'it', 'them'): ('it', 'them'),
    ('noun_for', 'it', 'they'): ('it', 'they'),
    ('noun_for', 'its', 'their'): ('its', 'their'),
    ('noun_for', 'package'): ('package', 'packages'),
    ('noun_for', 'rules file', 'rules files'): ('rules file', 'rules files'),
    ('noun_for', 'warning'): ('warning', 'warnings'),
    ('verb_for', 'belongs'): ('belongs', 'belong'),
    ('verb_for', 'defines'): ('defines', 'define'),
    ('verb_for', 'does'): ('does', 'do'),
    ('verb_for', 'exists'): ('exists', 'exist'),
    ('verb_for', 'gets'): ('gets', 'get'),
    ('verb_for', 'has'): ('has', 'have'),
    ('verb_for', 'is'): ('is', 'are'),
    ('verb_for', 'matches'): ('matches', 'match'),
    ('verb_for', 'passes'): ('passes', 'pass'),
    ('verb_for', 'still works'): ('still works', 'still work'),
    ('verb_for', 'was'): ('was', 'were'),
}


def _call_name(node):
    func = node.func
    return func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else None


def _words(node, name):
    """The words of a call as a tuple, or None when one of them is not a literal (a ** keyword hides its words: not a
    literal either, so the call fails the tests below by their verdict, named)"""
    if any(keyword.arg is None for keyword in node.keywords):
        return None
    signature = inspect.signature(SIGNATURES.get(name, HELPERS[name]))
    bound = signature.bind(*node.args, **{keyword.arg: keyword.value for keyword in node.keywords}).arguments
    words = []
    for parameter in WORD_PARAMETERS.get(name, list(signature.parameters)[1:]):
        value = bound.get(parameter, ast.Constant(""))
        if not (isinstance(value, ast.Constant) and isinstance(value.value, str)):
            return None
        words.append(value.value)
    while words and not words[-1]:
        words.pop()
    return tuple(words)


def callers(package: Path = PACKAGE):
    """Every call of the helper in package: (file, the call as written, its words or None)"""
    for path in sorted(package.rglob("*.py")):
        name = path.relative_to(package).as_posix()
        if name == "visible.py":
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and _call_name(node) in HELPERS:
                yield name, ast.unparse(node), _call_name(node), _words(node, _call_name(node))


def _used_rows():
    rows, unlisted, listed = set(), [], set()
    for file, text, name, words in callers():
        if words is not None:
            rows.add((name, *words))
        elif (file, text) in NOT_LITERAL:
            listed.add((file, text))
            taken = NOT_LITERAL[(file, text)]
            rows.update((name, *words) for words in ([] if isinstance(taken, str) else taken))
        else:
            unlisted.append(f"{file}: {text}")
    return rows, unlisted, listed


def test_every_call_whose_words_are_not_literals_is_listed():
    _, unlisted, listed = _used_rows()
    assert not unlisted, (f"calls of the rule of number whose words are not literals: {unlisted}; list each in "
                          "NOT_LITERAL with the literals it can take, or with the reason why they cannot be listed")
    assert listed == set(NOT_LITERAL), f"NOT_LITERAL lists calls no module makes: {set(NOT_LITERAL) - listed}"


def test_every_word_a_caller_passes_has_its_row():
    rows, _, _ = _used_rows()
    missing = {row: (HELPERS[row[0]](1, *row[1:]), HELPERS[row[0]](2, *row[1:])) for row in rows - set(EXPECTED)}
    assert not missing, (f"words of the rule of number without a row in EXPECTED: read the forms at 1 and at 2 and "
                         f"add the row (or give the plural): {missing}")
    assert not set(EXPECTED) - rows, f"rows no caller uses any more: {sorted(set(EXPECTED) - rows)}"


@pytest.mark.parametrize("row", sorted(EXPECTED))
def test_the_rows_are_what_the_helper_writes(row):
    name, *words = row
    assert (HELPERS[name](1, *words), HELPERS[name](2, *words)) == EXPECTED[row]


def test_a_call_of_named_then_counted_is_read_by_its_noun_and_plural(tmp_path):
    """The third helper of visible that takes a counted noun (named_then_counted, whose tail is counted_rest's) is read
    as the other two are: its noun and plural, the items, the number named and the joiner left out (not words)"""
    (tmp_path / "caller.py").write_text(
        "from headrace.visible import named_then_counted\n"
        "named_then_counted(items, joiner='; ', noun='thing with a flaw', plural='things with a flaw')\n"
        "named_then_counted(names)\n", encoding="utf-8")
    found = sorted(words for _, _, name, words in callers(tmp_path) if name == "named_then_counted")
    assert found == [(), ("thing with a flaw", "things with a flaw")]
