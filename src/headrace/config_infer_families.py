"""
Config infer families - the rules generate_rules and headrace init write per language family in a project of several
families (step D3 of rules per language; design 0.3.3, section 6, rows "init and generate_rules" and "Templates";
decision 4; the designer's answers C5 and C6)

A project whose languages (the scan's, or the language key's) belong to several families gets, for each of those
families, only the keys of its rules that differ from the family's built-in defaults, and nothing for a family where
nothing differs. The rules inferred per family are the naming styles the project's own code uses, which the C++ and R
inferences read (config_infer); every other value init writes is the project's, in the shared file. A language's
standard template writes its own family's rules in full, and is refused when that family is no project language.
"""

from typing import Dict, List, NamedTuple, Optional, Tuple

from .languages import language_family
from .rule_templates_tables import registry_template_body, template_family  # below config (design K1, row C06-4)
from .config_reach import (  # noqa: F401  (re-exported: moved to config_reach)
    _fresh_index, reach_by_files, reach_language, _reach_without_the_key, scanning_reach, tree_families)

# The refusal of a language's standard template whose family is no project family (answer C6; the designer's answer
# 35 and the lead's ruling Q35: the templates that fit and the language key as the ways out), and its form for init
# --force when the rules file it replaces names the family (that file's key does not count under --force)
TEMPLATE_NOT_A_PROJECT_FAMILY = ("the template {template} writes the rules of the family {family}, which is not one of "
                                 "this project's languages ({languages}): use {fits}, or name {names} in the language "
                                 "key of the rules file")
TEMPLATE_FAMILY_FORCED_OVER = ("the template {template} writes the rules of the family {family}, which is not one of "
                               "this project's languages ({languages}): use {fits}, run init without --force (--force "
                               "replaces the rules file and the language key that names {names}), or name {names} in "
                               "the language key of the rules file")
# The note of generate_rules (and the line of init) when nothing decides the project's language and a language's
# standard template is written as the project's rules (the designer's reply 8, item 4; the lead's ruling on its place)
NO_LANGUAGE_DECIDED_NOTE = ("no language was decided (no source file, no marker file, no language named): the template "
                            "{template} is written as the project's rules; name the language in the language key of "
                            "the rules file once the project has files")


class ProjectFamilies(NamedTuple):
    """The languages init and generate_rules write per family for (project_families): languages, one per family in the
    order of the families' first languages; primary, the family whose rules are the shared file's, or None when the
    primary language has no file (the designer's answer Q12: then no family is the primary's); primary_language, the
    language of the shared rules' primary, with files or without"""
    languages: Tuple[str, ...]
    primary: Optional[str]
    primary_language: str
    by_name: Optional[str] = None  # the family that counts by its name alone (template_placement, the ruling Q35 b)
    undecided: bool = False  # nothing decides the language of a project without a family (Q35 c; the note)


def families_of(languages) -> Dict[str, str]:
    """The families of languages (a ProjectFamilies' or a tuple of project languages, primary first), each with its
    first language: the families the scan records as project languages, never one seen through a few stray files"""
    found: Dict[str, str] = {}
    for language in getattr(languages, "languages", languages) or ():
        found.setdefault(language_family(language), language)
    return found


def _tree_index(guard):
    """The .gitignore index init reads the project with: the guard's own, or a fresh one when the rules file's
    scan.gitignore turned it off (the lead's ruling L2 on the second review of Q11/Q12: init reads no rules file)"""
    from .gitignore import GitignoreIndex
    return guard._gitignore if guard._gitignore is not None else GitignoreIndex(guard.project_path)


