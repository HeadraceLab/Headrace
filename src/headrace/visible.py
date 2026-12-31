"""
Visible - a text taken from the project (a file or directory name, a name from the code, a key or a value of a
configuration file) as Headrace writes it for a person

Depends on nothing else in Headrace. One character rule for a text a person reads: a control character (the Unicode categories Cc, Zl, Zp and Cs,
and U+FFFE and U+FFFF), a bidirectional control (BIDI_CLASS) and a format character (Cf) is written as a visible
escape (\\n, \\r, \\t, \\xNN, \\uNNNN), so that no escape sequence reaches a terminal and a finding stays on
the lines Headrace gives it. cli_init writes the comments of the rules file
with the same rule.

And one rule of number: a counted noun and its verb ("1 file passes", "2 files pass") are written by count_noun,
noun_for and verb_for (class K). A line that names the items of one kind names the first five (first_named).

And the one holder of how a sentence shows the repository's input (K6): a value cut to a width, "..." included
(cut_text, cut_shown), a list named in part with the rest counted (named_then_counted, counted_rest), and the names of
the repository a sentence of generate_rules shows, bounded as a whole (bounded_names, NAMES_IN_A_SENTENCE_CHARS).

And the rule of a quoted word, for a text an agent reads (the MCP instructions' values and the names in the notes of
the MCP tool generate_rules): each character on one line (_plain, with the look-alikes of the quote of
CONFUSABLES_OF_QUOTE written as a quote: WRITTEN_AS_QUOTE), then between single quotes with an inner ' doubled
(quoted; unquoted is the other direction; repository_name for a name of a tool answer).
"""

import re
import unicodedata

# Exactly the characters of the rule: Cc is U+0000 to U+001F and U+007F to U+009F, Zl U+2028, Zp U+2029, Cs the
# surrogates (tests/test_visible_text.py compares it with unicodedata over every code
# point). CONTROL_CLASS is the character class itself, which the Mermaid writers use with their own replacements
CONTROL_CLASS = "[\x00-\x1f\x7f-\x9f\u2028\u2029\ud800-\udfff\ufffe\uffff]"
# The bidirectional controls, which make a line read otherwise than it is (U+061C, U+200E, U+200F, U+202A to U+202E,
# U+2066 to U+2069): written as escapes too (the lead's ruling on the second opinion's review, 2026-11-30)
BIDI_CLASS = "\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069"
# The format characters, Unicode category Cf (U+00AD, U+200B, U+FEFF, the bidirectional controls among them), which
# a terminal shows as nothing: written as escapes too (the lead's ruling on the review of small-2, N1, 2026-12-01);
# U+00A0 and the other spaces stay as they are. Read from the blocks that hold them (about 5 ms at import);
# tests/test_visible_text.py compares the rule with unicodedata over every code point
_FORMAT_BLOCKS = ((0x0000, 0x3000), (0xFE00, 0x10000), (0x11000, 0x20000), (0xE0000, 0xE1000))
FORMAT_CLASS = "".join(re.escape(chr(code)) for low, high in _FORMAT_BLOCKS for code in range(low, high)
                       if unicodedata.category(chr(code)) == "Cf")
_HIDDEN = re.compile(CONTROL_CLASS[:-1] + BIDI_CLASS + FORMAT_CLASS + "]")
_NAMED = {"\n": "\\n", "\r": "\\r", "\t": "\\t"}


def visible_char(character: str) -> str:
    """character as the rule writes it: a control character as its escape, every other character as it is"""
    if not _HIDDEN.match(character):
        return character
    code = ord(character)
    return _NAMED.get(character) or (f"\\x{code:02x}" if code <= 0xFF else f"\\u{code:04x}")


def shown_value(value) -> str:
    """A value from the environment, the command line or the rules file as a message quotes it: a string between
    single quotes as it is written (a backslash stays one backslash), any other value as its literal (5, None); a
    control character is left to visible, the one escape of every printed text (class E: no second escape)"""
    return f"'{value}'" if isinstance(value, str) else repr(value)


def value_kind(value) -> str:
    """What a value of a configuration is, in the words of the messages that say what was given ("not a number")"""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true or false"
    if isinstance(value, (int, float)):
        return "a number"
    if isinstance(value, str):
        return "a string"
    if isinstance(value, dict):
        return "a mapping"
    return "an empty list" if isinstance(value, list) and not value else "a list"


