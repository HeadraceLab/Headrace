"""
CLI init - create the rules file and the enforcement layer configuration (headrace init, headrace init --template)

Split out of cli_rules.py, which re-exports every name (as cli_commands.py does).
"""
import functools
import json
import os
import sys
import sysconfig
from pathlib import Path
from typing import List, Optional, Tuple

from headrace.cli_init_schema import with_schemas
from headrace.guard import Headrace
from headrace.host_programs import command_in, command_on_path
from headrace.utils import error_reason
from headrace.visible import visible, visible_char


# ---------- init: create the rules file and the enforcement layer configuration ----------

RULES_YAML = ".headrace/rules.yaml"
ENFORCEMENT_JSON = ".headrace/enforcement.json"

# What init --force says before replacing a rules file that holds comments (ruling 12 of design D; the reviewer's L1:
# init writes its own text, not through the YAML writer, so what is lost is the user's comments and edited values)
INIT_REPLACES = "{file} is replaced: its comments and the values edited in it are not kept"

def _from_header_rows(name: str):
    """A name of cli_init_header, the header's rows derived from the table of keys (brief cfg of 2026-11-23, item 7;
    imported here rather than at the top, as cli_init imports only the modules below cli_commands there)"""
    from headrace import cli_init_header
    return getattr(cli_init_header, name)


RULES_YAML_HEADER = _from_header_rows("RULES_YAML_HEADER")

# The first line of the header of a rules file written from a template (end-to-end campaign 1, P-018), in place of the
# first line of RULES_YAML_HEADER
TEMPLATE_FIRST_LINE = "# Headrace rules file, created by headrace init from the template {template}"

# The header rows of the R rules (decisions Addendum 11, D7): the r section, and the variables key of naming
R_HEADER_ROW = _from_header_rows("R_HEADER_ROW")
_NAMING_ROW_R = _from_header_rows("NAMING_ROW_R")

INIT_NEXT_STEPS = (
    "next steps:",
    "  - review the layers in .headrace/rules.yaml, then run headrace rules check",
    "  - commit .headrace/rules.yaml and .headrace/enforcement.json to the repository; "
    ".headrace/cache comes with its own .gitignore",
)
# The commit step of init --no-enforcement, which writes the rules file alone (ruling V6 of 2026-11-13)
RULES_ONLY_COMMIT_STEP = "  - commit .headrace/rules.yaml to the repository; .headrace/cache comes with its own .gitignore"
# When init writes layers: [] (decision D4 of 2026-11-12): the step in place of the review step, and the comment
# above the empty list
NO_LAYERS_STEP = ("  - no layers were inferred: write them by hand in .headrace/rules.yaml for the layer check to run, "
                  "then run headrace rules check")
NO_LAYERS_COMMENT = ("# No layers were inferred (no directory carries a name the inference knows): the layer check "
                     "stays off\n# until layers are written here by hand (CONFIG.md, section 2)\n")
# The same when every layer directory found was left out because it holds a sub-project of another language or is
# one (rework RN1 of 2026-11-12), naming those directories; and when init --template left out every layer of a
# framework layout template, naming the template (ruling T1 of 2026-11-15)
LEFT_OUT_NO_LAYERS_STEP = ("  - no layers were inferred (each layer directory found was left out: {directories}): write "
                           "them by hand in .headrace/rules.yaml for the layer check to run, then run headrace rules check")
LEFT_OUT_NO_LAYERS_COMMENT = ("# No layers were inferred (each layer directory found was left out: {directories}): the "
                              "layer check stays off\n# until layers are written here by hand (CONFIG.md, section 2)\n")
# After the directories no glob of the rules file can name, in that comment and its step: the import graph's reason
# when it was tried behind them and declined (design K12, line G; the second look's k12gb-2)
UNNAMED_GRAPH_CLAUSE = "; the import graph gives no proposal: {reason}"
TEMPLATE_NO_LAYERS_STEP = ("  - none of the layers of the template {template} matches a directory of this project: write "
                           "layers by hand in .headrace/rules.yaml for the layer check to run, then run headrace rules check")
TEMPLATE_NO_LAYERS_COMMENT = ("# None of the layers of the template {name} matches a directory of this project: the "
                              "layer check stays off\n# until layers are written here by hand (CONFIG.md, section 2)\n")


