"""Program output quoted in the documents occurs in the source.

README.md, CONFIG.md, docs/API.md, docs/CHANGELOG.md, docs/GRAPH_JSON.md and docs/COMPATIBILITY.md quote program messages in double quotes,
or in a code span, so readers can match them against real output. A code span counts as quoted program output when it holds a
placeholder written as <word> or <.word> that does not follow a letter or digit (the type parameter of `Box<T>` is
code), holds a space, and is no command line (it starts with neither a command of COMMANDS nor an option,
and its second word is no option); NOT_OUTPUT lists the code spans that pass that rule and still are no program
output, with the reason for each. Every other code span (an identifier, a path, a command, a key, or an example of
output with real values in place of placeholders) is not checked. Every such quote is split at its placeholders (N, M, X, <...>, ..., {...}), and
each piece of at least 4 characters must occur in a string literal under src/ (adjacent literals are joined by the
parser; the {} fields of an f-string and %-style fields are placeholders there; a sentence of budgets.TABLE with the
slot {where} counts with each filling a walker gives it, budgets.Where). Inside a piece, numbers,
snake_case names and CamelCase names may stand for a field of the message, as in "risk 65/100 reaches the threshold 60 of rule
pre_write_check".

Not checked: the released sections of docs/CHANGELOG.md (history: each quotes what its release printed, and
tests/test_changelog_dated_sections.py holds it as written), headings, fenced code blocks, the other code spans,
lines of raw HTML markup (such as the logo at the top of the README, whose quotes are attribute values), quotes
that name a heading or a bold list item (cross references), and the short list of terms in TERMS below.

A language milestone is built in parallel branches, and the documents branch quotes messages that the branches of
the checks write into the code. WAITING lists those pieces with the check that tells whether that code is there:
while it is not, the piece is not looked for; once it is (after the merge), the piece is checked as every other one,
so the list can be emptied at any time after the merge without changing what the guard accepts.

What this guard does NOT hold: a quote passes when each piece is found in SOME string constant of src/, so a quote can
pass through a docstring or with its pieces taken from different messages (32 and 27 quotes did on 2026-12-05,
queue row DQ-2); it shows that the words exist in the source, not that the program prints the quote.
"""
import ast
import re
from pathlib import Path

import pytest

from headrace import __version__

from _documents import documents

ROOT = Path(__file__).resolve().parents[1]
# The documents of tests/_documents.documents but those of NOT_QUOTING, which quote other text than Headrace's output
# (the reason for each)
NOT_QUOTING = {
    "docs/AGENTS.md": "its one quote of a finding holds the partner's quoted name, which the message builds in one "
                      "field (checkers/duplication.py), so its pieces cannot occur in the source as written",
    "docs/TESTING.md": "quotes the output of the maintainers' scripts (scripts/test-matrix.sh), not of src/",
}


def documents_of(root=None) -> list:
    """The documents this guard reads"""
    return [path for path in documents(root) if path not in NOT_QUOTING]


DOCS = documents_of()
# Documents whose headings and bold item names may be referred to by name
NAME_SOURCES = DOCS + sorted(NOT_QUOTING)

# Quoted text that is not program output, with the reason for each entry. It is empty: section and item names are
# recognized as cross references, placeholders are written as <...>, and descriptive phrases are written without
# quotes. Add an entry only for a quoted term that cannot be written any other way, and say why.
TERMS = {
    "unexpectedly passing": "pytest's words for a strict expected failure that passes (docs/CONTRIBUTING.md)",
    "Applies to": "the header of the documents' tables of languages, named as a column (docs/CONTRIBUTING.md)",
}

