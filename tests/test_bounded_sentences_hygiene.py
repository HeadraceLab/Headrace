"""K6 line A, the guard of shape C-1 (design-k6-bounded-notes-20261222.v2, section 2.1 and test 6; the lead's ruling,
point 3): how a sentence shows the repository's input is decided in one place, headrace.visible (cut_text, cut_shown,
named_then_counted, counted_rest). The search below finds the sites that decide it themselves, line by line in every
module of src/headrace:
(i) a count of the rest made by hand: "and {...} more", "and {count_noun(" or "and others (";
(ii) a list cut by hand with no count: a text ", ..." after the names;
(iii) a value cut by hand: a slice followed by "..." (rule A or rule B), and "; the first five: ".
visible.py (the holder) and core_result_json.py (bound_words, the bound of a LIST in an MCP answer, K3's fact) are left
out; the MCP instructions' modules are exempt by kind: their bound is the instructions' own, the designer's
1,500-character rule (answers-to-questions-20261212.md :33), another fact than K6's.
PARKED lists the sites left, file by file, with the place each is parked for; a file's count may only shrink: a new site
fails, and a site moved to the holder lowers its file's count here in the same change (the parked sites are taken by
K16, the lead's ruling, point 3)."""
import re
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent.parent / "src" / "headrace"

FORMS = re.compile(r'and \{[^}]*\} more|and \{count_noun\(|and others \(|", \.\.\."|\[:[^\]]*\] *\+ *"\.\.\."'
                   r'|; the first five: ')

HOLDERS = {"visible.py": "the holder itself",
           "core_result_json.py": "bound_words: how an MCP answer bounds a list (K3's fact, not a sentence's)"}
_INSTRUCTIONS = "the MCP instructions' own bound, the designer's 1,500-character rule (12-12 :33): another fact"
EXEMPT_BY_KIND = {name: _INSTRUCTIONS for name in ("mcp_deviations.py", "mcp_notes.py", "mcp_overrides.py",
                                                   "mcp_sections.py")}

_K16 = "K16 (the lead's ruling on K6, point 3): gives the count already; converting it moves words people read"
_NO_COUNT = "K16: names a list with ', ...' and no count"
_WIDTH_A = "K16: a value cut by rule (A), the first w characters then '...'; converting it moves it by three characters"
_K1 = "K1's refusals (config_not_read._cut, rule A): converted when K1's lines are done, announced then"

PARKED = {
    "baseline.py": (1, _NO_COUNT),
    "checkers/duplication.py": (2, _K16 + " ('and others (N in all)')"),
    "cli_baseline.py": (2, _NO_COUNT + " (the callers of :367 not traced)"),
    "cli_baseline_neighbours.py": (1, _NO_COUNT),
    "cli_check_counts.py": (1, _K16),
    "cli_graph.py": (1, _K16 + " (the problems beyond graph_validate.MAX_SHOWN)"),
    "cli_init.py": (1, _K16),
    "cli_init_notes.py": (2, _K16),
    "config_not_read.py": (1, _K1),
    "core_directory_summary.py": (3, _NO_COUNT + " (NO_LAYER_NAMES)"),
    "gitignore.py": (1, "N-207: a log line that names the .gitignore files not read with ', ...' and no count"),
    "graph_json.py": (1, "N-210 and K16: a node label cut at LABEL_CHARS by rule (A); in the circular diagram (the line "
                         "after it) with no '...' at all, a silent cut this search does not see"),
    "graph_json_format.py": (1, _WIDTH_A),
    "graph_validate.py": (1, _WIDTH_A),
    "languages.py": (1, _WIDTH_A),
    "layer_graph_infer.py": (1, _K16),
    "project_map.py": (1, _NO_COUNT + " (a log line)"),
    "r_manifests.py": (2, "N-44: converted only with the designer's question 4 (ruled (c) on 2026-12-22)"),
    "repository_files.py": (1, "K4's reason, rule (B) already: K16"),
    "source_extensions.py": (1, _K16),
    "source_links.py": (1, _K16),
    "tools/scan_tools.py": (1, _K16 + " ('the first five: ', FOLDED_MAX_FILES)"),
}


def _sites():
    found = {}
    for path in sorted(PACKAGE.rglob("*.py")):
        name = path.relative_to(PACKAGE).as_posix()
        if name in HOLDERS or name in EXEMPT_BY_KIND:
            continue
        count = sum(1 for line in path.read_text(encoding="utf-8").splitlines() if FORMS.search(line))
        if count:
            found[name] = count
    return found


def test_no_new_site_shows_the_repository_s_input_by_hand():
    found = _sites()
    grown = {name: (count, PARKED.get(name, (0, ""))[0]) for name, count in found.items()
             if count > PARKED.get(name, (0, ""))[0]}
    assert not grown, (f"a sentence cuts a value or counts a list by hand (found, parked): {grown}; ask "
                       "headrace.visible's cut_shown, cut_text or named_then_counted instead")


def test_the_parked_list_only_shrinks():
    found = _sites()
    stale = {name: (found.get(name, 0), count) for name, (count, _) in PARKED.items() if found.get(name, 0) < count}
    assert not stale, f"a parked site was converted (found, parked): {stale}; lower its count in PARKED"


def test_every_parked_entry_names_its_place():
    assert all(reason for _, reason in PARKED.values())
    assert set(PARKED).isdisjoint(HOLDERS) and set(PARKED).isdisjoint(EXEMPT_BY_KIND)


def test_the_search_finds_each_form():
    """The twin of the guard: each form, written as a site would write it, is found"""
    lines = ['text += f" and {rest} more"', 'f"and {count_noun(rest, \'more file\')}"', 'x += " and others ("',
             'shown = ", ".join(names[:3]) + (", ..." if len(names) > 3 else "")',
             'label = text[:30] + "..." if len(text) > 30 else text', 'f"{n} files; the first five: {names}"']
    assert all(FORMS.search(line) for line in lines)
    assert not FORMS.search('named = cut_shown(key, _UNKNOWN_CHARS)')


def test_the_sites_k6_converts_are_on_the_holder():
    found = _sites()
    for name in ("tools/base.py", "trend.py", "config_scope.py"):
        assert name not in found, name