def _shown_in_comment(character: str) -> str:
    """character as a comment of the rules file shows it (rework R2-1b of 2026-11-13): a backslash always doubled, so
    that an escape is never part of a name; every other character as the shared rule visible.visible_char writes it (a
    control character, the line breaks of YAML U+0085, U+2028 and U+2029, a surrogate and U+FFFE / U+FFFF as a visible
    escape, \\n, \\r, \\t, \\xNN or \\uNNNN; every other character as it is, the file is UTF-8)."""
    return "\\\\" if character == "\\" else visible_char(character)


def shown_name(value) -> str:
    """value (text from the project, such as a directory name) as init shows it in a comment or a printed line: each
    character as _shown_in_comment writes it (rework R2-1)"""
    return "".join(_shown_in_comment(c) for c in str(value))


def rules_comment(template: str, indent: str = "", **values) -> str:
    """The comment lines that init writes into the rules file: template formatted with values, the texts that come
    from the project (file and directory names, package and module names), each character of a value written as
    _shown_in_comment shows it, so that a value never ends a comment line (rework R2-1 of 2026-11-13). Every physical
    line of the result starts with indent and '#' ('# ' is added to a template line that lacks it) and ends with a
    line break. Every comment init writes with text from the project goes through here."""
    shown = {name: shown_name(value) for name, value in values.items()}
    return "".join(indent + (line if line.startswith("#") else "# " + line) + "\n"
                   for line in template.format(**shown).splitlines())


# A graph proposal (design A7 of 2026-11-13, ruling 13): the comment above the proposed layers, the both-ways pairs it
# names (at most BOTH_WAYS_SHOWN, then "and <k> more"), and the step in place of the review step
PROPOSED_LAYERS_COMMENT = ("# Proposed layers, inferred from the import graph below {root}{units} (headrace init --layers-from "
                           "graph): review them before relying on them.\n# Each forbidden dependency keeps a dependency "
                           "one-way as the code has it today{pairs}\n")
BOTH_WAYS_PAIRS = "; these pairs import each other both ways and have no rule: {pairs}"
PROPOSED_LAYERS_STEP = ("  - review the proposed layers in .headrace/rules.yaml (inferred from the import graph), then run "
                        "headrace rules check")
# When the graph inference declined (ruling 13, A7.10b): the no-layers comment and step with the reason clause
DECLINED_LAYERS_COMMENT = ("# No layers were inferred ({clause}): the layer check stays off\n# until layers are written "
                           "here by hand (CONFIG.md, section 2)\n")
DECLINED_LAYERS_STEP = ("  - no layers were inferred ({clause}): write them by hand in .headrace/rules.yaml for the layer "
                        "check to run, then run headrace rules check")


def gone_directories(left_out, unnamed) -> str:
    """The directories of the comment on no layers: those left out beside a sub-project (left_out, as
    layers_left_out gives them) and those no glob of the rules file can name (unnamed), each once, as ONE list, the
    first five and the count of all the others at its end, bounded as a whole (visible.bounded_names: the designer's
    22 (c), "the count always given"; the look's k12q-3); "" for none"""
    from headrace.visible import bounded_names
    return bounded_names(dict.fromkeys([directory for _, directory, _ in left_out] + list(unnamed)))


def _bounded_inference(inference, graphs):
    """generate_rules' layer_inference as init's comments and lines show it: its source root and its decline reason
    bounded by the one rule of width of a sentence that quotes the repository (visible.bounded_names; the reason as the
    graph proposal made, graphs, gives it, GraphProposal.reason; the designer's 22 (c), the second reader's k12qb-1);
    the field generate_rules answers stays whole; None for None"""
    if not inference:
        return inference
    from headrace.visible import bounded_names
    shown = dict(inference)
    if "root" in shown:
        shown["root"] = bounded_names([shown["root"]])
    reason = next((proposal.reason() for proposal in graphs if proposal.declined is not None), None)
    if "declined" in shown and reason is not None:
        shown["declined"] = reason
    return shown


