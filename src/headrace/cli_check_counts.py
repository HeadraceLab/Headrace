"""
CLI check counts - the line of the layer-rule violations per pair of layers (wish W8, rulings B1-B3) that the text and
the Markdown output of headrace check <dir> add, written from the summary's key layer_violations

The counts themselves moved with the directory result to core_directory_counts (stream dir-move of 2026-11-29),
which builds them below both front ends; every name moved is re-exported here.
"""
from typing import Dict

from headrace.core_directory_counts import (layer_violations, add_counts, add_layer_violations,  # noqa: F401  (moved)
                                          UNREAD_FUNCTIONS_NOTE, _unread_notes, counted_unread_notes,
                                          unmeasured_functions, add_unmeasured_functions)
from headrace.utils import count_noun

LAYER_VIOLATIONS_LINE = "Layer violations by pair: {pairs}"
# The pairs the line names; the others are counted ("and 2 more pairs")
LAYER_PAIRS_SHOWN = 10


def layer_violations_line(found: Dict) -> str:
    """The text line of layer_violations' found: "Layer violations by pair: views -> repos 3, repos -> services 1", at
    most LAYER_PAIRS_SHOWN pairs and then ", and N more pairs"; "" without any"""
    from headrace.cli_init import shown_name  # names from the project, as init prints them (G4, rework RW5)
    pairs = list((found or {}).get("by_pair") or [])
    if not pairs:
        return ""
    named = ", ".join(f"{shown_name(pair['source'])} -> {shown_name(pair['target'])} {pair['count']}"
                      for pair in pairs[:LAYER_PAIRS_SHOWN])
    more = len(pairs) - LAYER_PAIRS_SHOWN
    return LAYER_VIOLATIONS_LINE.format(pairs=named + (f", and {count_noun(more, 'more pair', plural='more pairs')}" if more > 0 else ""))
