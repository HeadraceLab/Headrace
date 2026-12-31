"""
Config layers - the loader of the layers section of a rules file (moved out of config_normalize, which calls it), with
the allowances of a layer entry, allowed_dependencies (the designer's answer 39 of 2026-11-27; design-rules-forms
section 1, the lead's rulings D1 to D3)

An allowance lets one file of a layer (from, its project-relative path) depend on one layer (to) that the layer
forbids, and states why (reason). A mistake in an entry never allows anything: an entry of the wrong shape, without a
reason, or whose to names no layer is skipped with a warning (an error of rules check); an entry that allows nothing
for another reason is kept and rules check names why (config_lint_layers).
"""

from typing import Any, Dict, List, Optional

from .checkers.path_globs import normalize_rel_path
from .config_enforcement import _string_list, normalize_forbidden_packages
from .config_keys import wrong
from .project_paths import join_written

# The key, and what the warnings on its shape say an entry holds
ALLOWED_KEY = "allowed_dependencies"
ENTRY_WORDS = "from (one file), to (one layer name) and reason"


def normalize_layers(layers: List, warn) -> List[Dict]:
    """Each layer must be a mapping with name (a non-empty string) and pattern (a string or a list of strings), otherwise
    the layer is skipped; forbidden_dependencies is a list of layer names (comma-separated when written as a
    string) and is treated as an empty list when its type is wrong; forbidden_packages is a list of package names
    (see normalize_forbidden_packages), dropped when its type is wrong, and null counts as omitted;
    allowed_dependencies as normalize_allowances reads it, once every layer is read (to names one of them)."""
    result = []
    for i, layer in enumerate(layers, 1):
        if not isinstance(layer, dict):
            warn(wrong(f"layers item {i} should be a mapping with name and pattern, skipped", "layers[].name", layer,
                       ("layers", i - 1), "a mapping with name and pattern"))
            continue
        name = layer.get("name")
        if not isinstance(name, str) or not name.strip():
            warn(wrong(f"layers item {i} is missing name (string), skipped", "layers[].name", name,
                       ("layers", i - 1, "name")))
            continue
        pattern = layer.get("pattern")
        if isinstance(pattern, list):
            pattern = [p for p in pattern if isinstance(p, str)]
        if not (isinstance(pattern, str) or isinstance(pattern, list)) or not _string_list(pattern):
            warn(wrong(f"layer '{name}' is missing pattern (string or list of strings), skipped", "layers[].pattern",
                       layer.get("pattern"), ("layers", i - 1, "pattern")))
            continue
        item = _Layer(layer)
        item["pattern"] = pattern
        forbidden = item.get("forbidden_dependencies")
        if forbidden is None:
            item["forbidden_dependencies"] = []
        else:
            names = _string_list(forbidden)
            if names is None or (isinstance(forbidden, list) and len(names) != len(forbidden)):
                warn(wrong(f"layer '{name}': forbidden_dependencies should be a list of layer names, " +
                           ("treated as an empty list" if names is None else "non-string items ignored"),
                           "layers[].forbidden_dependencies", forbidden, ("layers", i - 1, "forbidden_dependencies")))
            item["forbidden_dependencies"] = names or []
        packages = item.pop("forbidden_packages", None)
        if packages is not None:
            packages = normalize_forbidden_packages(packages, f"layer '{name}': ", warn,
                                                    ("layers", i - 1, "forbidden_packages"))
            if packages is not None:
                item["forbidden_packages"] = packages
        item.place = i - 1  # its position in the file, for a refusal's line (dropped below)
        result.append(item)
    return normalize_allowances(_named_once(_known_names(result, warn), warn), warn)


class _Layer(dict):
    """A layer entry as read, with its position in the file (place) while the section is read"""
    place = 0


def _known_names(layers: List[Dict], warn) -> List[Dict]:
    """layers, each forbidden name checked against the layers read (C03-1): a name that names no layer forbids
    nothing, so it is a wrong value of forbidden_dependencies (its fallback would loosen the gate)"""
    from .checkers.dependency import RESERVED_LAYER_NAMES
    names = [layer["name"] for layer in layers]
    for layer in layers:
        unknown = [name for name in layer["forbidden_dependencies"] if name not in names
                   and name not in RESERVED_LAYER_NAMES]
        if unknown:
            warn(wrong(f"layer '{layer['name']}': forbidden_dependencies names no layer: {', '.join(unknown)}",
                       "layers[].forbidden_dependencies", layer["forbidden_dependencies"],
                       ("layers", layer.place, "forbidden_dependencies"),
                       f"a list of the names of the layers of the file ({', '.join(dict.fromkeys(names))})",
                       f"which names no layer: {', '.join(unknown)}"))
    return layers