def _layer_inference_comment(inference, layers_from: str, left_out, layers=(), units: str = "") -> str:
    """The comment above layers: for the graph inference's summary inference (generate_rules' layer_inference, None
    when it did not run): the proposal comment with a line per circle of layers, or the no-layers comment with the
    decline reason; "" when the comment of the name inference stays (no inference, or every layer directory found was
    left out, in auto); the kept-names comment when the graph declined behind names' layers; then, where the names'
    layers are written, the carve-out's lines (config_infer.carve_out_comment); the proposal comment adds units
    after its root (layer_graph_infer.units_clause, the lead's ruling S3). The names from the project go through
    rules_comment, as every comment init writes (R2-1)"""
    from headrace.config_infer import carve_out_comment
    from headrace.layer_graph_infer import (AUTO_DECLINED_CLAUSE, BOTH_WAYS_SHOWN, GRAPH_DECLINED_CLAUSE, circles_comment,
                                          NAMES_FORBID_NOTHING_COMMENT, kept_names_comment, replaced_name_values)
    kept = kept_names_comment(rules_comment, inference, layers)  # the names' layers stay behind a declined graph
    if kept or inference is None or ("declined" in inference and left_out and layers_from == "auto"):
        return kept + carve_out_comment(rules_comment, layers)
    if "declined" in inference:
        clause = GRAPH_DECLINED_CLAUSE if layers_from == "graph" else AUTO_DECLINED_CLAUSE
        return rules_comment(DECLINED_LAYERS_COMMENT, clause=clause.format(reason=inference["declined"]))
    named = ", ".join(f"{a}<->{b}" for a, b in inference["both_ways"][:BOTH_WAYS_SHOWN])
    more = inference["both_ways_count"] - len(inference["both_ways"][:BOTH_WAYS_SHOWN])
    pairs = BOTH_WAYS_PAIRS.format(pairs=named + (f", and {more} more" if more > 0 else "")) if named else "."
    head, rest = rules_comment(PROPOSED_LAYERS_COMMENT, root=inference["root"], pairs=pairs, units=units).split("\n", 1)
    names = replaced_name_values(inference)
    return (head + "\n" + (rules_comment(NAMES_FORBID_NOTHING_COMMENT, **names) if names else "") + rest
            + circles_comment(rules_comment, inference, layers))


def _layer_inference_steps(rules_text: str) -> Optional[Tuple[str, ...]]:
    """The next steps for a rules text with the comment of _layer_inference_comment: the proposal step, or the
    no-layers step with the decline clause, in place of the review step; None for any other text"""
    from headrace.config_infer_sentences import forbid_nothing_step
    from headrace.layer_graph_infer import AUTO_DECLINED_CLAUSE, GRAPH_DECLINED_CLAUSE, kept_names_step
    if kept_names_step(rules_text):
        return (INIT_NEXT_STEPS[0], kept_names_step(rules_text)) + INIT_NEXT_STEPS[2:]
    if "\n" + PROPOSED_LAYERS_COMMENT.split("{root}")[0] in rules_text:
        return (INIT_NEXT_STEPS[0], forbid_nothing_step(rules_text) or PROPOSED_LAYERS_STEP) + INIT_NEXT_STEPS[2:]
    head, tail = DECLINED_LAYERS_COMMENT.split("\n")[0].split("{clause}")
    for line in rules_text.split("\n"):
        clause = line[len(head):-len(tail)] if line.startswith(head) and line.endswith(tail) else ""
        if clause.startswith((AUTO_DECLINED_CLAUSE.split("{")[0], GRAPH_DECLINED_CLAUSE.split("{")[0])):
            return (INIT_NEXT_STEPS[0], DECLINED_LAYERS_STEP.format(clause=clause)) + INIT_NEXT_STEPS[2:]
    return None


def _fresh_guard(root: Path, detection: tuple = (False, None)) -> Headrace:
    """The Headrace whose inferences init writes: the project read as one that has no rules file (config.
    without_rules_file), so init --force writes what a first init writes and nothing of the file it replaces takes
    part, its scope least of all (rework A7R-2 of 2026-11-13); detection: the kept file's scan.detect_by_files and scope"""
    from headrace.config import without_rules_file
    from headrace.config_scope import detect_by_files_as
    with without_rules_file(), detect_by_files_as(detection[0] or None, detection[1]):
        return Headrace(str(root))


def _init_rules_text(root: Path, template: Optional[str] = None, layers_from: str = "auto") -> str:
    """rules.yaml written by init: a commented header (with a line naming the template, if any, and the rows of the r
    section and the variables key when the rules hold them), the generate_rules result (ValueError for an unknown
    template or layers_from value) without the rules of the families, and the languages section of the families' size
    limits (_init_rules_parts)"""
    return _init_rules_parts(root, template, layers_from)[0]


