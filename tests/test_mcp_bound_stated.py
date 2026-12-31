"""The MCP bound is stated in the answer, never left to be inferred from a short list (the designer's condition on his
answer 10 (c), second_round_2 of 2026-12-20, and his word on item 6 of 2026-12-21: "Twenty records and twenty
directories, with the count always given and the rest said to be left out"; findings k3road-1 and k3road-15).

check_project states the bound of the directories a file switched off as skips_omitted states it for the records,
and the sentence of a bound names only a way that can give the rest: for content handed in, not read from disk
(check_new_code, pre_flight_check, enforcement_check, a blocked safe_write, check_naming), it names no command. One
function makes every such sentence (core_result_json.bound_words)."""
from types import SimpleNamespace

import pytest

from headrace.budgets import over_budget_words
from headrace.result_notes import Cut

CARGO = '[package]\nname = "a"\nversion = "0.1.0"\n'
_TREE = "::".join(f"segment_{i:03d}" for i in range(18)) + "::{" + ", ".join(f"leaf{i}" for i in range(150)) + "}"
ON_DISK = "check --format json and --format sarif give every one"


def _tree(root, files):
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def _tool(name):
    from headrace.tools import get_all_tools
    return next(tool for tool in get_all_tools() if tool.get_name() == name)


def _words(listed, count, unit, way):
    from headrace.core_result_json import SKIPS_SHOWN
    left = count - SKIPS_SHOWN
    sentence = f"{listed} lists the first {SKIPS_SHOWN} of {count} {unit} and leaves out the other {left}"
    return f"{sentence}; {way}" if way else sentence


def _many_records(tmp_path, count):
    files = {"Cargo.toml": CARGO, "src/lib.rs": "pub fn f() {}\n"}
    files.update({f"src/m{index:02d}.rs": f"pub fn f{index}() {{}}\n\nuse {_TREE};\n" for index in range(count)})
    return _tree(tmp_path / "many", files)


@pytest.mark.parametrize("detail", ["full", "summary"])
def test_check_project_states_the_bound_of_the_directories(tmp_path, detail):
    from headrace import Headrace
    from headrace.core_result_json import SKIPS_SHOWN
    count = SKIPS_SHOWN + 2
    files = {"pyproject.toml": "", "src/ok.py": "x = 1\n"}
    files.update({f"b{index:02d}/CMakeCache.txt": "" for index in range(count)})
    answer = _tool("check_project").execute_tool(Headrace(str(_tree(tmp_path / "dirs", files))), {"detail": detail})
    assert len(answer["directories_not_entered"]) == SKIPS_SHOWN and answer["directories_not_entered_count"] == count
    assert answer.get("directories_not_entered_omitted") == _words("directories_not_entered", count, "directories",
                                                                   ON_DISK)
    keys = list(answer)
    at = keys.index("directories_not_entered")
    assert keys[at:at + 3] == ["directories_not_entered", "directories_not_entered_count",
                               "directories_not_entered_omitted"]


def test_check_project_says_no_bound_when_every_directory_is_listed(tmp_path):
    from headrace import Headrace
    files = {"pyproject.toml": "", "src/ok.py": "x = 1\n", "b/CMakeCache.txt": ""}
    answer = _tool("check_project").execute_tool(Headrace(str(_tree(tmp_path / "one", files))), {"detail": "full"})
    assert answer["directories_not_entered_count"] == 1 and "directories_not_entered_omitted" not in answer


def test_a_file_on_disk_names_the_command_that_gives_the_rest(tmp_path):
    from headrace import Headrace
    from headrace.core_result_json import SKIPS_SHOWN
    count = SKIPS_SHOWN + 3
    root = _many_records(tmp_path, count)
    answer = _tool("check_file").execute_tool(Headrace(str(root), language="rust"), {"file_path": "src/lib.rs"})
    assert answer["skips_count"] == count
    assert answer["skips_omitted"] == _words("skips", count, "records", ON_DISK)


@pytest.mark.parametrize("name, arguments", [
    ("check_new_code", {"file_path": "src/lib.rs", "code": "pub fn f() {}\n"}),
    ("pre_flight_check", {"file_path": "src/lib.rs", "code": "pub fn f() {}\n"}),
    ("enforcement_check", {"file_path": "src/lib.rs", "content": "pub fn f() {}\n"}),
])
def test_content_handed_in_names_no_command(tmp_path, name, arguments):
    from headrace import Headrace
    from headrace.core_result_json import SKIPS_SHOWN
    count = SKIPS_SHOWN + 3
    root = _many_records(tmp_path, count)
    answer = _tool(name).execute_tool(Headrace(str(root), language="rust"), arguments)
    assert answer["skips_count"] == count
    assert answer["skips_omitted"] == _words("skips", count, "records", None)
    assert "check --format" not in answer["skips_omitted"]


def _cuts(count):
    return [Cut(cause="budget", rule="rust use trees", words=over_budget_words("rust use trees", at=index + 1),
                consequence="it records no import", checks=("dependency",), file=f"src/m{index}.rs", at=index + 1,
                limit=20000) for index in range(count)]


@pytest.mark.parametrize("action, way", [("blocked", None), ("written", ON_DISK)])
def test_a_write_states_its_bound_by_whether_the_content_is_on_disk(action, way):
    """A blocked write's content was never written: no command gives its records; a written file's check can be run"""
    from headrace.core_result_json import SKIPS_SHOWN, answer, bounded_skips
    count = SKIPS_SHOWN + 4
    cuts = _cuts(count)
    given = answer("mcp.safe_write", SimpleNamespace(skipped_checks=[cut.note() for cut in cuts], skips=cuts,
                                                     action=action))
    assert given["skips_omitted"] == _words("skips", count, "records", way)
    check = bounded_skips({"passed": action == "written", "skips": cuts}, on_disk=action == "written")
    assert check["skips_omitted"] == _words("skips", count, "records", way)


def test_the_layouts_of_content_handed_in_state_the_bound_without_a_command():
    from headrace.core_result_layouts import LAYOUTS
    for name in ("mcp.check_new_code", "mcp.pre_flight_check", "mcp.enforcement_check", "mcp.check_naming"):
        assert "skips_omitted@handed" in LAYOUTS[name], name
    for name in ("mcp.check_file", "mcp.check_project", "mcp.check_project.summary"):
        assert "skips_omitted@bounded" in LAYOUTS[name], name
    for name in ("mcp.check_project", "mcp.check_project.summary"):
        assert "directories_not_entered_omitted@bounded" in LAYOUTS[name], name


def test_one_function_makes_every_sentence_of_a_bound():
    """No other module of the product words a bound: the sentence 'lists the first {...' is written in one place"""
    from pathlib import Path
    import headrace
    root = Path(headrace.__file__).parent
    found = sorted(str(path.relative_to(root)) for path in root.rglob("*.py")
                   if "lists the first {" in path.read_text(encoding="utf-8"))
    assert found == ["core_result_json.py"]
