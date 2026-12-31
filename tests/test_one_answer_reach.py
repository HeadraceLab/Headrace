"""IT-2 of the queue: the row one-answer of the state grid holds every entry point of the program and every argument
that names a path, the list made from the program's own tables (conformance.state_reach_inventory), so that a new
command, action, tool, API method, argument or variable cannot be left out: each is held by a case of
conformance.state_reach (or a cell of the row that puts `.headrace` in the three ways), or named with its reason."""
from conformance import state_reach, state_ways
from conformance.state_reach_inventory import NOT_PATHS, WITHOUT_CASE, inventory

# The cells of the row before IT-2 (`.headrace` in the three ways), by the entry point of the inventory they hold
_OLD = {"command:sync status": "cli:sync status", "command:sync import": "cli:sync import",
        "command:sync export": "cli:sync export", "command:hooks status": "cli:hooks status",
        "command:visualize": "cli:visualize", "command:visualize graph-json": "cli:visualize", "command:init": "cli:init",
        "command:benchmark": "cli:benchmark", "command:rules check": "cli:rules check",
        "command:rules check --families": "cli:rules check", "command:trend": "cli:trend",
        "command:baseline": "cli:baseline", "server start": "server:start", "instructions": "server:instructions"}


def _held_entries():
    held = {case.entry for case in state_reach.CASES + state_reach.WALK}
    for cell in state_ways.ways_entries():
        if cell in _OLD:
            held.add(_OLD[cell])
        elif cell.startswith(("file:cli.", "directory:cli.")):
            name = cell.split(":", 1)[1]
            held.add("cli:pre-commit" if name.startswith("cli.pre-commit") else f"cli:{name.split('.')[1]}")
        elif cell.startswith(("tool:", "write:")):
            held.add("tool:" + cell.split(":", 1)[1])
    return held


def test_every_entry_point_of_the_program_is_held_by_a_cell():
    held = _held_entries()
    owed = [entry for entry in inventory() if entry not in held and entry not in WITHOUT_CASE
            and not all((entry, argument) in NOT_PATHS for argument in inventory()[entry] or ("-",))]
    assert owed == [], "give each a case in conformance.state_reach, or name it in WITHOUT_CASE with its reason"


def test_every_argument_that_names_a_path_is_put_in_the_three_ways():
    held = {(case.entry, case.argument) for case in state_reach.CASES + state_reach.WALK} | \
        {(f"tool:{name}", "file_path") for name in state_ways.WRITES}  # the row's write: cells (pkg/new_value.py)
    owed = [(entry, argument) for entry, arguments in inventory().items() for argument in arguments
            if (entry, argument) not in held and (entry, argument) not in NOT_PATHS]
    assert owed == [], "give each a case in conformance.state_reach, or name it in NOT_PATHS with its reason"


def test_no_case_or_reason_names_what_the_program_does_not_have():
    found = inventory()
    stale = [(entry, argument) for entry, argument in set(NOT_PATHS) | {(case.entry, case.argument) for case in
                                                                     state_reach.CASES + state_reach.WALK}
             if entry not in found or (argument and argument not in found[entry])]
    assert stale + [entry for entry in WITHOUT_CASE if entry not in found] == []


def test_every_reason_is_said_and_every_case_is_one_cell():
    cells = [case.cell for case in state_reach.CASES]
    assert all(reason.strip() for reason in list(NOT_PATHS.values()) + list(WITHOUT_CASE.values()))
    assert len(cells) == len(set(cells)) and not set(cells) & set(state_ways.WALKS)


def test_every_write_cell_carries_one_of_the_two_rules_and_every_writing_tool_has_one():
    """The lead's ruling on IT-2: Headrace's own writers do not write through a link that leads nowhere; an agent's write
    of the project's files is judged and written by the resolved path. Every write cell names one of the two, and
    every tool of the tool table that writes a file (mcp_closed_writes.WRITTEN_PATHS) has a write cell"""
    from headrace.mcp_closed_writes import WRITTEN_PATHS
    writes = [case for case in state_reach.CASES if case.kind in state_reach.WRITE_REASONS]
    assert {case.kind for case in writes} == set(state_reach.WRITE_REASONS)
    assert state_ways.RESOLVED_WRITES == state_reach.WRITE_REASONS[state_reach.RESOLVED]  # the write: cells' rule
    held = {case.entry[5:] for case in writes if case.entry.startswith("tool:")} | set(state_ways.WRITES)
    assert sorted(set(WRITTEN_PATHS) - held) == []


def test_each_reason_says_whether_it_was_run_or_only_read():
    """106 arguments were excused as naming no path before round 2 of IT-2; the review ran 33 of them in the five ways:
    9 are read as paths and are cells of the row now (state_reach.NAMED), so 97 were left: 22 run and true, 2 run and
    untrue but harmless (RUN_UNTRUE, L8), 73 marked "reason not yet run" (queue IT-3). L3 (round 2) adds 5 the wider
    inventory finds (two numbers of the command line, three names of the API): NOT_PATHS held 102, 78 not yet run.
    The totals are printed for the reader of the run, not pinned (the designer's answer of 2026-12-05: every stream
    that adds such an argument moved them); that every argument is classed is held by the two tests above"""
    from conformance.state_reach_inventory import NOT_YET_RUN, RUN, RUN_UNTRUE, reason_mark
    assert RUN <= set(NOT_PATHS) and set(RUN_UNTRUE) <= set(NOT_PATHS) and not RUN & set(RUN_UNTRUE)
    marks = [reason_mark(key) for key in NOT_PATHS]
    counts = (marks.count("run"), len(RUN_UNTRUE), marks.count(NOT_YET_RUN))
    print(f"NOT_PATHS: {len(NOT_PATHS)} reasons: {counts[0]} run and true, {counts[1]} run and untrue, "
          f"{counts[2]} not yet run; {len(state_reach.NAMED)} once excused are cells")


def test_a_new_path_argument_with_a_type_or_named_target_or_where_is_owed(monkeypatch):
    """L3 of the review: the inventory missed a command-line argument declared with a `type=` and an API parameter
    named `target` or `where`; one of each, added to a scratch copy of the tables, is owed a case"""
    import headrace
    from headrace import cli
    from conformance import state_reach_inventory as tables
    made = cli.create_parser

    def parser():
        made_parser = made()
        commands = next(action for action in made_parser._actions if action.__class__.__name__ == "_SubParsersAction")
        commands.choices["report"].add_argument("--export-dir", type=str)
        commands.choices["report"].add_argument("--dirs", nargs="+", type=str)
        return made_parser

    class Exporter:
        def export_to(self, target):
            return target

        def look_at(self, where):
            return where

    monkeypatch.setattr(cli, "create_parser", parser)
    monkeypatch.setattr(headrace, "Exporter", Exporter, raising=False)
    monkeypatch.setattr(headrace, "__all__", [*headrace.__all__, "Exporter"])
    found = {**tables.cli_inventory(), **tables.api_inventory()}
    owed = {(entry, argument) for entry, arguments in found.items() for argument in arguments
            if (entry, argument) not in NOT_PATHS} - {(case.entry, case.argument) for case in state_reach.CASES}
    assert {("cli:report", "export_dir"), ("cli:report", "dirs"), ("api:Exporter.export_to", "target"),
            ("api:Exporter.look_at", "where")} <= owed
