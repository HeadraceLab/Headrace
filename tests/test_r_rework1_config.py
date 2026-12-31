"""Rework R1 of the normalized r section (config_r.py; review round 1 of the R milestone, F13 and F32 (1), Q items
whose code lies in config_r): written first and seen failing on 05e22083.

Each docstring names the review item and the mutant the test catches.
"""


def _normalized(section):
    from headrace.config_normalize import _ConfigNormalize
    warnings = []
    return _ConfigNormalize._normalize_r(section, warnings.append), warnings


def test_a_single_string_is_a_list_of_one_wherever_a_list_of_globs_or_names_is_expected():
    """Review F13 / F32 (1): CONFIG.md section 14, "a single string where a list of globs is expected is a list of
    one". Mutant: artifacts.allowed, artifacts.suffixes, require.gitignored, implicit_globals.nse_functions or
    side_effects[].calls read with single=False, so a string turns the key off"""
    section = {"artifacts": {"allowed": "data/**", "suffixes": ".rds"}, "require": {"gitignored": "output/"},
               "implicit_globals": {"enabled": True, "nse_functions": "my_verb"},
               "side_effects": [{"paths": "R/**", "calls": "log_event"}]}
    normalized, warnings = _normalized(section)
    assert warnings == []
    assert normalized["artifacts"] == {"allowed": ["data/**"], "suffixes": [".rds"]}
    assert normalized["require"]["gitignored"] == ["output/"]
    assert normalized["implicit_globals"]["nse_functions"] == ["my_verb"]
    assert normalized["side_effects"][0]["calls"] == ["log_event"]