def visible(text) -> str:
    """text (str() of a value) as Headrace writes it for a person: as it is when it holds no control character;
    otherwise each control character as visible_char writes it and each backslash doubled, so that an escape is never
    part of a name"""
    text = str(text)
    if not _HIDDEN.search(text):
        return text
    return _HIDDEN.sub(lambda match: visible_char(match.group()), text.replace("\\", "\\\\"))


def _shown_width(line: str, end: int) -> int:
    """The columns that the first end characters of line take where visible writes line (a column past its end is one
    column)"""
    if not _HIDDEN.search(line):
        return end
    return sum(len(visible_char(char)) + (char == "\\") for char in line[:end]) + max(end - len(line), 0)


_CARET = re.compile(r"( *)\^")


def visible_lines(text) -> str:
    """text (str() of a value) whose line breaks are Headrace's own, as Headrace writes it for a person: each line (split
    at a line feed alone) through visible, so that a name inside cannot add a line; a line of spaces and one caret right
    below a line (a YAML error's snippet) points at the same character of that line as visible writes it, so that a
    tab, a format character or a backslash before it does not move it (TX-1)"""
    lines = str(text).split("\n")
    shown = []
    for index, line in enumerate(lines):
        caret = _CARET.fullmatch(line) if index else None
        shown.append(" " * _shown_width(lines[index - 1], len(caret.group(1))) + "^" if caret else visible(line))
    return "\n".join(shown)


def one_line(text) -> str:
    """text (str() of a value) on one line, as a finding or a result gives a multi-line reason (a YAML error with its
    snippet): its words joined by one space, every run of white space (a tab and a line break among them) one space.
    The one place of that form (TX-1): check's finding and rules check give a reason alike"""
    return " ".join(str(text).split())


# ---------- A counted noun (guard 8 of the systemic guards plan, class K: number agreement) ----------
# The one place where a count chooses between the singular and the plural of a word that a person reads: every
# sentence of the program writes "1 file" and "2 files" through count_noun, noun_for and verb_for
# (tests/test_counted_nouns_hygiene.py lists the hand-made sites left, a list that only shrinks)
_NOUN_PLURALS = {"info": "info"}  # the severity info has no plural ("2 info"), as the summary line writes it
# The closed list of verbs the rule takes, each with its plural, and the adverbs that may stand before one ("still
# works"); any other verb is given with its plural (the lead's ruling on the review's L1: a wrong form is never written
# in silence, a programming error is raised instead)
VERB_PLURALS = {"is": "are", "was": "were", "has": "have", "does": "do", "belongs": "belong", "defines": "define",
                "exists": "exist", "gets": "get", "imports": "import", "lies": "lie", "matches": "match",
                "passes": "pass", "takes": "take", "works": "work"}
ADVERBS = ("still", "also", "always", "never", "only")
_HISSING = ("ss", "x", "z", "ch", "sh")
# Nouns whose plural is not the rule's although their ending looks regular
_IRREGULAR = frozenset(("child", "criterion", "datum", "foot", "goose", "man", "medium", "mouse", "person", "tooth",
                        "woman"))


def _refused(text: str, plural: str, why: str) -> ValueError:
    return ValueError(f"the rule of number does not decide '{text}' ({why}): give its plural (plural={plural})")


def _noun_plural(noun: str) -> str:
    """The rule's plural of noun, or ValueError for a noun it does not take (noun_for says which)"""
    word = noun.lower()
    if word in _NOUN_PLURALS:
        return _NOUN_PLURALS[word]
    why = ("not one word of letters" if not noun.isalpha() else
           "a single s at its end: plural already, or irregular" if word.endswith("s") and word[-2:] != "ss" else
           "an irregular plural" if word in _IRREGULAR or word.endswith(("f", "fe", "o")) else "")
    if why:
        raise _refused(noun, "'...'", why)
    if word.endswith("y") and len(word) > 1 and word[-2] not in "aeiou":
        return noun[:-1] + "ies"
    return noun + ("es" if word.endswith(_HISSING) else "s")


