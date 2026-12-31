"""
CLI init families - what headrace init writes per language family in a project of several (step D3 of rules per
language; design 0.3.3, section 6, row "init and generate_rules"; decision 4; the designer's answer C5)

The rules come from generate_rules' languages key (config_infer_families.family_rules_to_write): one family file
.headrace/rules.<family>.yaml per family with rules, each with a header comment that names the family and what it holds
and points to rules check for the rules in effect; with --single-file, a languages section of the shared file
instead. A family with nothing that differs from its built-in defaults gets no file and no section, and init prints
one line naming those families.
"""
from typing import Dict, List, Optional, Tuple

from headrace.visible import noun_for, verb_for, visible

FAMILY_FILE_HEADER = (
    "# Headrace rules of the family {family}, created by headrace init: its size limits, the built-in values init "
    "wrote (what is written here is used), and the keys whose values differ from the rules already in effect for this "
    "family\n"
    "# They lie over .headrace/rules.yaml for the files of this family, key by key (CONFIG.md, section 1, \"Rules per "
    "language\")\n"
    "# The rules in effect for each family, the built-in defaults included: headrace rules check --families\n")
# The first line for the family of a language's standard template (init --template), in place of the header's first
FAMILY_TEMPLATE_FIRST_LINE = ("# Headrace rules of the family {family}, created by headrace init from the template {template}: "
                              "the template's rules in full")
TEMPLATE_SECTION_COMMENT = ("{family}: the rules of the template {name} in full; the rules in effect for each "
                            "family: headrace rules check --families")
SECTION_COMMENT = ("{family}: its size limits, the built-in values init wrote, and the keys whose values differ from the "
                   "rules already in effect for this family; the rules in effect for each family: headrace rules "
                   "check --families")
NOTHING_DIFFERS = {False: "no family file for {families}: nothing in {their} rules differs from the rules already in "
                          "effect",
                   True: "no languages section for {families}: nothing in {their} rules differs from the rules already "
                         "in effect"}


def family_file_text(family: str, rules: Dict, template: Optional[str] = None, comment: str = "", records=()) -> str:
    """The text of the family file of family: the header comment (its first line naming template, the language's
    standard template written into it, when given), then the rules, comment (cli_init_notes.family_naming_comments')
    above their naming"""
    from headrace.cli_init_notes import above_naming
    from headrace.languages import family_label
    from headrace.rule_ui import dump_rules_yaml
    header = FAMILY_FILE_HEADER.format(family=family_label(family))
    if template is not None:
        header = FAMILY_TEMPLATE_FIRST_LINE.format(family=family_label(family), template=template) + "\n" + (
            header.split("\n", 1)[1])
    from headrace.cli_init_proposals import with_names_comment
    from headrace.config_size_block import family_text
    return header + "\n" + family_text(family, rules, with_names_comment(above_naming(dump_rules_yaml(rules), comment),
                                                                        records, family))


def languages_section_text(languages: Dict[str, Dict], template: Optional[str] = None,
                           comments: Optional[Dict[str, str]] = None, records=()) -> str:
    """The languages section of the shared file (section_rules' families): per family a comment, as the header of a
    family file says it (naming template for its family), when it holds more than its size, and its rules, with
    comments[family] above their naming and the comment of the size block above a size (config_size_block, the one
    builder of the block, design D) with BLOCK_COMMENT above the section; "" without families"""
    from headrace.cli_init_notes import above_naming
    from headrace.cli_init_proposals import with_names_comment
    from headrace.config_size_block import BLOCK_COMMENT, family_text
    from headrace.languages import family_label
    from headrace.rule_ui import dump_rules_yaml, template_family
    if not languages:
        return ""
    text = (BLOCK_COMMENT if any("size" in rules for rules in languages.values()) else "") + "languages:\n"
    for family, rules in languages.items():
        said = (comments or {}).get(family, "") if "naming" in rules else ""
        written = family_text(family, rules, with_names_comment(above_naming(dump_rules_yaml(rules), said), records,
                                                                family))
        body = "".join(f"    {line}\n" for line in written.splitlines())
        comment = (TEMPLATE_SECTION_COMMENT if family == template_family(template) else SECTION_COMMENT).format(
            family=family_label(family), name=template)  # names from the registry, no text of the project
        text += (f"  # {comment}\n" if family_file_rules({family: rules}) else "") + f"  {family}:\n" + body
    return text


