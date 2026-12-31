"""
CLI init proposals - what headrace init writes and prints for the path proposals of config_proposals (the refresh of
the design of init's proposals, 2026-11-29, sections 1.2 and 3, "init"; the lead's rulings L1 and L3)

The comment above each key a proposal writes (one above exemptions, which names the vendored code and the
candidates of a template, each with its counts; one above overrides for test files), each giving the counts behind its
entries; one console line per proposal after `created
.headrace/rules.yaml`; the review step that counts the proposals; and the one helper that writes a comment above a key
at any depth of the rules text (naming.override_bases is its first caller). Names from the project are shown as every
comment init writes shows them (cli_init.shown_name).
"""
import textwrap
from typing import List, Sequence, Tuple

from .visible import count_noun, noun_for, verb_for

# The width of a comment line a proposal writes, "# " included
COMMENT_WIDTH = 112
PROPOSED = "Proposed by headrace init from this project: "
TEST_FILES_TAIL = {True: "these entries report the size findings of test files as info. Remove an entry to give its "
                         "files the limits of size.",
                   False: "this entry reports the size findings of test files as info. Remove it to give its files "
                          "the limits of size."}
# The step that names the proposals where the review step names none (the layer check stays off)
REVIEW_PROPOSALS_STEP = "  - review "
RULES_FILE = ".headrace/rules.yaml"
_REVIEW_HEADS = ("  - review the layers in ", "  - review the proposed layers in ")


def comment_above_key(text: str, keys: Sequence[str], comment: str) -> str:
    """The rules text with comment (whole lines) above the line of the key at keys (a path from the top level, each
    level indented by two more spaces); text unchanged when the key is not found or comment is empty"""
    position = -1
    for depth, key in enumerate(keys):
        needle = "\n" + "  " * depth + key + ":"
        start = ("\n" + text).find(needle, position + 1)
        while start >= 0 and ("\n" + text)[start + len(needle):start + len(needle) + 1] not in ("\n", " "):
            start = ("\n" + text).find(needle, start + 1)
        if start < 0:
            return text
        position = start
    return text[:position] + comment + text[position:] if comment else text


def _lines(paragraphs: Sequence[str]) -> str:
    """The comment lines of paragraphs, each wrapped to COMMENT_WIDTH"""
    wrapped = [line for paragraph in paragraphs
               for line in textwrap.wrap(paragraph, COMMENT_WIDTH - 2, break_long_words=False, break_on_hyphens=False)]
    return "".join(f"# {line}\n" for line in wrapped)


def _skip_every_check(count: int) -> str:
    """"these files skip every check (...)", in the number of count (headrace.visible, the one rule of number)"""
    return (f"{noun_for(count, 'this file', 'these files')} {verb_for(count, 'skips', 'skip')} every check (to leave "
            f"{noun_for(count, 'it', 'them')} out of the scan too, write a pattern as a ! entry of scope).")


def _where(item, shown, total_word: str) -> str:
    """"in 1 file below a directory named third_party", "in 3 of the 4 files that the scan marks vendored"; several
    directories as one bounded list at the end (visible.bounded_names, the designer's 22 (c)): "that the scan marks
    vendored or below a directory named one of a, b, and 2 more" """
    from headrace.visible import bounded_names
    listed = bounded_names(item.directories, shown)
    several = len(item.directories) > 1
    below = (f"below a directory named one of {listed}" if several else f"below a directory named {listed}") if (
        listed) else ""
    marked = "that the scan marks vendored" if item.other else ""
    # a list of several names ends the sentence, so that its count ends its own list (the second reader's k12qb-9);
    # one directory keeps the order init has always written
    place = " or ".join(part for part in ((marked, below) if several else (below, marked)) if part)
    count = f"in {count_noun(item.files, 'file')}" if item.files == item.marked else (
        f"in {item.files} of the {item.marked} {total_word}")
    return f"{count} {place}"