def _init_rules_parts(root: Path, template: Optional[str] = None, layers_from: str = "auto", force: bool = False,
                      guard: Optional[Headrace] = None, proposals: bool = True, single_file: bool = False):
    """(the text of rules.yaml, _init_rules_text; the rules of each family, generate_rules' languages key; the project
    languages; the template written into its family's rules, config_infer_families.checked_template; the notes on the
    pairs and circles of proposed layers, cli_init_notes.layer_inference_notes; the comment above each family's
    inferred naming styles, cli_init_notes.family_naming_comments; the path proposals made, config_proposals.Proposal,
    only for a rules file init writes anew; the rules of each family in the languages section of rules.yaml,
    cli_init_families.section_rules: its size limits (design D), and with single_file the rest of its rules): what init
    writes; force: whether init replaces the rules file (its language key then names nothing, kept_named); guard:
    _fresh_guard's, made when None"""
    from headrace.cli_init_families import kept_detect_by_files, kept_named, languages_section_text, section_rules
    from headrace.cli_init_families import shared_family
    from headrace.config_infer_families import template_placement
    from headrace.guard_analysis import generated_rules
    from headrace.cli_init_notes import _layer_counts, above_naming, family_naming_comments, layer_inference_notes
    from headrace.cli_init_notes import naming_comment
    from headrace.cli_init_proposals import measured_proposals, rules_body
    from headrace.config_infer import layers_left_out
    from headrace.rule_templates_frameworks import framework_layers, layers_with_files
    from headrace.layer_subprojects import other_family_subprojects, subprojects_comment
    from headrace.layer_graph_infer import units_clause
    from headrace.rule_ui import RuleUI
    guard = guard or _fresh_guard(root, kept_detect_by_files(root, force))  # answer 31: the key of the kept file
    named = kept_named(root, force, template)  # the language key of the rules file init keeps (Q35)
    # records: the path proposals, measured only for a rules file written anew (ruling 12 of the design); graphs: the
    # graph proposal made, whose units init's comment names (layer_graph_infer.units_clause)
    records = []
    graphs = []
    rules = generated_rules(guard, template, layers_from, named, measured_proposals(proposals, root, force), records,
                            graphs)
    # the families init writes for (Q11, Q12, Q35), the shared file's template and its family's
    scanned, template, pinned = template_placement(guard, template, named)
    if rules.get("layers") and framework_layers(template) is not None:  # follow-up tail T5
        rules["layers"] = layers_with_files(rules["layers"], _layer_counts(root, rules["layers"]))
    # For the caller, not keys of the rules file: the notes, the layer inference, the languages (written by
    # init_project, as family files or a section) and the proposals
    notes = rules.pop("notes", None)
    inference = _bounded_inference(rules.pop("layer_inference", None), graphs)  # as init's comments show it
    languages = rules.pop("languages", None)
    rules.pop("proposals", None)
    # The sub-projects of other language families, which the inferred layers leave alone, and the layer directories
    # left out because they hold one beside sources of the primary language (none when a template writes its own layers)
    inferred = template is None or "layers" not in next(t.config for t in RuleUI.TEMPLATES if t.name == template)
    # the family the layers are read from: the reach's when the graph gave them or none (ruling L8), else the primary's
    own = guard.reach_language if inference is not None and not (rules.get("layers") and "declined" in inference) else (
        guard.language)
    ordered = (own,) + tuple(name for name in guard.languages if name != own)
    others = other_family_subprojects(root, own, ordered, gitignore=guard.gitignore_index) if inferred else []
    left_out = layers_left_out(root, ordered, gitignore=guard.gitignore_index) if others else []
    comment = subprojects_comment(rules_comment, own, others, left_out)
    # the directories left out because no glob can name them, by their notes (the records, design K12, line G)
    from headrace.layer_graph_units import LeftOutNote
    left_out_notes = [note for note in notes or () if isinstance(note, LeftOutNote)]
    unnamed = list(dict.fromkeys(note.names["directory"] for note in left_out_notes if note.layer is not None))
    gone = gone_directories(left_out, unnamed) + (
        UNNAMED_GRAPH_CLAUSE.format(reason=inference["declined"]) if unnamed and inference and "declined" in inference
        else "")  # the graph's reason, where it was tried behind them (the second look's k12gb-2)
    no_layers = rules_comment(TEMPLATE_NO_LAYERS_COMMENT, name=template) if framework_layers(template) else (
        rules_comment(LEFT_OUT_NO_LAYERS_COMMENT, directories=gone) if gone else NO_LAYERS_COMMENT)
    inferred_comment = _layer_inference_comment(inference, layers_from, left_out or unnamed,
                                                inferred and rules.get("layers") or (), units_clause(graphs))
    said = naming_comment(guard, rules.get("naming") or {}, rules_comment)  # the counts behind inferred styles
    body = rules_body(rules, notes or [], records, rules_comment, shown_name)
    comments = family_naming_comments(guard, languages or {}, scanned, rules_comment)
    section = section_rules(languages or {}, single_file, shared_family(scanned), root)  # ruling 3's placement
    from headrace.config_infer_families import families_of
    from headrace.config_size_block import EMPTY_BLOCK  # no family found: the empty languages part (version 2.0)
    tail = languages_section_text(section, pinned, comments, records) if section or families_of(scanned) else EMPTY_BLOCK
    printed = layer_inference_notes(inference, rules.get("layers") or (), shown_name) + [
        "note: " + note.sentence(shown_name) for note in left_out_notes]  # each in init's escape of the names
    return _rules_header(rules, template) + "\n" + comment + (inferred_comment or (
        "" if rules.get("layers") else no_layers)) + above_naming(body, said) + tail, languages or {}, scanned, pinned, (
        printed), comments, records, section