def family_file_rules(languages: Dict[str, Dict]) -> Dict[str, Dict]:
    """The rules of each family but its size limits (generate_rules' languages key without the block of design D):
    what a family file holds; a family with nothing else is left out"""
    found = {family: {key: value for key, value in rules.items() if key != "size"} for family, rules in languages.items()}
    return {family: rules for family, rules in found.items() if rules}


def section_rules(languages: Dict[str, Dict], single_file: bool, primary: Optional[str], root) -> Dict[str, Dict]:
    """The rules of each family that the languages section of .headrace/rules.yaml holds (the designer's ruling 3 of
    2026-12-14): with single_file every family's rules, its size limits included; otherwise the primary family's
    (primary: scanned_languages', None without one, Q12), whose rules init writes into no family file: its size
    limits. A family whose file beside the rules file is a source of its rules (source_families) gets no size here:
    a languages entry beside such a file is not read (CONFIG.md, section 1), so never both places for one family"""
    beside = source_families(root)
    section: Dict[str, Dict] = {}
    for family, rules in languages.items():
        if not (single_file or family == primary):
            continue
        kept = {key: value for key, value in rules.items() if key != "size" or family not in beside}
        if kept:
            section[family] = kept
    return section


def shared_family(scanned) -> Optional[str]:
    """The family whose rules init writes into the shared file (the designer's ruling 3): the primary family
    (scanned: config_infer_families.scanned_languages'), or in a project of one family that family (whose rules are
    the shared file's whatever the primary, as family_rules_to_write writes no family file there); None otherwise"""
    from headrace.config_infer_families import families_of
    families = list(families_of(scanned))
    return scanned.primary or (families[0] if len(families) == 1 else None)


def family_file_languages(languages: Dict[str, Dict], primary: Optional[str]) -> Dict[str, Dict]:
    """The rules of each family init writes into its family file (without single_file): every family but the primary,
    its size limits included (the designer's ruling 3)"""
    return {family: rules for family, rules in languages.items() if family != primary and rules}


def nothing_differs_line(languages, written: Dict[str, Dict], single_file: bool) -> Optional[str]:
    """The one line init prints for the families of a project of several (languages, config_infer_families.
    scanned_languages: the project-language families, and Python or JS/TS only when the template names it; the
    designer's answer Q11) that could get a family file (a section with single_file), the families other than the
    primary, whose rules are the shared file's (R3-20; the lead's ruling; every family when the primary has no file,
    Q12), and get none because nothing in their rules differs from the rules already in effect; None when there is no
    such family, or one family only"""
    from headrace.config_infer_families import families_of
    from headrace.languages import family_label
    families = families_of(languages)
    left = [family for family in families if family != languages.primary and family not in written]
    if len(families) < 2 or not left:
        return None
    return NOTHING_DIFFERS[single_file].format(families=", ".join(family_label(family) for family in left),
                                               their=noun_for(len(left), "its", "their"))


def source_families(root) -> set:
    """The families whose file beside .headrace/rules.yaml is a source of their rules (config_family_levels.is_source),
    read from disk: init's guard reads no rules file (cli_init._fresh_guard)"""
    from headrace.config_family_levels import is_source
    return {family for _, family, read in _family_files_found(root) if is_source(family, read)}


def family_files(languages: Dict[str, Dict], template: Optional[str] = None,
                 comments: Optional[Dict[str, str]] = None, records=()) -> List[Tuple[str, str]]:
    """(the path of the family file, its text) of each family of languages (family_file_languages'), in the order of
    languages; template: the language's standard template written into its family's file; comments: the comment above
    each family's naming"""
    from headrace.rule_ui import template_family
    from headrace.cli_init_proposals import family_file
    return [(family_file(family),
             family_file_text(family, rules, template if family == template_family(template) else None,
                              (comments or {}).get(family, ""), records))
            for family, rules in languages.items()]


def family_parts(parts) -> tuple:
    """The arguments of family_files from cli_init._init_rules_parts' parts: the rules of
    each family init writes into its family file (family_file_languages), the template written into its family's rules, the comments above the families' naming, the proposals
    made (a names proposal of a family writes its comment in the family's rules)"""
    return family_file_languages(parts[1], shared_family(parts[2])), parts[3], parts[5], parts[6]