def noun_for(count: int, noun: str, plural: str = "") -> str:
    """noun as count asks for it, without the count: noun when count is 1, otherwise plural when given (it, them;
    this entry, these entries) or the rule's plural. The rule takes only a noun of one word of letters and these
    endings: a consonant and y take ies (entry, entries), a hissing end (ss, x, z, ch, sh) takes es (class, classes),
    the severity info stays info, every other noun takes s (file, files). It refuses, with ValueError at any count
    unless plural is given: a noun already plural or ending in a single s (files, analysis, status), a noun of
    several words (line of code, known finding), a noun with a parenthesis or any other sign (file(s), sub-project),
    an irregular noun (child, person, man, woman, foot, tooth, mouse, goose, criterion, datum, medium) and the endings
    f, fe and o (leaf, knife, hero)"""
    plural = plural or _noun_plural(noun)
    return noun if count == 1 else plural


def _verb_plural(verb: str) -> str:
    words = verb.split(" ")
    index = next((i for i, word in enumerate(words) if word in VERB_PLURALS), None)
    if index is None or any(word not in ADVERBS for word in words[:index]):
        raise _refused(verb, "'...' or verb_plural='...'", "a verb outside the closed list, or a word before it "
                       "that is not one of its adverbs")
    return " ".join(words[:index] + [VERB_PLURALS[words[index]]] + words[index + 1:])


def verb_for(count: int, verb: str, plural: str = "") -> str:
    """verb, written in the singular, as count asks for it: as written when count is 1, otherwise plural when given
    (verb_for(n, "goes", "go")) or the rule's plural. The rule takes only this closed list of verbs, each as the first
    verb of the words: "is" ("are"), "was" ("were"), "has" ("have"), "does" ("do"), "belongs" ("belong"), "defines"
    ("define"), "exists" ("exist"), "gets" ("get"), "imports" ("import"), "lies" ("lie"), "matches" ("match"),
    "passes" ("pass"), "takes" ("take"), "works" ("work"); before the verb only the adverbs "still", "also", "always",
    "never" and "only", and after it any words, as they are ("does not follow", "still works"). Any other verb raises
    ValueError at any count unless plural is given"""
    plural = plural or _verb_plural(verb)
    return verb if count == 1 else plural


def count_noun(count: int, noun: str, verb: str = "", plural: str = "", verb_plural: str = "") -> str:
    """The count and noun as count asks for it ("1 file", "2 files", "0 entries"), and the verb that agrees when one is
    given ("1 file passes", "2 files pass"); plural and verb_plural, when given, are the noun's and the verb's plural
    (noun_for and verb_for say which words the rule takes without them)"""
    text = f"{count} {noun_for(count, noun, plural)}"
    return f"{text} {verb_for(count, verb, verb_plural)}" if verb else text


# How many items a line that names the items of one kind shows (the unreadable directories, the symbolic links the scan
# did not enter); the line counts them all before the names, and the JSON outputs keep every one
FIRST_NAMED = 5


# The words that start with a vowel letter and a consonant sound ("a union", "a user"): they take "a"
_CONSONANT_SOUND = ("uni", "use", "usu", "uti", "one")


def with_article(noun: str) -> str:
    """The noun with its indefinite article: "an" before a vowel sound ("an extension", "an object"), "a" otherwise
    ("a struct", "a union")"""
    vowel = noun[:1].lower() in "aeiou" and not noun.lower().startswith(_CONSONANT_SOUND)
    return f"{'an' if vowel else 'a'} {noun}"


def first_named(names) -> str:
    """The names joined with ", ", the first FIRST_NAMED of them, then ", ..." when there are more"""
    names = list(names)
    return ", ".join(names[:FIRST_NAMED]) + (", ..." if len(names) > FIRST_NAMED else "")


# ---------- How a sentence shows the repository's input (K6: one holder of the width and of the count) ----------
# The width of a sentence taken whole from the repository where its site has no width of its own (a note a trend
# snapshot recorded): the width config_not_read already gives a sentence of the rules (SHOWN_WORDS_CHARS)
SHOWN_LINE_CHARS = 400
ELLIPSIS = "..."


