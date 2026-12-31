"""
CLI init notes - the notes headrace init prints around the framework layout templates (design A10, ruling 13 and P3), for
the pairs and circles of layers proposed from the import graph, the baseline step, and the comment above inferred
naming styles (the stream init-notes of 2026-11-29)

Split out of cli_init.py, which imports them where it uses them.
"""
from pathlib import Path
from typing import Dict, List, Optional


# The notes around the framework layout templates (design A10, ruling 13 and P3): per layer of init --template with
# one of them, and per framework plain init recognises by its markers (it applies nothing)
LAYER_MATCHES_NOTE = "note: layer '{layer}' matches {files}"
LAYER_MATCHES_NO_FILE_NOTE = "note: layer '{layer}' matches no file of this project and was left out"
FRAMEWORK_NOTE = ("note: this looks like a {framework} project ({marker}); headrace init --template {template} writes "
                  "its layers")


def _layer_counts(root: Path, layers: List[Dict]) -> Dict[str, int]:
    """Per layer name, the number of the project's source files whose layer it is (the first matching layer wins)"""
    from headrace.checkers.dependency import DependencyChecker
    from headrace.source_walk import walk_source_files
    from headrace.config import without_rules_file
    from headrace.guard import Headrace
    with without_rules_file():  # read as init reads the project (cli_init._fresh_guard)
        guard = Headrace(str(root))
    checker = DependencyChecker(layers, guard.languages[0], languages=guard.languages)
    counts: Dict[str, int] = {}
    for path in walk_source_files(root, guard.get_supported_extensions(), gitignore=guard.gitignore_index):
        layer = checker.layer_of(path)
        counts[layer] = counts.get(layer, 0) + 1
    return counts


def _layer_match_notes(root: Path, template: Optional[str]) -> List[str]:
    """The notes init --template prints for a framework layout template: per layer, in the template's order, the number
    of the project's source files whose layer it is (the first matching layer wins), or that it matches none and was
    left out of the rules file (the missing-directory note cannot see ** patterns); none for any other template"""
    from headrace.rule_templates_frameworks import framework_layers
    from headrace.utils import count_noun
    layers = framework_layers(template)
    if layers is None:
        return []
    counts = _layer_counts(root, layers)
    return [LAYER_MATCHES_NOTE.format(layer=layer["name"], files=count_noun(counts[layer["name"]], "file"))
            if counts.get(layer["name"]) else LAYER_MATCHES_NO_FILE_NOTE.format(layer=layer["name"])
            for layer in layers]


def _template_notes(root: Path, template: str) -> List[str]:
    """The notes init --template prints after writing the rules file: the directories the template names that root
    lacks, then the per-layer notes of a framework layout template, which speak for its layers, so the first note
    leaves the directories of its layers out (T3-1 of 2026-11-13)"""
    from headrace.rule_templates_r import missing_template_directories, untold_template_directories
    from headrace.rule_ui import RuleUI
    layer_notes = _layer_match_notes(root, template)
    config = next(t.config for t in RuleUI.TEMPLATES if t.name == template)
    named = {key: value for key, value in config.items() if key != "layers"} if layer_notes else config
    missing, untold = missing_template_directories(root, named), untold_template_directories(root, named)
    return ([f"note: the template {template} names directories this project does not have: {', '.join(missing)}; "
             "its rules for them apply once they exist"] if missing else []) + \
        [UNTOLD_NOTE.format(template=template, directory=directory, reason=reason) for directory, reason in untold] + \
        layer_notes


# The note of a directory a template names whose presence cannot be told (IT-1: never said to be missing)
UNTOLD_NOTE = ("note: whether this project has the directory {directory} the template {template} names cannot be told: "
               "{reason}")


def _framework_notes(root: Path, shown_name) -> List[str]:
    """The notes plain init prints for the frameworks it recognises by their markers (framework_markers), one each:
    the template that writes their layers, which init does not apply; the marker's path is shown as shown_name
    (cli_init.shown_name) shows it (rework R2-1)"""
    from headrace.rule_templates_frameworks import framework_markers
    return [FRAMEWORK_NOTE.format(framework=framework, marker=shown_name(marker), template=template)
            for template, framework, marker in framework_markers(root)]


# The notes after `created .headrace/rules.yaml` for layers proposed from the import graph (the design's section 5, first
# item; H1): the pairs that import each other both ways, in the words of the comment above layers, and one note per
# circle (at most CIRCLES_NOTED, then how many more)
PAIRS_NOTE = "note: of the proposed layers, these pairs import each other both ways and have no rule: {pairs}"
CIRCLES_NOTED = 5
MORE_CIRCLES_NOTE = "note: and {count} more circles, named in the comment above layers in .headrace/rules.yaml"
# The step after the review step of every init that writes a rules file (H2)
BASELINE_STEP = ("  - run headrace check . to see today's findings; headrace baseline . records them, so that later checks "
                 "report only new ones")