def commit_step(step: str, rules_yaml: str, enforcement: Optional[str], written: List[str]) -> str:
    """init's commit step naming the files written: the rules file, the family files written (written), and the
    enforcement configuration (enforcement, None when it is not written); step unchanged without family files"""
    if not written:
        return step
    names = [rules_yaml, *written] + ([enforcement] if enforcement else [])
    return f"  - commit {', '.join(names[:-1])} and {names[-1]} to the repository; .headrace/cache comes with its own " \
           ".gitignore"


# What init --force prints for the family files of an earlier run that it did not write, and what init --force
# --single-file says when it refuses beside family files that are sources (the designer's third reply, D3 point 6;
# R3-21; narrowed to sources by the reply of 2026-11-24, Part B 5 and D4 point 7) or leaves one beside that is none
KEPT_LINE = "kept {files}: init --force removes no family file, and {they} still read"
LEFT_LINE = "left {files} beside .headrace/rules.yaml: {they} no family rules, so {do} not conflict with the rules file"
SINGLE_FILE_REFUSED = ("init --force --single-file writes the family rules into .headrace/rules.yaml, but the family "
                       "{file} {files} beside it {are} read as well ({holds}); remove {them} first, or run init --force "
                       "without --single-file")
# What each such file holds, named in the refusal (the designer's ruling 8 of 2026-12-14: since every family init writes
# for has a family file of its size limits, the refusal names the keys that would have to move)
SINGLE_FILE_HOLDS = "{who} holds {keys}, which would have to move into languages.{family} of .headrace/rules.yaml"


def _listed(paths: List[str]) -> str:
    return paths[0] if len(paths) == 1 else ", ".join(paths[:-1]) + " and " + paths[-1]


def family_files_read(root) -> List[str]:
    """The family files beside .headrace/rules.yaml (config_files.rules_files, the registry's names) that are read: they
    can be read and their top level is a mapping, as the reader takes them; each as init names its files"""
    return [name for name, _, read in _family_files_found(root) if read is not None]


def _family_files_found(root) -> List[Tuple[str, str, Optional[dict]]]:
    """Each family file beside .headrace/rules.yaml: its name as init names it, its family, and its mapping as read (None
    when it cannot be read), read silently"""
    from headrace.config import ConfigManager
    from headrace.config_family_files import FILE_MESSAGES
    from headrace.config_files import rules_files
    manager = ConfigManager(str(root))
    from headrace.cli_init_proposals import family_file
    return [(family_file(family), family,
             manager._load_yaml(path, FILE_MESSAGES, log=lambda *message: None))
            for family, path in rules_files(None, str(root)).family.items()]


def _split_by_source(root) -> Tuple[List[Tuple[str, str, Tuple[str, ...]]], List[str]]:
    """The family files that are sources of their family's rules ((name, family, the keys it sets: source_keys, at
    least one allowed key that has an effect for the family)) and the names of those that are none (empty,
    unreadable, or without such a key)"""
    from headrace.config_family_levels import source_keys
    found = [(name, family, source_keys(family, read)) for name, family, read in _family_files_found(root)]
    return [item for item in found if item[2]], [name for name, _, keys in found if not keys]


def kept_line(earlier: List[str], written: List[str]) -> Optional[str]:
    """The one line of init --force naming the family files read before that it did not write (earlier, written:
    family_files_read and the family files written now); None when there is none"""
    kept = [path for path in earlier if path not in written]
    return KEPT_LINE.format(files=_listed(kept), they=f"{noun_for(len(kept), 'it', 'they')} {verb_for(len(kept), 'is')}") if kept else None


def left_line(left: List[str]) -> Optional[str]:
    """The one line of init --force --single-file naming the family files beside the rules file that are no source
    (left); None when there is none"""
    one = len(left) == 1
    return LEFT_LINE.format(files=_listed(left), they="it holds" if one else "they hold",
                            do="it does" if one else "they do") if left else None


def print_kept(earlier: List[str], written: List[str], single_file: bool = False) -> None:
    """Print kept_line, or with single_file left_line (earlier: what forced_over returned), when there is one"""
    line = left_line(earlier) if single_file else kept_line(earlier, written)
    if line:
        print(line)