def _rules_header(rules, template: Optional[str]) -> str:
    """The header of the rules file: the R rows only for rules that hold them, so the header of every other project
    stays as it was; with template, its first lines name it"""
    layout = _from_header_rows("rules_yaml_header")("r" in rules, "variables" in (rules.get("naming") or {}))
    return layout if template is None else TEMPLATE_FIRST_LINE.format(template=template) + (
        f"\n# Template: {template} (headrace init --template {template}); naming as inferred from the project\n"
        + layout.split("\n", 1)[1])


def _init_steps(rules_text: str) -> Tuple[str, ...]:
    """The next steps init prints after writing rules_text: the no-layers step in place of the review step when the
    text holds the comment init writes above layers: [] (with the directories or the template it names); the steps of
    _layer_inference_steps for a graph proposal or decline"""
    inferred = _layer_inference_steps(rules_text)
    if inferred is not None:
        return inferred
    if NO_LAYERS_COMMENT in rules_text:
        return (INIT_NEXT_STEPS[0], NO_LAYERS_STEP) + INIT_NEXT_STEPS[2:]
    name = rules_text.partition(TEMPLATE_NO_LAYERS_COMMENT.split("{name}")[0])[2].split(" ", 1)[0]
    if name:  # the template's name follows the head of its comment up to the next space
        return (INIT_NEXT_STEPS[0], TEMPLATE_NO_LAYERS_STEP.format(template=name)) + INIT_NEXT_STEPS[2:]
    head, tail = LEFT_OUT_NO_LAYERS_COMMENT.split("{directories}")
    start = rules_text.find(head)
    if start < 0:
        return INIT_NEXT_STEPS
    directories = rules_text[start + len(head):rules_text.index(tail, start)]
    return (INIT_NEXT_STEPS[0], LEFT_OUT_NO_LAYERS_STEP.format(directories=directories)) + INIT_NEXT_STEPS[2:]


def _init_enforcement_text() -> str:
    """enforcement.json written by init: the built-in default rules, with the enforcement layer enabled"""
    from headrace.enforcement import EnforcementLayer
    rules = [{"name": r.name, "description": r.description, "check_type": r.check_type, "threshold": r.threshold,
              "blocking": r.blocking} for r in EnforcementLayer.DEFAULT_RULES]
    return json.dumps({"enforcement": {"enabled": True, "rules": rules}}, indent=2) + "\n"


def _refuses_layers_from(layers_from) -> bool:
    """Whether layers_from is no value of layer_graph_infer.LAYERS_FROM, after printing init's error line for it"""
    from headrace.layer_graph_infer import checked_layers_from
    try:
        checked_layers_from(layers_from)
    except ValueError as e:
        print(visible(f"error: {e}"), file=sys.stderr)
        return True
    return False


def _first_files(rules_text, enforcement: bool, schema: bool) -> List[Tuple[str, object]]:
    """(path, text maker) of the files init writes before the family files: the rules file, with schema its schema's
    copy after it (cli_init_schema), and with enforcement .headrace/enforcement.json"""
    return with_schemas([(RULES_YAML, rules_text)], schema) + (
        [(ENFORCEMENT_JSON, _init_enforcement_text)] if enforcement else [])