def _named_once(layers: List[Dict], warn) -> List[Dict]:
    """layers, a second entry of a name refused (C04-3): the check reads the first entry of a name only, so the
    second's rules would vanish without a word"""
    seen = set()
    for layer in layers:
        if layer["name"] in seen:
            warn(wrong(f"layer '{layer['name']}': a second entry of the name, whose rules the check would not read",
                       "layers[].name", layer["name"], ("layers", layer.place, "name"),
                       "a name no other entry of the layers section has",
                       "the name of an earlier entry, whose rules alone the check reads"))
        seen.add(layer["name"])
    return [dict(layer) for layer in layers]


def normalize_allowances(layers: List[Dict], warn) -> List[Dict]:
    """The allowed_dependencies of each layer (in place, and returned): null counts as not written; a value that is no
    list is ignored whole; an entry is kept as {"from", "to", "reason"} (from as a project-relative POSIX path, every
    value stripped, any other key kept for rules check to name) when it is a mapping whose from is a path inside the
    project, whose to is a non-empty string, whose reason is a non-empty string, and whose to names a layer read;
    otherwise it is skipped, each with a warning. The first warning of an entry whose to names no layer lists the
    layers, the later ones do not, so that the warnings grow with the layers plus the entries, never with their
    product (repair line R-E, the lead's ruling 7 as changed on 2026-12-12). The key is dropped when no entry is
    kept."""
    from .checkers.dependency import RESERVED_LAYER_NAMES
    names = _LayerNames(layer["name"] for layer in layers if layer["name"] not in RESERVED_LAYER_NAMES)
    for layer in layers:
        value = layer.pop(ALLOWED_KEY, None)
        if value is None:
            continue
        name = layer["name"]
        if not isinstance(value, list):
            warn(f"layer '{name}': allowed_dependencies should be a list of entries with {ENTRY_WORDS}, ignored")
            continue
        kept = [entry for entry in (_allowance(index, entry, names, name, warn)
                                    for index, entry in enumerate(value, 1)) if entry is not None]
        if kept:
            layer[ALLOWED_KEY] = kept
    return layers


def _text(value: Any) -> Optional[str]:
    return value.strip() if isinstance(value, str) and value.strip() else None


def _inside(path: Optional[str]) -> Optional[str]:
    """A from as a project-relative POSIX path, or None when it names no path inside the project (the kind project
    path, as baseline.file reads it): backslashes read as separators, then the one judge of a written path
    (project_paths.join_written) says whether it stays in the project; the root itself names no file. It
    normalises before it asks, as baseline.inside_project does and no other site, so ./C:/x is no path at these two keys
    and is one elsewhere: a from allows a dependency and a baseline holds findings back, and a setting that lets
    something pass must not come to read more than it did"""
    return (join_written("", normalize_rel_path(path)) or None) if path else None


class _LayerNames:
    """The layer names an allowance may name, in their order and as a set, and whether a warning has listed them"""

    def __init__(self, names):
        self.order = list(dict.fromkeys(names))
        self.known = set(self.order)
        self.listed = False

    def unknown(self, layer: str, source: str, target: str) -> str:
        """The warning of an entry whose to names no layer: with the layers the first time only"""
        if self.listed:
            return f"layer '{layer}': allowed dependency {source} on '{target}' names no layer, skipped"
        self.listed = True
        return (f"layer '{layer}': allowed dependency {source} on '{target}' names no layer (layers: "
                f"{', '.join(self.order)}), skipped")


def _allowance(index: int, entry: Any, names: "_LayerNames", name: str, warn) -> Optional[Dict]:
    """normalize_allowances' entry, or None with its warning"""
    source = _inside(_text(entry.get("from"))) if isinstance(entry, dict) else None
    target = _text(entry.get("to")) if isinstance(entry, dict) else None
    if not source or not target:
        warn(f"layer '{name}': allowed_dependencies item {index} should be a mapping with {ENTRY_WORDS}, skipped")
        return None
    reason = _text(entry.get("reason"))
    if reason is None:
        warn(f"layer '{name}': allowed dependency {source} on '{target}' has no reason, skipped")
        return None
    if target not in names.known:
        warn(names.unknown(name, source, target))
        return None
    return {**entry, "from": source, "to": target, "reason": reason}


def allowance_words(layer: str, allowance: Dict) -> str:
    """An allowance in effect, as rules check and check_dependency state it, the reason on one line"""
    return (f"layer '{layer}': {allowance['from']} may depend on the '{allowance['to']}' layer: "
            f"{' '.join(allowance['reason'].split())}")