def forced_over(root, force: bool, single_file: bool) -> Optional[List[str]]:
    """The family files that are read (family_files_read) when init --force runs, [] without --force; with
    single_file the family files that are no source (_split_by_source), and None, after printing the refusal, beside
    a family file that is a source, since only a source would conflict with the sections (R3-21, the lead's reading 4;
    narrowed by the designer's Part B 5)"""
    import sys
    if not force:
        return []
    if not single_file:
        return family_files_read(root)
    sources, others = _split_by_source(root)
    if sources:
        print(f"error: {single_file_refusal(sources)}", file=sys.stderr)
        return None
    return others


def single_file_refusal(earlier: List[Tuple[str, str, Tuple[str, ...]]]) -> str:
    """The refusal of init --force --single-file beside family files that are sources (earlier: _split_by_source's),
    naming per file the keys that would have to move (SINGLE_FILE_HOLDS)"""
    one = len(earlier) == 1
    holds = "; ".join(SINGLE_FILE_HOLDS.format(who="it" if one else name, keys=_listed(list(keys)), family=family)
                      for name, family, keys in earlier)
    return SINGLE_FILE_REFUSED.format(file="file" if one else "files", files=_listed([name for name, _, _ in earlier]),
                                      are="is" if one else "are", them="it" if one else "them", holds=holds)


def kept_named(root, force: bool, template: Optional[str]):
    """What the rules file on disk names for the refusal of a language's standard template (config_infer_families.
    NamedLanguages; the lead's ruling Q35 b): the languages of its language key when init keeps the file, and under
    force only for the refusal's words, since the file is replaced (A7R-2); nothing without the file or for another
    template. The file is read silently, as the reader takes it (a key it does not take names nothing)"""
    from headrace.config_infer_families import NamedLanguages
    from headrace.rule_ui import template_family
    if template_family(template) is None:
        return NamedLanguages()
    languages = _rules_file_languages(root)
    return NamedLanguages(replaced=languages) if force else NamedLanguages(languages)


def kept_detect_by_files(root, force: bool) -> tuple:
    """(whether the rules file init keeps sets scan.detect_by_files true without naming the languages, the scope of
    that file, which bounds the evidence as for check; review M1): the designer's answer 31, a family the key finds is
    a project family, as one confirmed below the root; never under force, which reads no rules file, nor when the
    file names its languages (the lead's ruling F2)"""
    from headrace.config_scope import normalize_scope
    read = None if force else _kept_rules(root)
    scan = read.get("scan") if isinstance(read, dict) else None
    on = isinstance(scan, dict) and scan.get("detect_by_files") is True and not _rules_file_languages(root)
    return on, normalize_scope(read.get("scope"), lambda message: None) if on else None


def _kept_rules(root):
    import os
    from headrace.config import ConfigManager
    from headrace.config_family_files import FILE_MESSAGES
    path = os.path.join(str(root), ".headrace", "rules.yaml")
    return ConfigManager(str(root))._load_yaml(path, FILE_MESSAGES, log=lambda *message: None) \
        if os.path.isfile(path) else None


def _rules_file_languages(root) -> Tuple[str, ...]:
    from headrace.languages import normalize_languages
    read = _kept_rules(root)
    try:
        return tuple(normalize_languages(read.get("language"))) if isinstance(read, dict) else ()
    except ValueError:
        return ()


# The note of init --template beside a rules file it keeps when the template's family file is not written (the lead's
# ruling R1 of 2026-11-29): the kept file holds the family's languages entry, or --single-file puts the rules there
KEPT_TEMPLATE_NOTE = "note: the template {template} was not written: {why}; to get it, {ways}"
KEPT_ENTRY_WHY = (".headrace/rules.yaml, which init keeps, holds languages.{family}, which a family file {file} would leave "
                  "unread")
KEPT_ENTRY_WAYS = "write the template's rules into languages.{family} by hand{force}"
KEPT_ENTRY_FORCE = ", or run headrace init --template {template} --force, which replaces .headrace/rules.yaml"
KEPT_SINGLE_WHY = "with --single-file its rules belong in a languages section of .headrace/rules.yaml, which init keeps"
KEPT_SINGLE_WAYS = ("run headrace init --template {template} without --single-file, which writes {file}{force}, or write "
                    "languages.{family} by hand")
KEPT_SINGLE_FORCE = ", or with --force, which replaces .headrace/rules.yaml"