def _left_unchanged(files: List[Tuple[str, object]], rel: str, beside) -> None:
    """init's line for a file it leaves unchanged; the copy of the file's schema that follows it in files is not
    written either, since nothing would name it (cli_init_schema.without_copy_of); what beside() gives (_beside_kept)
    is written next"""
    from headrace.cli_init_schema import without_copy_of
    print(f"{rel} exists, left unchanged (use --force to overwrite)")
    files[:] = without_copy_of(files, rel)
    files[1:1] = beside()


def _beside_kept(rel: str, template: Optional[str], single_file: bool, schema: bool, root: Path, placement,
                 parts) -> List[Tuple[str, object]]:
    """(path, text maker) of what init writes beside the rules file it keeps (rel): the family file of a language's
    standard template placed in its family's rules, with schema its schema's copy, or the note printed in its place
    (cli_init_families.kept_template_files, the lead's ruling R1); nothing for another file or another template"""
    from headrace.cli_init_families import kept_template_files
    if rel != RULES_YAML or template is None:
        return []
    files, note = kept_template_files(root, placement(), parts, single_file)
    if note:
        print(note)
    return with_schemas(files, schema)


def init_project(root, force: bool = False, template: Optional[str] = None, enforcement: bool = True,
                 layers_from: str = "auto", single_file: bool = False, schema: bool = False,
                 proposals: bool = True) -> int:
    """Create .headrace/rules.yaml and .headrace/enforcement.json under root (a path or a string); without enforcement,
    the rules file alone, and the closing lines name only it. An existing file is left unchanged unless force is set.
    With template (of RuleUI.TEMPLATES), rules.yaml holds generate_rules(template=) and one note names the directories
    the template names that root lacks. layers_from is generate_rules' (layer_graph_infer.LAYERS_FROM). Several language
    families: family files or with single_file a languages section, the lines of cli_init_families, and with force the
    family files kept (R3-21). schema: _first_files. proposals: the path proposals (config_proposals; False writes
    none, init --no-proposals), said by cli_init_proposals. Returns the exit code (0; 1 when a file cannot be written;
    2 for an unknown template or layers_from value, or a refusal, with nothing written)"""
    from headrace.cli_init_families import commit_step, forced_over, init_makers, print_kept
    from headrace.cli_init_notes import with_baseline_step
    from headrace.cli_init_proposals import counted_review_step
    from headrace.utils import safe_write_text
    root = Path(root)
    if _refuses_layers_from(layers_from) or (makers := init_makers(
            root, template, layers_from, force, _fresh_guard, functools.partial(_init_rules_parts, proposals=proposals,
                                                                                single_file=single_file))) is None:
        return 2
    parts, placement, said_kept = makers  # each made once, and only when needed (a second init computes nothing, L13)
    steps = INIT_NEXT_STEPS
    if (earlier := forced_over(root, force, single_file)) is None:  # the family files an earlier run left (R3-21)
        return 2
    rules_text = lambda: parts()[0]  # noqa: E731  (its languages section, single_file's or the sizes alone, included)
    files = _first_files(rules_text, enforcement, schema)
    families_written = []
    for rel, make_text in files:  # the family files are inserted after the rules file once it is written
        existed = os.path.lexists(root / rel)  # found before its text is made (the lead's ruling L13)
        if existed and force:  # a file replaced drops its comments: said before writing (ruling 12 of design D)
            from headrace.rule_ui import holds_comments
            if holds_comments(root, rel):
                print(f"note: {INIT_REPLACES.format(file=rel)}")
        try:
            written = None if existed and not force else safe_write_text(root, rel, (written_text := make_text()),
                                                                         overwrite=force)
        except (OSError, ValueError) as e:
            print(f"error: cannot write {rel} ({error_reason(e) if isinstance(e, OSError) else e})", file=sys.stderr)
            return 1
        if written is None:
            (said_kept if rel == RULES_YAML else bool)()  # a rules file that cannot be read is still said
            _left_unchanged(files, rel, lambda: _beside_kept(rel, template, single_file, schema, root, placement, parts))
            continue
        print(f"{'overwrote' if existed else 'created'} {rel}")
        families_written += [rel] if rel not in (RULES_YAML, ENFORCEMENT_JSON) else []
        if rel == RULES_YAML:
            steps = counted_review_step(with_baseline_step(_init_steps(written_text)), parts()[6], single_file)
            files[1:1] = with_schemas(_after_rules_file(root, template, parts(), single_file), schema)
    print_kept(earlier, families_written, single_file)
    for line in steps:
        line = line if enforcement or line != INIT_NEXT_STEPS[2] else RULES_ONLY_COMMIT_STEP
        print(commit_step(line, RULES_YAML, ENFORCEMENT_JSON if enforcement else None, families_written)
              if line in (INIT_NEXT_STEPS[2], RULES_ONLY_COMMIT_STEP) else line)
    print_mcp_configuration(root)
    return 0