# The comment above naming when the styles of a C++ or R project's own code were inferred (the design's property
# "said", its section 3, first part)
NAMING_COMMENT = ("# Naming styles inferred by headrace init from the names of this project's own {language} code "
                  "(CONFIG.md, section 3):\n# {styles}\n")


def layer_inference_notes(inference, layers, shown_name) -> List[str]:
    """The notes for the graph inference's summary inference (generate_rules' layer_inference; None when it did not
    run) and the proposed layers: the pairs as the summary gives them (at most BOTH_WAYS_SHOWN, then "and <k> more"),
    then one note per circle in the words of CIRCLE_COMMENT, at most CIRCLES_NOTED, then MORE_CIRCLES_NOTE; names from
    the project as shown_name (cli_init.shown_name) shows them; [] without pairs and circles"""
    from headrace.layer_graph_infer import circles_comment
    if not inference or "declined" in inference:
        return []
    notes = []
    if inference.get("both_ways"):
        named = ", ".join(f"{shown_name(a)}<->{shown_name(b)}" for a, b in inference["both_ways"])
        more = inference["both_ways_count"] - len(inference["both_ways"])
        notes.append(PAIRS_NOTE.format(pairs=named + (f", and {more} more" if more > 0 else "")))
    circles = list(inference.get("circles") or ())
    shown = {**inference, "circles": circles[:CIRCLES_NOTED]}
    notes += ["note: " + line[2:] for line in circles_comment(
        lambda template, **values: template.format(**{k: shown_name(v) for k, v in values.items()}) + "\n",
        shown, layers).splitlines()]
    if len(circles) > CIRCLES_NOTED:
        notes.append(MORE_CIRCLES_NOTE.format(count=len(circles) - CIRCLES_NOTED))
    return notes


def with_baseline_step(steps):
    """The next steps of an init that wrote the rules file: BASELINE_STEP after the review step (the second line)"""
    return tuple(steps[:2]) + (BASELINE_STEP,) + tuple(steps[2:])


def naming_comment(guard, naming: Dict, rules_comment) -> str:
    """NAMING_COMMENT for the styles generate_rules inferred on guard from the project's own code (its config
    manager's naming_counts, per key the names that follow the style and the names counted; the language the
    inference read), each key as the rules file writes its style (naming); "" when no style was inferred"""
    manager = guard._config_manager
    return _counted_styles(getattr(manager, "naming_counts", {}), naming, manager.reach_language or guard.language,
                           rules_comment)


def family_naming_comments(guard, languages: Dict[str, Dict], scanned, rules_comment) -> Dict[str, str]:
    """Per family of languages (generate_rules' languages key) whose naming holds styles inferred from its own code
    (the config manager's family_naming_counts, config_infer_families._inferred_naming), NAMING_COMMENT for its family
    file or languages section (the lead's ruling of 2026-11-29: wherever init writes inferred styles); scanned:
    the project families (config_infer_families.families_of gives each family's language)"""
    from headrace.config_infer_families import families_of
    counts, named = getattr(guard._config_manager, "family_naming_counts", {}), families_of(scanned)
    comments = {family: _counted_styles(counts.get(family, {}), (rules or {}).get("naming") or {},
                                        named.get(family, family), rules_comment) for family, rules in languages.items()}
    return {family: comment for family, comment in comments.items() if comment}


def _counted_styles(counts: Dict[str, tuple], naming: Dict, language: str, rules_comment) -> str:
    """NAMING_COMMENT for the keys of naming whose styles were inferred (counts: per key the names that follow the
    style and the names counted), in naming's order, naming language by its title; "" when there is none"""
    from headrace.languages import LANGUAGE_TITLES
    styles = ", ".join(f"{key}: {style} ({counts[key][0]} of {counts[key][1]} names)"
                       for key, style in naming.items() if key in counts)
    return rules_comment(NAMING_COMMENT, language=LANGUAGE_TITLES.get(language, language), styles=styles) if styles else ""


def above_naming(text: str, comment: str) -> str:
    """The rules text with comment (naming_comment's) above its top-level naming key; text unchanged without one"""
    if not comment:
        return text
    at = 0 if text.startswith("naming:\n") else text.index("\nnaming:\n") + 1
    return text[:at] + comment + text[at:]
