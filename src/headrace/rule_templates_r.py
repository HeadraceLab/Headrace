"""
The R structure templates (design section 10): the rules the framework templates r_package, r_targets and r_pipeline
write over the inferred ones (rule_ui.RuleUI.TEMPLATES; headrace init --template, generate_rules(template=)): layers,
the r section and the dangerous calls of a chosen project structure. None names a naming style, so the naming init
infers is kept (design H1). Plain data, and the directories a template names (missing_template_directories).
"""

_R_ARTIFACTS = ["data/**", "data-raw/**", "inst/**", "man/**", "vignettes/**", "pkgdown/**", "docs/**", "tests/**"]
R_TEMPLATE_CONFIGS = (
    (
        "r_package",
        "R package - definitions only under R/, which depends on no other layer; artifacts in the package directories",
        {
            "layers": [
                {"name": "core", "pattern": "R/**", "forbidden_dependencies": ["tests", "build", "docs"]},
                {"name": "tests", "pattern": "tests/**"},
                {"name": "build", "pattern": "data-raw/**"},
                {"name": "docs", "pattern": ["vignettes/**", "inst/**"]},
            ],
            "forbidden_patterns": {"dangerous_calls": True},
            "r": {
                "top_level": [{"paths": ["R/**"], "max_ratio": 0.0}],
                "side_effects": [{"paths": ["R/**"], "scope": "top_level"}],
                "artifacts": {"allowed": _R_ARTIFACTS},
                "numbered_files": ["R/**"],
            },
        },
    ),
    (
        "r_targets",
        "targets pipeline - functions under R/, target definitions in _targets.R, a renv.lock",
        {
            "layers": [
                {"name": "functions", "pattern": "R/**", "forbidden_dependencies": ["pipeline"]},
                {"name": "pipeline", "pattern": "_targets.R"},
            ],
            "forbidden_patterns": {"dangerous_calls": True},
            "r": {
                "top_level": [{"paths": ["R/**"], "max_ratio": 0.0}],
                "targets_file": True,
                "implicit_globals": {"enabled": True},
                "side_effects": [{"paths": ["R/**"], "scope": "anywhere"}],
                "file_targets": True,
                "read_only": ["data/**"],
                "artifacts": {"allowed": ["data/**", "output/**"]},
                "numbered_files": ["R/**"],
                "entry_points": ["_targets.R"],
                "require": {"renv_lock": True},
            },
        },
    ),
    (
        "r_pipeline",
        "script pipeline - functions under R/, steps under scripts/, one entry point run.R, a renv.lock",
        {
            "layers": [
                {"name": "functions", "pattern": "R/**", "forbidden_dependencies": ["steps", "entry"]},
                {"name": "steps", "pattern": "scripts/**", "forbidden_dependencies": ["entry"]},
                {"name": "entry", "pattern": "run.R"},
            ],
            "forbidden_patterns": {"dangerous_calls": True},
            "r": {
                "top_level": [{"paths": ["R/**"], "max_ratio": 0.0},
                              {"paths": ["scripts/**"], "max_ratio": 0.9, "min_statements": 30}],
                "implicit_globals": {"enabled": True},
                "side_effects": [{"paths": ["R/**"], "scope": "anywhere"}],
                "read_only": ["data/**"],
                "artifacts": {"allowed": ["data/**", "output/**"]},
                "numbered_files": ["R/**"],
                "entry_points": ["run.R"],
                "require": {"renv_lock": True, "gitignored": ["output/"]},
            },
        },
    ),
)


# The keys of the r section whose globs name the structure of the project (read_only, artifacts.allowed and
# require.gitignored name places that may be absent, and the entry points are files, checked by the project findings)
_STRUCTURE_KEYS = ("top_level", "side_effects", "numbered_files")


def _directory_of(glob) -> str:
    """The directory a glob names: its components before the first one with a wildcard ('' for a bare file name)"""
    parts = str(glob).strip("/").split("/")
    if len(parts) == 1:
        return ""
    kept = []
    for part in parts:
        if any(char in part for char in "*?["):
            break
        kept.append(part)
    return "/".join(kept)


def template_directories(config: dict) -> list:
    """The directories a template's rules name, in order of first mention: its layer patterns and the globs of the
    r section's structure keys"""
    globs = []
    for layer in config.get("layers") or ():
        pattern = layer.get("pattern")
        globs += pattern if isinstance(pattern, list) else [pattern]
    for key in _STRUCTURE_KEYS:
        for entry in (config.get("r") or {}).get(key) or ():
            paths = entry.get("paths") if isinstance(entry, dict) else entry
            globs += paths if isinstance(paths, list) else [paths]
    return list(dict.fromkeys(directory for directory in map(_directory_of, globs) if directory))


def missing_template_directories(root, config: dict) -> list:
    """The directories (with a trailing /) that a template's rules (its config) name and root lacks; one whose presence
    cannot be told is not among them (untold_template_directories)"""
    import os
    untold = {directory for directory, _ in untold_template_directories(root, config)}
    return [f"{directory}/" for directory in template_directories(config)
            if f"{directory}/" not in untold and not os.path.isdir(os.path.join(os.fspath(root), directory))]


def untold_template_directories(root, config: dict) -> list:
    """(directory with a trailing /, the reason) for each directory a template's rules name whose presence cannot be
    told (unsearchable.presence: a directory on its way cannot be searched)"""
    import os
    from .unsearchable import CANNOT_TELL, presence
    told = [(directory, presence(os.path.join(os.fspath(root), directory), root))
            for directory in template_directories(config)]
    return [(f"{directory}/", answer.reason) for directory, answer in told if answer.answer == CANNOT_TELL]