def _after_rules_file(root: Path, template: Optional[str], parts, single_file: bool) -> List[Tuple[str, object]]:
    """What init does once it has written the rules file: print the template's or the frameworks' notes and the line
    for the families that get no family file (or section); return (path, text maker) of each family file to write
    next (none with single_file, whose sections are in the rules file)"""
    from headrace.cli_init_families import family_file_languages, family_files, family_parts, nothing_differs_line
    from headrace.cli_init_families import shared_family
    from headrace.cli_init_notes import _framework_notes, _template_notes
    from headrace.config_infer_families import undecided_notes
    from headrace.cli_init_proposals import proposal_lines
    for note in parts[4] + proposal_lines(parts[6], shown_name):  # the pairs and circles of layers, the proposals
        print(note)
    for note in _template_notes(root, template) if template else _framework_notes(root, shown_name):
        print(note)
    for note in undecided_notes(parts[2], template):  # generate_rules' note, in init's form of a note
        print(f"note: {note}")
    from headrace.config_size_block import FALLBACK_NOTE, NO_LANGUAGE_NOTE
    from headrace.config_infer_families import families_of
    # the fallback and the true ways to write a family (the designer's ruling 1), or where init found no family to
    # write, that fact in its words (the empty repository of version 2.0)
    from headrace.rule_ui import RuleUI  # a preset's limits are written in the shared size even where no family is
    preset = any(item.name == template and item.category == "preset" for item in RuleUI.TEMPLATES)  # found (ruling 1)
    print(f"note: {FALLBACK_NOTE if families_of(parts[2]) or preset else NO_LANGUAGE_NOTE}")
    line = nothing_differs_line(parts[2], parts[7] if single_file else family_file_languages(
        parts[1], shared_family(parts[2])), single_file)
    if line:
        print(line)
    return [] if single_file else [(path, lambda text=text: text) for path, text in family_files(*family_parts(parts))]


# ---------- the MCP server command of the running installation (printed at the end of init) ----------

MCP_COMMAND = "headrace-mcp"
# The names of the running headrace script: the console script, its Windows launcher, and the script beside it
HEADRACE_SCRIPT_NAMES = ("headrace", "headrace.exe", "headrace-script.py")
MCP_PATH_LINE = "the MCP server of this installation: "
# The label of a headrace-mcp found only on PATH, which may be another installation's command (E2E review R2)
MCP_ON_PATH_LINE = "the MCP server found on PATH, which may belong to another installation: "
MCP_CONFIG_LINE = "an MCP client configuration for this project, with that absolute path as its command:"
MCP_HOW_TO_FIND = ("the MCP server: write the absolute path of headrace-mcp as the command in the MCP client "
                   "configuration; find it with command -v headrace-mcp (macOS and Linux) or where headrace-mcp (Windows)")


def _editable_holds(dist, running: str) -> bool:
    """Whether dist is an editable install (its direct_url.json marks dir_info editable) whose file: URL directory
    contains running, the real path of the running headrace"""
    import urllib.parse
    import urllib.request
    direct = json.loads(dist.read_text("direct_url.json") or "{}")
    url = urllib.parse.urlparse(direct.get("url") or "")
    if (direct.get("dir_info") or {}).get("editable") is not True or url.scheme != "file":
        return False
    directory = os.path.normcase(os.path.realpath(urllib.request.url2pathname(url.path)))
    return running.startswith(directory.rstrip(os.sep) + os.sep)