# Code spans that the rule for quoted program output takes and that are no program output (or are assembled from
# parts, so that no piece of them stands in the source as written), with the reason for each
NOT_OUTPUT = {
    'Violation(type="<name>", ...)': "Python source: the call a checker writes (docs/CONTRIBUTING.md)",
    "KIND.<name> not in exempt": "Python source: the guard of a check's step in the engine (docs/CONTRIBUTING.md)",
    "#[cfg_attr(<condition>, ...)]": "Rust source: the attribute the Rust lint reading takes apart",
    "new ProcessStartInfo(<shell>, <arguments>)": "C# source: the call the dangerous-call pattern matches",
    "new SqlCommand(<text>)": "C# source: the call the dangerous-call pattern matches",
    ".CommandText = .CommandText + <text>": "C# source: the assignment the dangerous-call pattern matches",
    'assign("name", <literal>)': "R source: the call the implicit-global check reads",
    "and <k> more extensions": "the end of the line of unread extensions, whose count is a field of the message",
    "Not checked: <n> source files no language of this project reads (.c 282, .pyx 60, ...)":
        "the line of unread extensions, whose count and noun are one field of the message",
}

# Piece of a quote -> a function that tells whether the code that prints it is there (filled while a language
# milestone's documents branch quotes messages of a branch not yet merged; empty between milestones)
WAITING = {
}

HEADING = re.compile(r"^#{1,6} +(.+?) *#*$", re.M)
BOLD_ITEM = re.compile(r"^\s*(?:- |\d+\. )\*\*([^*]+?)\*\*", re.M)
INLINE_CODE = re.compile(r"`[^`\n]*`")
CODE_SPAN = re.compile(r"(?<!`)`([^`\n]+)`(?!`)")
# A placeholder in a code span: <word> or <.word>, not glued to a name before it (as the type parameter of Box<T> is)
CODE_PLACEHOLDER = re.compile(r"(?<![\w<])<[A-Za-z.][\w .-]*>")
COMMANDS = ("headrace", "headrace-mcp", "git", "pip", "python", "python3", "uv", "uvx", "pytest", "cd", "export")
COMMAND_LINE = re.compile(rf"^(?:-|(?:{'|'.join(map(re.escape, COMMANDS))})(?:\s|$)|\S+\s+--?\w)")
QUOTE = re.compile(r'"([^"\n]+)"')
PLACEHOLDER = re.compile(r"\.\.\.|…|<[^<>]*>|\{[^{}]*\}|`[^`]*`|\b[NMX]\b")
FIELD = "\x00"
# A token in a quote that may stand for a field of the message: a number, a snake_case name, or a CamelCase name
# (such as an exception type)
VALUE = re.compile(r"\b(?:\d+(?:\.\d+)?|[A-Za-z][A-Za-z0-9]*(?:_[A-Za-z0-9]+)+|(?:[A-Z][a-z0-9]+){2,})\b")
MIN_PIECE = 4
# A line that holds a single HTML tag, such as <img src="..." alt="...">: its quotes are attribute values
HTML_TAG_LINE = re.compile(r"^\s*</?[A-Za-z][A-Za-z0-9-]*(?:\s[^<>]*)?/?>\s*$")
EDGE = " \t:;,.("


