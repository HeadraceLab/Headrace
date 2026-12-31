"""
Config infer sentences - the sentences headrace init and generate_rules write about the layers of the directory names
when auto reads the import graph (the proposal takes their place, or declines behind them), and the values they are
written from; moved out of layer_graph_infer unchanged, which re-exports them (CARVED_BEFORE, CARVED_AFTER and
kept_names stood beside the layer helpers of config_infer until 2026-12-13)
"""
from typing import Callable, Dict, List, Optional, Sequence, Tuple

# The clause the proposal note starts with in auto when the proposal takes the place of the names' layers, none of
# which forbids anything (ruling 8 of the init-proposals design)
NAMES_FORBID_NOTHING_NOTE = ("the {layers} the directory names give{before} ({names}) {forbid} nothing, so the import "
                             "graph was read instead; ")
# In auto, when no layer of the names forbids anything and the import graph gives no proposal: the note, with the
# graph's own reason (the lead's ruling of 2026-11-29 on the stream auto-graph); the names' layers stay
NAMES_KEPT_NOTE = ("the {layers} the directory names give{before} ({names}) {forbid} nothing, and the import graph gives "
                   "no proposal ({reason}), so the layers of the directory names stay{after}; review them before relying "
                   "on them")
# init's lines for the two cases: the line the proposal comment gains after its first and the step; and, behind a
# declined graph, the comment above the names' layers and the step, with the reason's clause GRAPH_DECLINED_CLAUSE
NAMES_FORBID_NOTHING_COMMENT = ("# The {layers} the directory names give{before} ({names}) {forbid} nothing, so the layers "
                                "are taken from the import graph instead.\n")
NAMES_FORBID_NOTHING_STEP = ("  - review the proposed layers in .headrace/rules.yaml (inferred from the import graph, since "
                             "the layers the directory names give{before} forbid nothing), then run headrace rules check")
NAMES_KEPT_COMMENT = ("# The {layers} the directory names give{before} ({names}) {forbid} nothing, and {clause}.\n# The "
                      "layers stay as the directory names give them{after}: review them before relying on them.\n")
NAMES_KEPT_STEP = ("  - review the layers in .headrace/rules.yaml (the layers the directory names give{before} forbid "
                   "nothing, and {clause}), then run headrace rules check")
# The reason clause of init's comments and steps when the graph inference declined (ruling 13, A7.10b)
GRAPH_DECLINED_CLAUSE = "the import graph gives no proposal: {reason}"

# Where the carve-out (config_infer) changed the names' layers, the sentences above speak of the layers auto
# decided on (layer_inference's names_without_carve_out) and say so
CARVED_BEFORE, CARVED_AFTER = " without the carve-out", ", with the carve-out"


def kept_names(inference: Optional[Dict], layers: Sequence[Dict]) -> Optional[Tuple[List[str], str, str]]:
    """The names, CARVED_BEFORE and CARVED_AFTER of NAMES_KEPT_COMMENT, NAMES_KEPT_NOTE and NAMES_KEPT_STEP
    (layer_graph_infer) when the summary inference declined behind the names' layers (layers, which then come from the
    names): the names of the layers auto decided on, those of names_without_carve_out where the carve-out changed them
    (then with the two clauses, else ""), None otherwise"""
    if "declined" not in (inference or {}) or not layers:
        return None
    carved = inference.get("names_without_carve_out")
    return (carved or [layer["name"] for layer in layers], CARVED_BEFORE if carved else "",
            CARVED_AFTER if carved else "")


def replaced_name_values(inference: Optional[Dict]) -> Optional[Dict[str, str]]:
    """name_values for the replaced_name_layers of the summary inference, with before (CARVED_BEFORE where the
    carve-out changed which layers the names give: names_without_carve_out); None when the proposal took no names'
    place"""
    names = name_values((inference or {}).get("replaced_name_layers") or ())
    carved = (inference or {}).get("names_without_carve_out")
    return {**names, "before": CARVED_BEFORE if carved else ""} if names else None


def forbid_nothing_step(rules_text: str) -> Optional[str]:
    """NAMES_FORBID_NOTHING_STEP for a rules text that holds NAMES_FORBID_NOTHING_COMMENT (with CARVED_BEFORE where its
    line has it); None otherwise"""
    head = NAMES_FORBID_NOTHING_COMMENT.split("{forbid}")[1].rstrip("\n")
    line = next((line for line in rules_text.split("\n") if line.startswith("# The ") and head in line), None)
    if line is None:
        return None
    return NAMES_FORBID_NOTHING_STEP.format(before=CARVED_BEFORE if CARVED_BEFORE + " (" in line else "")


def name_values(names: Sequence[str]) -> Optional[Dict[str, str]]:
    """The values of NAMES_FORBID_NOTHING_NOTE, NAMES_KEPT_NOTE and init's lines on them (layers, names, forbid; in
    the singular for one layer) for the names of the names' layers; None for none"""
    if not names:
        return None
    one = len(names) == 1
    return {"layers": "layer" if one else "layers", "names": ", ".join(names), "forbid": "forbids" if one else "forbid"}


def kept_name_values(inference: Optional[Dict], layers: Sequence[Dict]) -> Optional[Dict[str, str]]:
    """name_values with before and after for the names kept_names gives; None without them"""
    kept = kept_names(inference, layers)
    return {**name_values(kept[0]), "before": kept[1], "after": kept[2]} if kept else None


def kept_names_comment(comment: Callable[..., str], inference: Optional[Dict], layers: Sequence[Dict]) -> str:
    """NAMES_KEPT_COMMENT written by comment (cli_init.rules_comment) with kept_name_values; "" without them"""
    names = kept_name_values(inference, layers)
    return comment(NAMES_KEPT_COMMENT, clause=GRAPH_DECLINED_CLAUSE.format(reason=inference["declined"]), **names) if (
        names) else ""


def kept_names_step(rules_text: str) -> Optional[str]:
    """NAMES_KEPT_STEP with the clause of the comment of kept_names_comment in rules_text; None without it"""
    head, tail = NAMES_KEPT_COMMENT.split("\n")[0].split("{clause}")
    marker, start = head.split("{forbid}")[1] + GRAPH_DECLINED_CLAUSE.split("{")[0], head.split("{")[0]
    for line in rules_text.split("\n"):
        if line.startswith(start) and marker in line and line.endswith(tail):
            return NAMES_KEPT_STEP.format(clause=line[line.index(marker) + len(head.split("{forbid}")[1]):-len(tail)],
                                          before=CARVED_BEFORE if CARVED_BEFORE + " (" in line else "")
    return None
