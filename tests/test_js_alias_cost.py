"""The cost of the alias model (the review of 2026-11-26, M1): each configuration file of a chain is read and merged
once however many entries of extends name it, so the work grows with the entries and the files, not with
width^depth; and the signature takes the files the last model build named rather than building the model again.
Timings in the house's ratio form (tests/_timing.py; AZL-41: a ratio, not an absolute bound)."""
import pytest

from headrace import js_aliases
from headrace.js_aliases import js_alias_model, js_alias_signature

from _timing import in_turn
from _js_workspace_projects import write_files


def _fan(root, width: int, depth: int):
    """t0.json ... t<depth>.json, each extending the next width times over; tsconfig.json extends t0; the last
    declares baseUrl"""
    files = {"tsconfig.json": {"extends": "./t0.json"}, "src/a.ts": "x;\n",
             f"t{depth}.json": {"compilerOptions": {"baseUrl": "."}}}
    for number in range(depth):
        files[f"t{number}.json"] = {"extends": [f"./t{number + 1}.json"] * width}
    return write_files(root, files)


@pytest.mark.parametrize("width, depth", [(3, 8), (3, 14)])
def test_each_file_of_a_chain_is_read_once_however_many_entries_name_it(tmp_path, monkeypatch, width, depth):
    """A chain shorter than the limit (3, 8) and one at it (3, 14)"""
    root = _fan(tmp_path, width, depth)
    reads = []
    original = js_aliases._Reader.data
    monkeypatch.setattr(js_aliases._Reader, "data",
                        lambda self, rel, lenient=True: reads.append(rel) or original(self, rel, lenient))
    model = js_alias_model(root, ["src/a.ts"])
    assert model["configurations"][""]["base_url"] == ""
    assert sorted(reads) == sorted(["tsconfig.json"] + [f"t{number}.json" for number in range(depth + 1)])


def test_the_signature_does_not_build_the_model_again(tmp_path, monkeypatch):
    root = _fan(tmp_path, 2, 3)
    js_alias_model(root, ["src/a.ts"])
    calls = []
    original = js_aliases._read_model
    monkeypatch.setattr(js_aliases, "_read_model", lambda *args, **kwargs: calls.append(1) or original(*args, **kwargs))
    signed = [item[0] for item in js_alias_signature(root, ["src/a.ts"])]
    assert calls == [] and signed == ["t0.json", "t1.json", "t2.json", "t3.json", "tsconfig.json"]
    write_files(root, {"tsconfig.json": {"extends": "./t1.json"}})  # a configuration on the way up changed
    js_alias_signature(root, ["src/a.ts"])
    assert calls == [1]


def test_four_times_the_entries_of_extends_cost_at_most_eight_times_the_time(tmp_path):
    small, large = _fan(tmp_path / "small", 250, 3), _fan(tmp_path / "large", 1000, 3)
    small_time, large_time = in_turn(lambda: js_alias_model(small, ["src/a.ts"]),
                                     lambda: js_alias_model(large, ["src/a.ts"]))
    assert large_time < 8 * max(small_time, 0.1)


def test_a_wide_and_deep_chain_costs_as_a_short_one_by_its_files(tmp_path):
    """width 3, depth 14 (4,782,969 paths through the chain) against width 3, depth 3"""
    small, large = _fan(tmp_path / "small", 3, 3), _fan(tmp_path / "large", 3, 14)
    small_time, large_time = in_turn(lambda: js_alias_model(small, ["src/a.ts"]),
                                     lambda: js_alias_model(large, ["src/a.ts"]))
    assert large_time < 8 * max(small_time, 0.1)