def _project_languages(guard, gitignore) -> Tuple[str, ...]:
    """The project languages, primary first, as init detects them: a Headrace's own languages when they were detected
    with the .gitignore index; detected once more (with gitignore, _tree_index) when they were named (the rules file's
    language key, an argument, HEADRACE_LANGUAGE) or detected without the index, so that init and generate_rules read the
    same set (review of D3, finding 5; R3-19)"""
    if not guard._scanner.explicit and guard._gitignore is not None:
        return tuple(guard.languages)
    from .scanning import _detection  # scan.detect_by_files as the guard read it; a named set leaves it off (F2)
    by_files = guard._scanner.language_marks is not None and not guard._scanner.explicit
    scope = guard._scanner.detection_scope if by_files else None
    return tuple(_detection(guard.project_path, gitignore, by_files, scope).languages)


def scanned_languages(guard, template: Optional[str] = None) -> ProjectFamilies:
    """The families init and generate_rules write per family for (the designer's answers Q11 and Q12 of 2026-11-24,
    correcting D3 point 3, R3-18), all read from the whole tree as init reads it (tree_families): the project languages
    (_project_languages: the primary and the languages a scan of their own language's files confirms), without the
    primary's family when the tree holds no file of it (Q12: a primary language with no files is not a family); then
    Python or JS/TS only when template names its family and the tree holds its files (the language of the first such
    file): Python and JS/TS are checked wherever their files are, but count as a family only for what the user named
    (Q11)"""
    from .language_table import EVERY_SCAN_FAMILIES
    gitignore = _tree_index(guard)
    languages = _project_languages(guard, gitignore)
    found = tree_families(guard.project_path, languages, gitignore)
    primary = language_family(languages[0]) if language_family(languages[0]) in found else None
    kept = languages if primary else languages[1:]
    named = template_family(template)
    if named in EVERY_SCAN_FAMILIES and named in found and named not in families_of(kept):
        kept += (found[named],)
    return ProjectFamilies(kept, primary, languages[0])


def walked_families(guard, without_family_rules: bool = False) -> List[str]:
    """The families the sentences of the server's instructions are stated for (the lead's ruling F6 on the review of
    AZL-42) and enforcement_status's family_notes compares with: the families of the files the project's checks
    read (config_family.families_read of the source files in scope, as check reads them and rules check --families
    lists them), so the JS files of a Python project count with the family js though js is no project language; in
    the order of the families. [] without rules per language: every family then reads the shared rules, the
    sentences state the shared values, and nothing is walked, unless without_family_rules (the families the sentence
    of new dependency cycles is stated for, mcp_sections.cycle_families). Nothing is parsed or written"""
    from .config_family import has_family_rules
    if not (without_family_rules or has_family_rules(guard.config)):
        return []
    return list(walked_family_languages(guard))


def walked_family_languages(guard) -> Dict[str, str]:
    """The families walked_families gives (without_family_rules), each with the language of its first file"""
    from .checkers.base import path_in_scope
    from .config_family import scanned_families
    from .source_walk import walk_source_files
    scanning = guard._scanner
    paths = [path for path in walk_source_files(guard.project_path, scanning.get_supported_extensions(),
                                                gitignore=guard.gitignore_index) if path_in_scope(scanning.scope, path)]
    return scanned_families(paths, guard)


def size_limits_read(guard) -> Dict[str, Dict]:
    """The size limits in effect (config_family.limits_of_family) of each family the project's checks read
    (walked_family_languages: nothing parsed or written), by family, in the order of the families, when the limits of
    one of them differ from the project's (project_limits); {} otherwise: what enforcement_status gives as size_limits
    and what the size sentence of the server's instructions points to (design A, ruling 12)"""
    from .config_family import limits_of_family, project_limits, with_effect
    manager = guard._config_manager  # the rules as written: the one answer of the limit of methods per class
    project = project_limits(guard.config, guard.language, manager)
    read = {family: limits_of_family(guard.config, language, guard.reach_language, manager)
            for family, language in walked_family_languages(guard).items()}
    differ = any(limits != with_effect(project, family) for family, limits in read.items())
    return read if differ else {}