def _measured(item) -> str:
    from headrace.config_proposals import _without_function_length
    return _without_function_length(item.unmeasured, item.partly)


def _vendored_text(item, shown) -> str:
    """"2 findings lie in 1 file below a directory named third_party; these files skip every check (...)." """
    from headrace.config_proposals import not_named_text
    more = f" {not_named_text(item)}." if item.not_named else ""
    return (" ".join((count_noun(item.findings, "finding", "lies", verb_plural="lie"), _where(item, shown, "files")))
            + _measured(item) + "; " + _skip_every_check(item.marked) + more)


def _candidates_text(item) -> str:
    """"2 test_presence findings lie in 2 files in places the template django names as candidates; these entries take
    every file in those places (3 files today) out of test_presence." (the lead's rulings C3 and D-g; the review's
    finding 1: the files counted are those with a finding, the entries cover the places, and the matched files are
    said as the places' number today)"""
    from headrace.config_proposals import candidate_checks
    checks = candidate_checks(item)
    these = f"{noun_for(len(item.entries), 'this entry', 'these entries')} {verb_for(len(item.entries), 'takes')}"
    found = count_noun(item.findings, f"{checks} finding", "lies", plural=f"{checks} findings", verb_plural="lie")
    return (f"{found} in {count_noun(item.files, 'file')} "
            f"in places the template {item.template} names as candidates; {these} every file in those places "
            f"({count_noun(item.marked, 'file')} today) out of {checks}.")


def exemptions_comment(items, shown) -> str:
    """The comment above exemptions, one paragraph that names every proposal written under the key in their order
    (the vendored code, the candidates of a template), each with its counts"""
    from headrace.config_proposals import CANDIDATES
    return _lines([PROPOSED + " ".join(_candidates_text(item) if item.name == CANDIDATES
                                       else _vendored_text(item, shown) for item in items)])


def overrides_comment(item) -> str:
    """The comment above overrides for the test-files proposal"""
    from headrace.config_proposals import not_named_text
    more = f" {not_named_text(item)}." if item.not_named else ""
    found = count_noun(item.findings, "size finding", "lies", plural="size findings", verb_plural="lie")
    return _lines([f"{PROPOSED}{found} in {item.files} of its "
                   f"{count_noun(item.marked, 'test file', plural='test files')}{_measured(item)}; "
                   f"{TEST_FILES_TAIL[len(item.entries) > 1]}{more}"])


def with_proposal_comments(text: str, records, shown) -> str:
    """The rules text with the comments of the proposals made (records, config_proposals.Proposal and
    config_proposal_names.NamesProposal): the shared names list's above its key"""
    exempt = [item for item in records if item.key == "exemptions"]
    tests = [item for item in records if item.key == "overrides"]
    text = comment_above_key(text, ("exemptions",), exemptions_comment(exempt, shown)) if exempt else text
    text = comment_above_key(text, ("overrides",), overrides_comment(tests[0])) if tests else text
    return with_names_comment(text, records, None)


def names_comment(item, indent: str = "  ") -> str:
    """The comment above a test_presence.patterns list of the names proposal, at its depth (indent), as H13 asks with
    the first build's prefix (the lead's ruling N4), and the clause of the lead's ruling of 2026-12-01 where some gains
    came through a test file named for a longer stem too"""
    from headrace.config_proposal_names import names_counts
    paragraph = f"{PROPOSED}{names_counts(item)}; the names are added to the default test-file names."
    lines = textwrap.wrap(paragraph, COMMENT_WIDTH - 2 - len(indent), break_long_words=False, break_on_hyphens=False)
    return "".join(f"{indent}# {line}\n" for line in lines)


def with_names_comment(text: str, records, family) -> str:
    """The rules text of family's rules (None: the shared file) with the comment above its test_presence.patterns
    when the names proposal wrote it there"""
    from headrace.config_proposal_names import NAMES
    for item in records or ():
        if item.name == NAMES and (item.shared if family is None else (not item.shared and item.family == family)):
            text = comment_above_key(text, ("test_presence", "patterns"), names_comment(item))
    return text