def _literal(node):
    """The text of a string expression, with FIELD for every part that is not a literal; None if it is not one."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(v.value if isinstance(v, ast.Constant) and isinstance(v.value, str) else FIELD
                       for v in node.values)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = _literal(node.left), _literal(node.right)
        if left is not None or right is not None:
            return (left if left is not None else FIELD) + (right if right is not None else FIELD)
    return None


def _corpus():
    texts, holders = [], []
    for path in sorted((ROOT / "src").rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "Where" and len(node.args) == 2 \
                    and all(isinstance(arg, ast.Constant) for arg in node.args):
                holders.append((node.args[0].value, node.args[1].value))
            text = _literal(node)
            if text is None:
                continue
            texts.append(text)
            # str.format and %-style fields in plain literals
            formatted = re.sub(r"\{[^{}]*\}|%[-#0 +]*\d*(?:\.\d+)?[sdrfi]", FIELD, text)
            if formatted != text:
                texts.append(formatted)
    # A sentence of budgets.TABLE whose slot {where} (or {where_all}) is filled by the walker that weighed a name, with
    # what holds it in that walker's own words (budgets.Where): the program says the sentence with each such filling,
    # which no single literal holds (the lead's word on ruling 5 of brief w76 at line R-E)
    for text in list(texts):
        if "{where" in text:
            for one, every in holders:
                filled = text.replace("{where}", one).replace("{where_all}", every)
                texts.append(re.sub(r"\{[^{}]*\}", FIELD, filled))
    return "\n".join(texts)


def _names():
    names = set()
    for doc in NAME_SOURCES:
        text = (ROOT / doc).read_text(encoding="utf-8")
        names.update(n.strip().rstrip(":.") for n in HEADING.findall(text) + BOLD_ITEM.findall(text))
    return names


def is_program_output(span):
    """Whether the text of a code span counts as quoted program output (the rule in the module docstring)"""
    return (bool(CODE_PLACEHOLDER.search(span)) and " " in span.strip() and not COMMAND_LINE.match(span)
            and span not in NOT_OUTPUT)


def _quotes(doc, text=None):
    """(line number, quoted text) for the double quotes in the prose of a document and for its code spans that
    quote program output."""
    in_block = False
    text = (ROOT / doc).read_text(encoding="utf-8") if text is None else text
    for number, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith("```"):
            in_block = not in_block
            continue
        if in_block or line.startswith("#") or HTML_TAG_LINE.match(line):
            continue
        # Quotes inside inline code are code; mask it without moving the positions
        masked = INLINE_CODE.sub(lambda m: "`" + "\x01" * (len(m.group()) - 2) + "`", line)
        for m in QUOTE.finditer(masked):
            yield number, line[m.start(1):m.end(1)]
        for m in CODE_SPAN.finditer(line):
            if is_program_output(m.group(1)):
                yield number, m.group(1)


def _pieces(quote):
    return [p.strip(EDGE) for p in PLACEHOLDER.split(quote) if len(p.strip(EDGE)) >= MIN_PIECE]


def _pattern(piece):
    """A regex for a piece: numbers and snake_case names may also be a field of the message."""
    out, pos = [], 0
    for m in VALUE.finditer(piece):
        out.append(re.escape(piece[pos:m.start()]))
        out.append(f"(?:{re.escape(m.group())}|{FIELD})")
        pos = m.end()
    out.append(re.escape(piece[pos:]))
    return re.compile("".join(out))


def _found(piece, corpus):
    return piece in corpus or bool(_pattern(piece).search(corpus))


def _released_from(doc, text):
    """The first line of the released sections of the CHANGELOG (none for another document): their entries are
    history, which quotes what its release printed and the headings as its release named them ("Tool list (26 tools)"
    under the internal 0.1.2); tests/test_changelog_dated_sections.py holds them as their releases wrote them. The
    current version's own entries are not history yet: they are held to the source that ships with them, as those of
    [Unreleased] are"""
    if doc != "docs/CHANGELOG.md":
        return None
    lines = ((ROOT / doc).read_text(encoding="utf-8") if text is None else text).splitlines()
    current = ("## [Unreleased]", f"## [{__version__}]")
    return next((number for number, line in enumerate(lines, 1)
                 if line.startswith(("## [", "**Internal version ")) and not line.startswith(current)), None)


def _checked(doc, names, text=None):
    released = _released_from(doc, text)
    for number, quote in _quotes(doc, text):
        if quote.strip().rstrip(":.") in names or quote in TERMS or "://" in quote:
            continue
        if released is not None and number > released:
            continue  # history: not asked of today's source, so no release rewrites it
        yield number, quote


@pytest.fixture(scope="module")
def corpus():
    return _corpus()


@pytest.fixture(scope="module")
def names():
    return _names()


def _missing(doc, corpus, names, text=None):
    return [f"{doc}:{number}: \"{quote}\" -> {piece!r}"
            for number, quote in _checked(doc, names, text)
            for piece in _pieces(quote) if not _found(piece, corpus) and not _waiting(piece)]


@pytest.mark.parametrize("doc", DOCS)
def test_quoted_program_output_occurs_in_the_source(doc, corpus, names):
    missing = _missing(doc, corpus, names)
    assert not missing, "quoted text not found in the source:\n" + "\n".join(missing)


@pytest.mark.parametrize("line", [
    'The check prints "not checked, <reason> (invented here): <path>" and stops.',
    "The check prints `not checked, <reason> (invented here): <path>` and stops.",
], ids=["double-quotes", "code-span"])
def test_a_made_up_quote_is_found_missing_in_either_markup(line, corpus, names):
    """Mutation check: program output that is not in the source fails the guard, quoted either way"""
    assert _missing("made-up.md", corpus, names, line) == [
        'made-up.md:1: "not checked, <reason> (invented here): <path>" -> \'invented here)\'']


@pytest.mark.parametrize("span, output", [
    ("not checked, <reason>: <path>", True),
    ("function '<name>' (lines <first>-<last>, <count> lines) has the same body as '<name>' in <old file>:<line>", True),
    ("all checks (Headrace has no checks for <.ext> files)", True),
    ("<directory>/**", False),
    ("headrace init --template <name>", False),
    ("visualize --source graph-json --graph-json <path>", False),
    ("--update --only <path>", False),
    ("struct Box<T>", False),
    ("size.max_file_lines", False),
    ("note: layer 'models' matches 12 files", False),
    ("new SqlCommand(<text>)", False),
], ids=["output", "output-spaced-placeholder", "extension-placeholder", "pattern", "command", "subcommand", "options", "generic", "key",
        "example-with-values", "listed-code"])
def test_which_code_spans_are_program_output(span, output):
    assert is_program_output(span) is output


def test_code_spans_listed_as_no_output_are_still_in_the_documents():
    """Every entry of NOT_OUTPUT is still a code span of the documents that the rule takes, so the list stays small"""
    spans = {m.group(1) for doc in DOCS for line in (ROOT / doc).read_text(encoding="utf-8").splitlines()
             for m in CODE_SPAN.finditer(line)}
    assert not set(NOT_OUTPUT) - spans, sorted(set(NOT_OUTPUT) - spans)


def _waiting(piece):
    """Whether the piece waits for the code of a parallel branch that is not there yet (see WAITING)"""
    wired = WAITING.get(piece)
    return wired is not None and not wired()


def test_waiting_pieces_are_still_quoted(names):
    """Every waiting piece is still a piece of a quote in the documents, so the list stays small"""
    pieces = {piece for doc in DOCS for _, quote in _checked(doc, names) for piece in _pieces(quote)}
    assert not set(WAITING) - pieces, sorted(set(WAITING) - pieces)


def test_a_waiting_piece_is_checked_once_its_code_is_there(corpus):
    """Mutation check: a waiting piece whose code is there is looked for like any other piece"""
    assert not _waiting("a piece that waits for nothing")
    WAITING["refusing to write to a hidden path (waiting)"] = lambda: True
    try:
        assert not _waiting("refusing to write to a hidden path (waiting)")
        assert not _found("refusing to write to a hidden path (waiting)", corpus)
    finally:
        del WAITING["refusing to write to a hidden path (waiting)"]


def test_enough_quotes_are_checked(names):
    """The guard does not go quiet: most quotes in the documents are program output and are checked."""
    checked = [q for doc in DOCS for _, q in _checked(doc, names) if _pieces(q)]
    assert len(checked) >= 75, len(checked)


def test_terms_are_still_quoted():
    """Every allowed term is still quoted somewhere, so the list stays small."""
    quoted = {q for doc in DOCS for _, q in _quotes(doc)}
    assert not set(TERMS) - quoted, sorted(set(TERMS) - quoted)


@pytest.mark.parametrize("piece, found", [
    ("code quality below standard: risk 65/100 reaches the threshold 60 of rule pre_write_check", True),
    ("code quality below standard: risk 65/100 reached the threshold 60 of rule pre_write_check", False),
    ("refusing to write to a hidden path", True),
    ("refusing to write to the hidden path", False),
], ids=["fields", "changed-word", "plain", "plain-changed"])
def test_matcher(corpus, piece, found):
    assert _found(piece, corpus) is found


@pytest.mark.parametrize("line, skipped", [
    ('<img src="docs/assets/logo.svg" alt="Logo" width="220">', True),
    ('  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/logo-dark.svg">', True),
    ("</picture>", True),
    ('The tool prints "refusing to write to a hidden path" and stops.', False),
    ('Returns <b>"made-up output"</b> here.', False),
], ids=["img", "source", "closing-tag", "prose", "inline-html-in-prose"])
def test_html_tag_lines_are_markup(line, skipped):
    """Attribute values in a line of raw HTML are not program output; prose with quotes is still checked."""
    assert bool(HTML_TAG_LINE.match(line)) is skipped


def test_a_released_changelog_entry_keeps_its_heading_reference_and_the_unreleased_text_is_held_to_today_s():
    """A released section of the CHANGELOG is history: its quote of a README heading keeps the count of its release
    ("Tool list (26 tools)" under [0.1.2], the README's heading now counting 27); the unreleased text is held to the
    heading as it is today"""
    names = _names()
    released = "# Changelog\n\n## [Unreleased]\n\n- new\n\n## [0.1.2] - x\n\n- the section \"Tool list (26 tools)\"\n"
    assert _missing("docs/CHANGELOG.md", _corpus(), names, released) == []
    unreleased = "# Changelog\n\n## [Unreleased]\n\n- the section \"Tool list (26 tools)\"\n\n## [0.1.2] - x\n"
    assert _missing("docs/CHANGELOG.md", _corpus(), names, unreleased) != []


def test_a_released_changelog_entry_quotes_the_output_of_its_release():
    """A released section of the CHANGELOG quotes what its release printed, which today's source need not hold: it is
    not asked of today's source (tests/test_changelog_dated_sections.py holds it as its release wrote it), so a later
    release has no reason to rewrite it; the text of [Unreleased] is held to today's source"""
    names, made_up = _names(), '- the warning "not checked, <reason> (invented here): <path>"\n'
    released = "# Changelog\n\n## [Unreleased]\n\n- new\n\n## [0.1.2] - x\n\n" + made_up
    assert _missing("docs/CHANGELOG.md", _corpus(), names, released) == []
    unreleased = "# Changelog\n\n## [Unreleased]\n\n" + made_up + "\n## [0.1.2] - x\n"
    assert _missing("docs/CHANGELOG.md", _corpus(), names, unreleased) != []


# The modules that keep a message literal because the documents quote it (the guard matches literals, not the
# templates a message is composed from: queue row DQ-2), with the reason each one is still there. A comment of the
# source that says a text is spelled for the documents marks such a literal; the list may only shrink
# KEPT_FOR_THE_DOCUMENTS counts the modules that keep a message literal because a document quotes it; an entry is added
# only by the lead, with a reason, seen by an independent look (L2).
KEPT_FOR_THE_DOCUMENTS = {
    "config_family.py": "the conflict message spells the family file as rules.<name>.yaml in place of "
                        "config_files.family_path, whose call the guard does not follow (DQ-1, DQ-2)",
    "checkers/regex_probe.py": "the regex limit's warning writes 1,000 with its comma; a field with a format spec, "
                               "{MAX_CUSTOM_REGEX_CHARS:,}, is a field to the guard, and a plain field prints 1000 "
                               "(moved from config_normalize.py with the one admission of a custom pattern, line R-D)",
    "skip_notes.py": "the notes of every language are written out in full: composed from a table of labels and "
                     "reasons, the documents' quotes with real language names would not be found (the guard does not "
                     "follow labels taken from a table)",
}
KEPT_MARK = re.compile(r"#.*(?:the documents quote|test_doc_quotes_match_source)")


def test_no_literal_is_kept_for_the_documents_sake_but_the_listed_ones():
    found = sorted(str(path.relative_to(ROOT / "src" / "headrace")) for path in (ROOT / "src").rglob("*.py")
                   if KEPT_MARK.search(path.read_text(encoding="utf-8")))
    assert found == sorted(KEPT_FOR_THE_DOCUMENTS), found