def cut_text(text, width: int) -> str:
    """text (str() of a value) cut by the one rule of width (rule (B) of the lead's ruling on K6, 2026-12-22): at most
    width characters, ELLIPSIS included, when it is longer; as it is otherwise. Not escaped: for a text that its printer
    writes through visible (the one escape of every printed text, class E: no second escape)"""
    text = str(text)
    if len(text) <= width:
        return text
    return text[:max(width - len(ELLIPSIS), 0)] + ELLIPSIS[:width]


def cut_shown(text, width: int) -> str:
    """text as a sentence shows it: cut by cut_text first, then escaped once by visible, so that an escape is never
    split; a text within width and with no control character is given as it is"""
    return visible(cut_text(text, width))


def counted_rest(rest: int, noun: str = "", plural: str = "") -> str:
    """The tail of a list a sentence names in part: "and N more", with the noun as the count asks for it when one is
    given ("and 1 more unknown argument", "and 3 more unknown arguments"; noun_for says which nouns need plural)"""
    return f"and {rest} more" + (f" {noun_for(rest, noun, plural)}" if noun else "")


def named_then_counted(items, named: int = FIRST_NAMED, joiner: str = ", ", noun: str = "", plural: str = "") -> str:
    """The items a sentence names, joined with joiner: the first named of them in their order, then counted_rest of the
    others ("a, b, c, d, e, and 7 more"); every item, with no tail, when there are no more. The count of the rest is
    always given: never ", ..." without a number"""
    items = [str(item) for item in items]
    shown = items[:named]
    rest = len(items) - len(shown)
    return joiner.join(shown + ([counted_rest(rest, noun, plural)] if rest > 0 else []))


# The width of the part of a sentence that quotes the repository (one name, or the rendering of a list of names as a
# whole): the one rule of the designer's answer 22 (c) of 2026-12-22, "width with `...` counted in it", in every
# output; the one place its number is turned. 48: the designer's answer 3 (b) of 2026-12-23 (Row A), counted on the
# transformed value with the quotes and their doubling outside it, the one number he wrote for a value's width;
# a list under it shows as many of the first five as fit (his condition 1). Not SHOWN_LINE_CHARS, which
# stays the width of a whole sentence taken from the repository
NAMES_IN_A_SENTENCE_CHARS = 48


def bounded_names(names, shown=str, width: int = NAMES_IN_A_SENTENCE_CHARS, joiner: str = ", ") -> str:
    """The names of the repository a sentence shows (one name, or a list), bounded as a whole by the one rule (the
    designer's 22 (c), refined by his condition 1 on answer 3 of 2026-12-23), DEFINED as: among the renderings "the
    first k names, the k-th cut with ELLIPSIS (cut_text) only where it does not fit whole, then the count of all the
    others whenever others are left (counted_rest)", for k from FIRST_NAMED (or the list's length) down to one, the one
    with the largest k that fits width; a cut name keeps at least one character before ELLIPSIS. No room is set aside
    anywhere: each k is tried whole. Each name shown is written by shown (str; the MCP tool generate_rules quotes it,
    repository_name), whose quotes and their doubling stand outside the width. "" for none"""
    names = [str(name) for name in names]
    if not names:
        return ""
    for count in range(min(FIRST_NAMED, len(names)), 0, -1):
        rest = len(names) - count
        tail = len(joiner) + len(counted_rest(rest)) if rest else 0
        head = len(joiner.join(names[:count - 1])) + (len(joiner) if count > 1 else 0)
        room = width - head - tail
        last = names[count - 1]
        if len(last) > room and room <= len(ELLIPSIS):
            continue  # this k does not fit
        last = last if len(last) <= room else cut_text(last, room)
        parts = [shown(name) for name in names[:count - 1]] + [shown(last)]
        return joiner.join(parts + ([counted_rest(rest)] if rest else []))
    # nothing fits (the count alone fills the width: at 48 only a count of 34 digits or more): the first name, cut to
    # the least that still shows a character, and the count whole, so this text alone is longer than width
    return joiner.join([shown(cut_text(names[0], len(ELLIPSIS) + 1)), counted_rest(len(names) - 1)])


