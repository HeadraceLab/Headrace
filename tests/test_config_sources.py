"""headrace.config_sources, the one source of a key's value, and the rows of the tables that name rule_id and rule_source
(design-finding-source section 1, "Rows"): the result table's two rows, the findings table's column, the key table's
provenance column and the sixth table's two columns of the mandatory set."""
from headrace.config_keys import ROWS, row
from headrace.config_sources import key_source, rule_id, rule_pair, rule_path, rule_tail
from headrace.core_findings import KINDS
from headrace.core_person_outputs import CELLS, MANDATORY, NOT_SHOWN
from headrace.core_person_outputs import ROWS as OUTPUTS
from headrace.core_result_fields import BY_PATH, PARTIAL_RETURNS, VIOLATION_KEYS

SHARED = ".headrace/rules.yaml"


def test_a_rule_id_is_written_from_the_checkers_statement_and_never_read_back():
    assert (rule_id("naming.functions", ()), rule_path("naming.functions")) == ("naming.functions", "naming.functions")
    assert rule_id("layers[].forbidden_dependencies[]", ("views", "repositories")) == \
        "layers[views].forbidden_dependencies[repositories]"
    assert rule_path("layers[].forbidden_dependencies[]") == "layers[].forbidden_dependencies"
    assert rule_id("forbidden_patterns.custom[]", ("no-print[debug]",)) == "forbidden_patterns.custom[no-print[debug]]"
    assert rule_path("forbidden_packages[]") == "forbidden_packages"


def test_key_source_reads_the_sources_of_a_per_language_key_and_the_shared_file_for_a_shared_key():
    sources = {"naming.functions": ".headrace/rules.yaml: languages.go"}
    assert key_source({}, "naming.functions", sources, SHARED) == ".headrace/rules.yaml: languages.go"
    assert key_source({}, "naming.classes", sources, SHARED) == "built-in defaults"
    assert key_source({"forbidden_packages": ["requests"]}, "forbidden_packages", {}, SHARED) == SHARED
    assert key_source({}, "forbidden_packages", {}, SHARED) == "built-in defaults"
    assert key_source({"dependency_cycles": {"layers": True}}, "dependency_cycles.layers", {}, SHARED) == SHARED
    assert key_source({"dependency_cycles": {}}, "dependency_cycles.layers", {}, SHARED) == "built-in defaults"


def test_key_source_names_the_layers_by_whether_the_shared_file_sets_them():
    layers = {"layers": [{"name": "views", "pattern": "v/**"}]}
    assert key_source(layers, "layers[].forbidden_dependencies", {}, SHARED) == SHARED
    assert key_source(layers, "layers[].forbidden_dependencies", {}, SHARED, defaulted=("layers",)) == \
        "built-in defaults"
    assert key_source({}, "layers[].forbidden_dependencies", {}, "built-in defaults") == "built-in defaults"


def test_the_switch_of_duplicate_bodies_follows_the_shared_switch():
    assert key_source({"duplication": {"enabled": False}}, "duplication.content.enabled", {}, SHARED) == SHARED
    assert key_source({"duplication": {"content": {"enabled": True}}}, "duplication.content.enabled", {},
                      SHARED) == SHARED
    assert key_source({"duplication": {"severity": "info"}}, "duplication.content.enabled", {},
                      SHARED) == "built-in defaults"


def test_a_custom_pattern_names_the_list_its_entry_is_in_effect_from():
    config = {"forbidden_patterns": {"custom": [{"id": "a"}, {"id": "b"}]},
              "languages": {"go": {"forbidden_patterns": {"custom": [{"id": "a"}]}}}}
    sources = {"forbidden_patterns.custom": ".headrace/rules.yaml: languages.go"}
    assert key_source(config, "forbidden_patterns.custom", sources, SHARED, family="go", entry="a") == \
        ".headrace/rules.yaml: languages.go"
    assert key_source(config, "forbidden_patterns.custom", sources, SHARED, family="go", entry="b") == SHARED


def test_the_pair_and_its_tail_are_written_once():
    class Finding:
        pass
    finding = Finding()
    assert (rule_pair(finding), rule_tail(finding)) == ("", "")
    finding.rule_id, finding.rule_source = "size.max_nesting", SHARED
    assert rule_tail(finding) == " [rule: size.max_nesting (.headrace/rules.yaml)]"


# ---------- the rows of the tables ----------

def test_the_result_table_has_the_two_keys_on_some_findings_after_the_marks():
    paths = [path for path in BY_PATH if path.startswith("violations[].")]
    assert paths[-6:] == ["violations[].baseline", "violations[].was", "violations[].rule_id",
                          "violations[].rule_source", "violations[].source",  # source: a second opinion's (answer 40)
                          "violations[].within_range"]  # a size finding within the range above its limit (design A)
    for name in ("rule_id", "rule_source"):
        field = BY_PATH[f"violations[].{name}"]
        assert (field.type, field.when, field.on_some) == ("str", "a rule of the rules makes the finding", True)
        for entry in ("mcp.check_naming", "api.check_naming"):
            assert f"violations[].{name}" in PARTIAL_RETURNS[entry]
    assert VIOLATION_KEYS[-4:-2] == ("rule_id", "rule_source")  # then source and within_range (design A)


def test_the_findings_column_and_the_key_tables_provenance_name_the_same_keys():
    column = {key[:-2] if key.endswith("[]") else key for kind in KINDS for key in kind.rule_ids}
    assert column == {key.path for key in ROWS if "violations[].rule_source" in key.provenance}
    for key in column:
        assert row(key)


def test_the_sixth_table_shows_the_rule_in_every_output_and_holds_it_mandatory():
    for path in ("violations[].rule_id", "violations[].rule_source"):
        assert MANDATORY[path] == OUTPUTS
        assert all(CELLS[path][output].kind != NOT_SHOWN for output in OUTPUTS)
