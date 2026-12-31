"""
The r section's line of the MCP instructions (decisions Addendum 11 and 15): each check the section turns on, its
directories, entry points, artifacts and requirements; moved out of mcp_sections, whose sections call it.
"""
from typing import Any, Callable, Dict, List, Sequence


def _paths(entries: Any) -> List[Any]:
    """The paths of a list of {paths, ...} entries, in order, each once"""
    found: List[Any] = []
    for entry in entries if isinstance(entries, list) else ():
        paths = entry.get("paths") if isinstance(entry, dict) else None
        for path in paths if isinstance(paths, list) else [paths] if paths else ():
            if path not in found:
                found.append(path)
    return found


def r_line(config: Dict, listed: Callable[[Sequence[Any]], str]) -> List[str]:
    """The r section's line: each check it turns on (top-level code, the _targets.R rule, implicit globals, side
    effects, numbered files), the read-only directories, the entry points that alone may source() files, the allowed
    artifact directories and the project requirements, each part only when set; none without the section"""
    from .config_r import r_settings
    settings = r_settings(config)
    if settings is None:
        return []
    parts = []
    if _paths(settings["top_level"]):
        parts.append(f"top-level code limited in {listed(_paths(settings['top_level']))}")
    if settings["targets_file"] is True:
        parts.append("_targets.R holds target definitions only")
    if isinstance(settings["implicit_globals"], dict) and settings["implicit_globals"].get("enabled") is True:
        parts.append("implicit globals reported")
    if _paths(settings["side_effects"]):
        parts.append(f"side effects reported in {listed(_paths(settings['side_effects']))}")
    if settings["numbered_files"]:
        parts.append(f"numbered file names reported in {listed(settings['numbered_files'])}")
    if settings["read_only"]:
        parts.append(f"read-only {listed(settings['read_only'])}")
    if settings["entry_points"]:
        parts.append(f"only {listed(settings['entry_points'])} may source() files")
    artifacts = settings["artifacts"]
    if isinstance(artifacts, dict) and artifacts.get("allowed"):
        parts.append(f"artifacts in {listed(artifacts['allowed'])}")
    if settings["require"].get("renv_lock"):
        parts.append("a renv.lock at the root")
    if settings["require"].get("gitignored"):
        parts.append(f".gitignore ignores {listed(settings['require']['gitignored'])}")
    return [f"R structure (r section): {'; '.join(parts)}."] if parts else []