# ---------- How a word of the repository is quoted in a sentence (the MCP instructions' values and a tool answer's names) ----------
# Moved from mcp_sections (the lead's ruling (a) on K12 line Q, 2026-12-23): the rule is how a word of the repository is
# written into a sentence, not a fact of the MCP sections; mcp_sections imports it back for the instructions, and the
# tools ask it here (a tool depends on no module of the MCP server)
# The characters a reader takes for a single quote: Unicode's confusables of U+0027, the source's whole set of the
# characters it maps to U+0027 alone (the designer's answer 1 of 2026-12-18: "name
# the source (UTS 39 confusables.txt at a pinned version), keep the table with its source, and pin it with a test";
# his answer to question 2 of 2026-12-17, "(a), map them before doubling", for a look-alike is "a false boundary").
# Entered from the file by a script kept outside the repository, never by hand (confusables_of_quote.py of the repair);
# tests/test_instructions_value_marks.py pins the table as entered
CONFUSABLES_SOURCE = ("Unicode Security Mechanisms for UTS #39, confusables.txt, Version 18.0.0 (Date 2026-08-06), "
                      "763,128 bytes, sha256 6ed3ee967c9dfdf6677d563c9985182fbc50a2efb7d6059cd57b2e2ce18f5b92, "
                      "https://www.unicode.org/Public/security/latest/confusables.txt; taken from the file fetched on "
                      "2026-12-18; the lines whose target is U+0027 alone, 37")
CONFUSABLES_OF_QUOTE = frozenset((
    0x0060,  # GRAVE ACCENT
    0x00B4,  # ACUTE ACCENT
    0x02B9,  # MODIFIER LETTER PRIME
    0x02BB,  # MODIFIER LETTER TURNED COMMA
    0x02BC,  # MODIFIER LETTER APOSTROPHE
    0x02BD,  # MODIFIER LETTER REVERSED COMMA
    0x02BE,  # MODIFIER LETTER RIGHT HALF RING
    0x02C8,  # MODIFIER LETTER VERTICAL LINE
    0x02CA,  # MODIFIER LETTER ACUTE ACCENT
    0x02CB,  # MODIFIER LETTER GRAVE ACCENT
    0x02F4,  # MODIFIER LETTER MIDDLE GRAVE ACCENT
    0x0384,  # GREEK TONOS
    0x055A,  # ARMENIAN APOSTROPHE
    0x055B,  # ARMENIAN EMPHASIS MARK
    0x055D,  # ARMENIAN COMMA
    0x05D9,  # HEBREW LETTER YOD
    0x05F3,  # HEBREW PUNCTUATION GERESH
    0x07F4,  # NKO HIGH TONE APOSTROPHE
    0x07F5,  # NKO LOW TONE APOSTROPHE
    0x144A,  # CANADIAN SYLLABICS WEST-CREE P
    0x16CC,  # RUNIC LETTER SHORT-TWIG-SOL S
    0x1FBD,  # GREEK KORONIS
    0x1FBF,  # GREEK PSILI
    0x1FFE,  # GREEK DASIA
    0x2018,  # LEFT SINGLE QUOTATION MARK
    0x2019,  # RIGHT SINGLE QUOTATION MARK
    0x201B,  # SINGLE HIGH-REVERSED-9 QUOTATION MARK
    0x2032,  # PRIME
    0x2035,  # REVERSED PRIME
    0x2CFF,  # COPTIC MORPHOLOGICAL DIVIDER
    0xA78B,  # LATIN CAPITAL LETTER SALTILLO
    0xA78C,  # LATIN SMALL LETTER SALTILLO
    0xFF07,  # FULLWIDTH APOSTROPHE
    0xFF40,  # FULLWIDTH GRAVE ACCENT
    0x16F51,  # MIAO SIGN ASPIRATION
    0x16F52,  # MIAO SIGN REFORMED VOICING
    0x1E94B,  # ADLAM NASALIZATION MARK
))
# The one criterion of which confusables are written as a quote: every member but a letter of an alphabet (Unicode
# general categories Lo, Lu and Ll), so that an honest name in a script whose letter the source maps to U+0027 (a Hebrew
# yod, a saltillo) keeps its letter; the modifier letters, the marks, the punctuation and the accents are written as a
# quote. Its ground is the reader: an agent that reads code points does not take a letter for a quote (a person reading
# by eye may), so the exception is to be looked at again if the reader changes (the designer's answer 1 of 2026-12-18,
# evening: "one line beside it says that members in general categories Lo, Lu and
# Ll are kept as written")
_LETTERS = ("Lo", "Lu", "Ll")
# The characters the instructions write as a single quote, in a value and in the project directory, in two groups
# each with its own reason: the confusables of U+0027 by the criterion; and the double quote (the guide: a value is put
# on one line "with double quotes as single ones"; the source maps it to two quotes, not one). Written as a quote
# before the count and before the doubling. (A third rule beside them, not a table: a combining mark that would land
# on a quote is written as a blank, mcp_sections._one_line and repository_name, for a mark changes how a real quote
# looks: his answer 3 of 2026-12-18)
WRITTEN_AS_QUOTE = {
    "confusables of U+0027 but letters of an alphabet": frozenset(
        code for code in CONFUSABLES_OF_QUOTE if unicodedata.category(chr(code)) not in _LETTERS),
    "the double quote": frozenset((0x22,)),
}
_WRITTEN_AS_QUOTE = frozenset(chr(code) for group in WRITTEN_AS_QUOTE.values() for code in group)
# What stands directly before a quote of a value and would be read as part of it: a backslash, which a reader can
# take for an escape of the quote (his answer 2 of 2026-12-18: "blank a backslash standing directly before a quote of
# a value"), and a double combining mark (combining classes 233 and 234), which ties the character before it to the
# quote (his answer 3: "extending to a mark that reaches the closing quote is the completion of the transformation")
_DOUBLE_MARKS = (233, 234)


