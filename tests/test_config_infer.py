"""The helpers of the layer inference from directory names, which config_infer's infer_layers calls"""
import headrace.config_infer as layers
from headrace.config_infer import _ConfigInfer


def test_most_specific_layers_drops_a_pattern_holding_another_layer_and_keeps_nested_ones_of_one_layer():
    found = {"presentation": ["src/Web/**", "src/Views/**", "src/Views/Admin/Views/**"],
             "services": ["src/Web/Services/**"]}
    assert layers._most_specific_layers(found, {}) == {
        "presentation": ["src/Views/**", "src/Views/Admin/Views/**"], "services": ["src/Web/Services/**"]}


def test_most_specific_layers_adds_the_mirrored_patterns_of_a_layer_kept_only():
    found = {"presentation": ["src/views/**"]}
    mirrored = {"presentation": ["include/**/views/**"], "models": ["include/**/models/**"]}
    assert layers._most_specific_layers(found, mirrored) == {"presentation": ["src/views/**", "include/**/views/**"]}


def test_layer_entries_are_written_in_the_order_of_the_table_with_the_forbidden_layers_found():
    found = {"models": ["m/**"], "presentation": ["b/**", "a/**"], "repositories": ["r/**"]}
    entries = layers._layer_entries(found, _ConfigInfer.LAYER_DIR_NAMES, _ConfigInfer.LAYER_FORBIDDEN)
    assert entries == [
        {"name": "presentation", "pattern": "a/**, b/**", "forbidden_dependencies": ["repositories"]},
        {"name": "repositories", "pattern": "r/**", "forbidden_dependencies": ["presentation"]},
        {"name": "models", "pattern": "m/**", "forbidden_dependencies": []},
    ]


def test_directories_holding_counts_files_and_kept_sources_by_directory():
    with_files, with_sources = layers._directories_holding(
        ["a/b/x.py", "a/c/.keep", "d/notes.txt", "e/tests/test_y.py"], {"a/b/x.py", "e/tests/test_y.py"}, (".py",))
    assert (with_files, with_sources) == ({"a", "a/b", "d", "e", "e/tests"}, {"a", "a/b"})