def proposal_lines(records, shown) -> List[str]:
    """The console lines of the proposals made, after `created .headrace/rules.yaml`"""
    from headrace.config_proposals import proposal_sentence
    return [f"note: {proposal_sentence(item, shown)}" for item in records]


def family_file(family: str) -> str:
    """The path init writes the family file of family to (cli_init_families.family_files)"""
    from headrace.config_files import family_path
    return family_path(family)


def proposal_file(item, single_file: bool) -> str:
    """The file init writes a proposal to: a names list of another family to that family's file (one place with
    cli_init_families.family_files, which writes it), unless single_file puts it in .headrace/rules.yaml"""
    shared = getattr(item, "shared", True)
    return family_file(item.family) if not shared and not single_file else RULES_FILE


def _counted_in(count: int, path: str) -> str:
    return f"the {'proposal' if count == 1 else f'{count} proposals'} in {path}"


def counted_review_step(steps: Tuple[str, ...], records, single_file: bool = False) -> Tuple[str, ...]:
    """The next steps with the review step that counts the proposals in each file they were written to ("review the
    layers and the 3 proposals in .headrace/rules.yaml"; "review the layers in .headrace/rules.yaml and the proposal in
    .headrace/rules.php.yaml", the review's M1), or, where the review step names no layers to review, a step before it
    that names them, one line either way; records: the proposals made (a number: that many in .headrace/rules.yaml)"""
    records = [None] * records if isinstance(records, int) else records
    if not records:
        return steps
    files: dict = {}
    for item in records:
        path = proposal_file(item, single_file)
        files[path] = files.get(path, 0) + 1
    shared = files.pop(RULES_FILE, 0)
    others = " and ".join(_counted_in(count, path) for path, count in files.items())
    step = steps[1]
    for head in _REVIEW_HEADS:
        if step.startswith(head + RULES_FILE):
            first = f"{head[:-4]} and {_counted_in(shared, RULES_FILE)}" if shared else head + RULES_FILE
            return (steps[0], first + (f" and {others}" if others else "") + step[len(head + RULES_FILE):]) + steps[2:]
    said = ([_counted_in(shared, RULES_FILE)] if shared else []) + ([others] if others else [])
    return (steps[0], REVIEW_PROPOSALS_STEP + " and ".join(said)) + steps[1:]


def measured_proposals(proposals: bool, root, force: bool) -> bool:
    """Whether init measures the proposals: asked for, and for a rules file it writes anew (with force, or where none
    exists): beside a rules file it keeps nothing of a proposal is written (ruling 12 of the design; R1)"""
    import os
    return proposals and (force or not os.path.lexists(os.path.join(str(root), ".headrace", "rules.yaml")))


def rules_body(rules, notes, records, rules_comment, shown_name) -> str:
    """The YAML text of the rules init writes, with the comments above naming.override_bases and above the keys of
    the proposals made (rules_comment and shown_name: cli_init's)"""
    from headrace.rule_ui import dump_rules_yaml
    return with_proposal_comments(with_override_bases_notes(dump_rules_yaml(rules), notes, rules_comment), records,
                                  shown_name)


def with_override_bases_notes(text: str, notes, rules_comment) -> str:
    """The rules text with the notes of the naming.override_bases that generate_rules proposed (ruling A9.15) as a
    comment above the key; the text unchanged when it proposed none (moved from cli_init)"""
    from headrace.config_override_bases import OVERRIDE_BASES_NOTE
    prefix = OVERRIDE_BASES_NOTE.split("{", 1)[0]
    comment = "".join(rules_comment("{note}", indent="  ", note=note) for note in notes if note.startswith(prefix))
    return comment_above_key(text, ("naming", "override_bases"), comment)