def _before_a_quote(character: str) -> bool:
    """Whether character, standing directly before a quote of a value, is written as a blank"""
    return character == "\\" or unicodedata.combining(character) in _DOUBLE_MARKS


def _plain(character: str) -> str:
    """A character as the instructions write it: one of _WRITTEN_AS_QUOTE as a single quote, one of Unicode category
    C (a control, format, surrogate, private-use or unassigned character) as a space, any other as it is"""
    if character in _WRITTEN_AS_QUOTE:
        return "'"
    return " " if unicodedata.category(character).startswith("C") else character


def quoted(text: str) -> str:
    """A value as the instructions quote it: between single quotes, an inner ' doubled (the designer's answer 1 of
    2026-12-12; unquoted is the other direction)"""
    return "'" + text.replace("'", "''") + "'"


def repository_name(name) -> str:
    """A name of the repository (a directory, a file, a glob) as it stands in the sentence of a tool answer: each
    character written as below, then quoted (quoted, ' doubled) so that the reader sees where the repository's words end (the designer's
    answer to question 17 of 2026-12-22, "quoting by the instructions' rule (`'` doubled)"; step one: the notes of
    generate_rules). Each character as the instructions write one of a value (_plain: a look-alike of the quote and `"`
    as `'`, a control or format character as a blank), any other line break as a blank, a combining mark that would sit
    on a quote or on nothing as a blank, a backslash or double combining mark directly before a quote (_before_a_quote)
    as a blank; nothing is dropped or joined: a blank is part of the name, at either end too (" a" stands as ' a'; the
    instructions' stripping, mcp_sections._one_line, is their own). It cuts nothing: the width of the designer's 22 (c) is the
    sentence's, applied where the sentence is made, on every road (visible.bounded_names, which calls this on each
    name it shows)"""
    made: list = []
    for character in str(name):
        character = _plain(character)
        if character.isspace() or (unicodedata.category(character).startswith("M") and (not made or made[-1] in " '")):
            character = " "
        if character == "'" and made and _before_a_quote(made[-1]):
            made[-1] = " "
        made.append(character)
    if made and _before_a_quote(made[-1]):  # the closing quote follows
        made[-1] = " "
    return quoted("".join(made))


def unquoted(text: str) -> str:
    """The value a quoted value holds (the other direction of quoted): the value as shown, not as the rules file wrote
    it, since the transformations of mcp_sections._one_line (a confusable written as a quote, a backslash before a quote removed)
    are not undone"""
    if len(text) < 2 or text[0] != "'" or text[-1] != "'":
        raise ValueError("not a quoted value")
    return text[1:-1].replace("''", "'")