class NamedLanguages(NamedTuple):
    """The languages a project names, for the refusal of a language's standard template only (the lead's ruling Q35,
    point b): languages, primary first (() when nothing is named); replaced, the languages the rules file init --force
    replaces names, which count for nothing but the refusal's words"""
    languages: Tuple[str, ...] = ()
    replaced: Tuple[str, ...] = ()


def guard_named(guard) -> NamedLanguages:
    """What the guard was given (the rules file's language key, the language argument, HEADRACE_LANGUAGE): the names of
    generate_rules (API and MCP tool)"""
    return NamedLanguages(tuple(guard._scanner.languages) if guard._scanner.explicit else ())


def template_placement(guard, template: Optional[str], named: Optional[NamedLanguages] = None):
    """(the families written per family, the template written into the shared rules, the template written into its
    family's rules) for generate_rules and init alike (R3-19): scanned_languages, checked_template with what the project
    names (named; None for the guard's own, guard_named), and a family that counts by its name alone added to the
    families, so that its template is written as its family's rules (Q35 b). Whether a marker or a name decides the
    primary (Q35 c) is read only for a language's standard template in a project with no family; when nothing does,
    ProjectFamilies.undecided (NO_LANGUAGE_DECIDED_NOTE)"""
    from .detection import root_language
    named = guard_named(guard) if named is None else named
    scanned = scanned_languages(guard, template)
    family, decided = template_family(template), bool(named.languages)
    if family is not None and not families_of(scanned) and not decided:
        decided = root_language(guard.project_path, gitignore=_tree_index(guard)) != (None, None)
    shared, pinned = checked_template(template, scanned, named, decided)
    if family is not None and not families_of(scanned) and not decided:
        scanned = scanned._replace(undecided=True)  # every template written as today, with its note
    if pinned is not None and family not in families_of(scanned):
        scanned = scanned._replace(languages=scanned.languages + (families_of(named.languages)[family],),
                                   by_name=family)
    return scanned, shared, pinned


def checked_template(template: Optional[str], languages: ProjectFamilies, named: NamedLanguages = NamedLanguages(),
                     decided: bool = False) -> Tuple[Optional[str], Optional[str]]:
    """(the template written into the shared rules, the template written into its family's rules) for template and
    the families init writes for (scanned_languages): a language's standard template goes to the shared rules in a
    project of one family and for the primary's family, to its family in a project of several, and to its family when
    the family counts by its name alone (named, the ruling Q35 b); without a family (no source file), the primary's own
    template to the shared rules when decided (a marker or a name decides the primary), and every template when
    nothing does (Q35 c); every other template to the shared rules. ValueError (_refusal) for a language's standard
    template whose family is none of the project's"""
    family, families = template_family(template), families_of(languages)
    if family is None or (family in families and (len(families) < 2 or family == languages.primary)):
        return template, None  # the primary family's template writes into the shared file, as today (R3-20)
    if family in families:
        return None, template
    owned = families or ({language_family((named.languages or (languages.primary_language,))[0]): ""} if decided
                         else {})
    if family in owned or not owned:
        return template, None  # the primary's own template, or nothing decides the primary (Q35 c)
    if family in families_of(named.languages):
        return None, template  # a family the project names, written as its family's rules (Q35 b)
    raise ValueError(_refusal(template, family, list(owned), family in families_of(named.replaced)))


def _refusal(template: str, family: str, owned: List[str], forced: bool) -> str:
    """The refusal's one sentence (the ruling Q35): the project's families by their labels, their standard templates,
    and the language names of the template's family for the language key (or, forced, init --force's own words)"""
    from .language_table import FAMILY_TEMPLATES
    from .languages import LANGUAGE_NAMES, family_label
    return (TEMPLATE_FAMILY_FORCED_OVER if forced else TEMPLATE_NOT_A_PROJECT_FAMILY).format(
        template=template, family=family_label(family), languages=", ".join(map(family_label, owned)),
        fits=" or ".join(FAMILY_TEMPLATES[name] for name in owned if name in FAMILY_TEMPLATES),
        names=" or ".join(name for name in LANGUAGE_NAMES if language_family(name) == family))