def kept_template_files(root, placement, parts, single_file: bool) -> Tuple[List[Tuple[str, object]], Optional[str]]:
    """(path, text maker) of the family file init writes beside the rules file it keeps, and the note in its place:
    for a language's standard template placed in its family's rules (pinned), whatever makes the family one of the
    project's (its files, a marker, the kept file's language key or scan.detect_by_files), that family's file holding
    the template's rules (the lead's ruling R1, never in the shared rules); none, and KEPT_TEMPLATE_NOTE, where the
    kept file holds a languages entry of the family (a family file would leave it unread) or with single_file (the
    section would belong to the kept file); --force is named as a way only where it would not refuse, the family being
    the project's without the key; ([], None) for every other template. placement: init_placement's result; parts: a
    callable giving cli_init._init_rules_parts' result, called only for the text of a family file to write"""
    from headrace.rule_ui import template_family
    scanned, _, pinned = placement
    family = template_family(pinned)
    if family is None:
        return [], None
    import os
    from headrace.cli_init_proposals import family_file
    path, entry = family_file(family), family in _kept_languages_entries(root)
    if not (entry or single_file) or os.path.lexists(os.path.join(str(root), path)):  # an existing file: its line
        return [(path, lambda: family_file_text(family, parts()[1][family], pinned, parts()[5].get(family, "")))], None
    forced = scanned.by_name != family
    if entry:
        why = KEPT_ENTRY_WHY.format(family=family, file=path)
        ways = KEPT_ENTRY_WAYS.format(family=family, force=KEPT_ENTRY_FORCE.format(template=pinned) if forced else "")
    else:
        why = KEPT_SINGLE_WHY
        ways = KEPT_SINGLE_WAYS.format(template=pinned, file=path, family=family,
                                       force=KEPT_SINGLE_FORCE if forced else "")
    return [], KEPT_TEMPLATE_NOTE.format(template=pinned, why=why, ways=ways)


def _kept_languages_entries(root) -> set:
    """The families the languages section of the kept rules file holds an entry for (a key with a value)"""
    read = _kept_rules(root)
    section = read.get("languages") if isinstance(read, dict) else None
    return {name for name, value in section.items() if value is not None} if isinstance(section, dict) else set()


def init_placement(root, template: Optional[str], force: bool, guard, parts):
    """config_infer_families.template_placement for init on guard (cli_init._fresh_guard's) with what the rules file
    on disk names (kept_named): ValueError for a refused template, and for an unknown name the error generate_rules
    gives (parts: a callable giving cli_init._init_rules_parts' result, which raises it before inferring anything)"""
    from headrace.config_infer_families import _refusal, families_of, template_placement
    from headrace.rule_ui import RuleUI, template_family
    if template is not None and all(item.name != template for item in RuleUI.TEMPLATES):
        parts()
    named, family = kept_named(root, force, template), template_family(template)
    placement = template_placement(guard, template, named)  # its own refusal first, in generate_rules' words
    if family is not None and named.languages and family not in families_of(named.languages):
        # the kept file's language key decides the project's families (the lead's ruling on M1 of 2026-11-29): a
        # family with files that the key leaves out is refused too, naming the key's families
        raise ValueError(_refusal(template, family, list(families_of(named.languages)), False))
    return placement


def init_makers(root, template: Optional[str], layers_from: str, force: bool, fresh_guard, rules_parts):
    """(parts, placement, kept) of headrace init: callables giving the result of rules_parts (cli_init._init_rules_parts)
    and init_placement's, each made once on one guard of fresh_guard (cli_init._fresh_guard) and only when called, so
    that a second init computes nothing (the lead's ruling L13); and kept, called when the rules file is left unchanged:
    where no guard was made, the enforcement configuration read as the guard reads it (no inference, no scan), so that
    a rules file that cannot be read is said on standard error, once (the lead's ruling on the join of 2026-11-29).
    With template, the placement made at once, and None after printing the error of a refused or unknown template"""
    import functools
    import sys
    cached = functools.lru_cache(maxsize=None)
    guard = cached(lambda: fresh_guard(root, kept_detect_by_files(root, force)))
    parts = cached(lambda: rules_parts(root, template, layers_from, force, guard()))
    placement = cached(lambda: init_placement(root, template, force, guard(), parts))

    def kept():
        from headrace.config_enforcement import enforcement_config_path, load_enforcement_config
        path = None if guard.cache_info().currsize else enforcement_config_path(root)
        if path is not None:
            load_enforcement_config(path)
    try:
        if template is not None:
            placement()
    except ValueError as e:
        print(visible(f"error: {e}"), file=sys.stderr)
        return None
    return parts, placement, kept