def _recorded_command(name: str, windows: bool) -> Optional[str]:
    """The command name among the files the RECORD of the running headrace distribution lists (the installed
    distribution whose headrace/__init__.py is headrace.__file__, or the editable one whose directory contains it,
    _editable_holds), wherever its scheme put the scripts; None when there is none, as for a source checkout on
    sys.path"""
    import importlib.metadata
    import headrace
    running = os.path.normcase(os.path.realpath(headrace.__file__))
    try:
        for dist in importlib.metadata.distributions(name="headrace"):
            if (os.path.normcase(os.path.realpath(dist.locate_file("headrace/__init__.py"))) != running
                    and not _editable_holds(dist, running)):
                continue
            for entry in dist.files or ():
                if entry.name == name:
                    return command_in(os.path.dirname(dist.locate_file(entry)), name, windows)
    except Exception:  # unreadable metadata names no command; init itself has succeeded
        return None
    return None


def _scripts_directory(user: bool) -> Optional[str]:
    """The scripts directory of the interpreter's scheme, or of the user scheme (pip install --user) with user, when
    headrace is imported from that scheme's site-packages (purelib or platlib); None otherwise, so the installation of
    another Headrace (a venv run with a source checkout, another user install) never counts"""
    import headrace
    try:
        scheme = (sysconfig.get_preferred_scheme("user"),) if user else ()
        libs = [sysconfig.get_path(key, *scheme) for key in ("purelib", "platlib")]
        scripts = sysconfig.get_path("scripts", *scheme)
    except (KeyError, ValueError):
        return None
    site = os.path.normcase(os.path.dirname(os.path.dirname(os.path.realpath(headrace.__file__))))
    return scripts if any(lib and os.path.normcase(os.path.realpath(lib)) == site for lib in libs) else None


def _installation_command(argv0: Optional[str], windows: bool) -> Optional[str]:
    """The absolute path of the headrace-mcp command of the running installation: the one beside the running headrace
    script (argv0, sys.argv[0] when None; only when it is the path of a headrace script, so the working directory never
    counts), then the one the RECORD of the running distribution lists, then the one in the scripts directory of the
    interpreter's scheme, then of the user scheme, each when headrace is imported from that scheme (_scripts_directory);
    headrace-mcp.exe on Windows. None when there is none"""
    argv0 = sys.argv[0] if argv0 is None else argv0
    name = MCP_COMMAND + (".exe" if windows else "")
    beside = None
    if os.path.dirname(argv0 or "") and os.path.basename(argv0).lower() in HEADRACE_SCRIPT_NAMES:
        beside = os.path.dirname(os.path.abspath(argv0))
    return (command_in(beside, name, windows) or _recorded_command(name, windows)
            or command_in(_scripts_directory(user=False), name, windows)
            or command_in(_scripts_directory(user=True), name, windows))


def labelled_mcp_command(argv0: Optional[str] = None, windows: Optional[bool] = None
                         ) -> Tuple[Optional[str], Optional[str]]:
    """The one lookup of the headrace-mcp command, as init prints it: (MCP_PATH_LINE, the running installation's command
    (_installation_command)), else (MCP_ON_PATH_LINE, the one in the first absolute directory of PATH that holds one),
    else (None, None); headrace-mcp.exe on Windows (windows: sys.platform == "win32" when None)"""
    windows = sys.platform == "win32" if windows is None else windows
    command = _installation_command(argv0, windows)
    if command is not None:
        return MCP_PATH_LINE, command
    command = command_on_path(MCP_COMMAND + (".exe" if windows else ""), windows)
    return (MCP_ON_PATH_LINE, command) if command is not None else (None, None)


def find_mcp_command(argv0: Optional[str] = None, windows: bool = sys.platform == "win32") -> Optional[str]:
    """The absolute path of the headrace-mcp command: the command of labelled_mcp_command (the running installation's,
    else the one in the first absolute directory of PATH that holds one; headrace-mcp.exe on Windows). None when there is
    none"""
    return labelled_mcp_command(argv0, windows)[1]


def print_mcp_configuration(root: Path) -> None:
    """The last lines of init: the label and the command of labelled_mcp_command (this installation's headrace-mcp, or
    the one found only on PATH under its own label), and an MCP client configuration (the mcpServers shape of the
    README) with that command and HEADRACE_PROJECT set to the project's absolute path; one line on how to find the
    command when there is none"""
    label, command = labelled_mcp_command()
    if command is None:
        print(MCP_HOW_TO_FIND)
        return
    print(label + command)
    print(MCP_CONFIG_LINE)
    server = {"command": command, "env": {"HEADRACE_PROJECT": str(Path(root).resolve())}}
    print(json.dumps({"mcpServers": {"headrace": server}}, indent=2))