def explicit_naming(manager) -> set:
    """The naming keys the shared rules file sets: they keep their value, equal to the default or not, and nothing is
    inferred for them (behaviour-A finding 6)"""
    return set(manager.get_naming_config()) if manager.loaded_from is not None and "naming" in manager.config \
        and "naming" not in manager.defaulted_sections else set()


def _inferred_naming(manager, family: str, primary: bool) -> Dict:
    """The naming styles the project's own code of the family uses (manager.infer_<family>_naming, where the table of
    languages says init infers the family's naming: the C++ and R inferences; {} for the other families); for the
    primary family, not those the shared file sets"""
    from .language_table import family_row
    row = family_row(family)
    if row is None or not row.naming_inferred:
        return {}
    infer = getattr(manager, f"infer_{family}_naming")
    skipped, found = explicit_naming(manager) if primary else set(), infer(gitignore=manager.gitignore)
    # the counts behind each inferred style, per family, for the comment init writes above them
    manager.family_naming_counts = {**getattr(manager, "family_naming_counts", {}), family: dict(manager.style_counts)}
    return {key: style for key, style in found.items() if key not in skipped}


def in_effect_differing(shared_rules: Dict, naming: Dict, language: str, primary: str) -> Dict:
    """The styles of naming that differ from the rules already in effect for the language's family (R3-20, as the reply
    words it): the composition's value (config_path_rules.rules_for_path) under the shared rules being written
    (shared_rules), the built-in style of the language where it gives none"""
    from .checkers.naming import NamingChecker
    from .config_path_rules import rules_for_path
    effect = rules_for_path(shared_rules, None, language, primary, None).rules.get("naming") or {}
    defaults = NamingChecker.LANGUAGE_DEFAULTS.get(language, {})
    return {key: style for key, style in naming.items() if effect.get(key, defaults.get(key)) != style}


def _template_body(template: str, inferred: Dict) -> Dict:
    """A language's standard template's rules in full (rule_templates_tables.registry_template_body), the inferred
    styles over its naming (a template never overrides an inferred style, design H1)"""
    body = registry_template_body(template)
    body["naming"] = {**body["naming"], **inferred}
    return body


def family_rules_to_write(manager, languages: ProjectFamilies, template: Optional[str] = None,
                          shared_rules: Optional[Dict] = None) -> Dict[str, Dict]:
    """The rules of each family of a project of several families, as generate_rules returns them under languages and
    headrace init writes them: the inferred naming styles that differ from the family's built-in defaults, and for the
    family of template (the template checked_template gives its family) the template's rules in full (_template_body);
    languages: scanned_languages. A family with nothing is left out; {} for a project of one family. The primary family
    is never written here: its rules are the shared file's (one place, R3-20); without a primary family (Q12) every
    family is another; the inferred styles of another family are compared with what is
    in effect for it under shared_rules, the shared rules being written (in_effect_differing)"""
    families = families_of(languages)
    if len(families) < 2:
        return {}
    written: Dict[str, Dict] = {}
    for family, language in families.items():
        if family == languages.primary:
            continue
        inferred = _inferred_naming(manager, family, primary=False)
        differing = in_effect_differing(shared_rules or {}, inferred, language, languages.primary_language)
        if family == template_family(template):
            written[family] = _template_body(template, inferred)
        elif differing:
            written[family] = {"naming": differing}
    return written


def undecided_notes(scanned: ProjectFamilies, template: Optional[str]) -> List[str]:
    """[NO_LANGUAGE_DECIDED_NOTE] for a language's standard template written where nothing decides the project's
    language (scanned: template_placement's), [] otherwise"""
    return [NO_LANGUAGE_DECIDED_NOTE.format(template=template)] if scanned.undecided else []
