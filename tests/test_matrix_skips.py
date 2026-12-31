"""scripts/matrix_skips.py, the two tables scripts/test-matrix.sh prints at its end (the designer's answers of
2026-12-05 (3): "the same coverage statement for a contributor's own run, so that the contributor learns which tests
ran nowhere"): the skips by reason, grouped by the lanes each occurs in, and the places skipped in every lane, read
from lanes' logs written here. The matrix's own use of it is in tests/test_matrix_statement.py."""
import importlib.util
from pathlib import Path

SKIPS = Path(__file__).resolve().parents[1] / "scripts" / "matrix_skips.py"


def _skips():
    spec = importlib.util.spec_from_file_location("matrix_skips", SKIPS)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _log(*skipped, summary=None):
    """A lane's log: its SKIPPED lines (count, place, reason) and a summary line that counts them"""
    lines = [f"SKIPPED [{count}] {place}: {reason}" for count, place, reason in skipped]
    total = sum(count for count, _, _ in skipped)
    return "\n".join(["....s", *lines, summary or f"4 passed, {total} skipped in 0.10s", ""])


EVERYWHERE = (2, "tests/test_a.py:10", "the clones are not available")
NO_EXTRA = (5, "tests/test_b.py:20", "the grammar's reading needs the tree-sitter extra")
LINUX = (1, "tests/test_c.py:30", "case-sensitive file system")


def _write(tmp_path, logs):
    pairs = []
    for name, text in logs.items():
        (tmp_path / f"{name}.log").write_text(text, encoding="utf-8")
        pairs.append((name, str(tmp_path / f"{name}.log")))
    return pairs


def test_the_skips_are_grouped_by_the_lanes_they_occur_in_and_the_places_skipped_everywhere_are_named(tmp_path):
    pairs = _write(tmp_path, {"py3.10": _log(EVERYWHERE, NO_EXTRA), "py3.12": _log(EVERYWHERE, NO_EXTRA),
                              "ts3.12": _log(EVERYWHERE), "linux3.10": _log(EVERYWHERE, NO_EXTRA, LINUX)})
    assert _skips().tables(pairs) == [
        "skips by reason (count per lane; 3 reasons; the SKIPPED lines of each lane's log):",
        "  in every lane (4): 1 reason, 2 each",
        "        2  the clones are not available",
        "  in py3.10, py3.12, linux3.10: 1 reason, 5 each",
        "        5  the grammar's reading needs the tree-sitter extra",
        "  in linux3.10: 1 reason, 1 each",
        "        1  case-sensitive file system",
        "  check: in each of these 4 lanes the reasons' counts add up to the lane's 'skipped'.",
        "tests run in no lane (skipped in every lane at the same place for the same reason; 2 by the smallest lane's "
        "count; places, not test names):",
        "        2  the clones are not available"]


def test_a_count_that_differs_between_lanes_is_said_and_a_place_skipped_in_one_lane_only_is_not_run_nowhere(tmp_path):
    other_place = (1, "tests/test_a.py:11", EVERYWHERE[2])
    pairs = _write(tmp_path, {"py3.10": _log(EVERYWHERE), "py3.11": _log(EVERYWHERE), "py3.12": _log(EVERYWHERE),
                              "py3.13": _log(EVERYWHERE), "linux3.15": _log(other_place)})
    lines = _skips().tables(pairs)
    assert lines[1:3] == ["  in every lane (5): 1 reason, 1 to 2",
                          "        2  the clones are not available [but 1 in linux3.15]"]
    assert lines[-1] == "tests run in no lane (skipped in every lane): none"  # one reason, but not one place


def test_a_place_skipped_in_every_lane_is_counted_by_the_smallest_lanes_count(tmp_path):
    # gate 19: the glob-root place skipped twice in seven lanes and once in linux3.10 and linux3.15; it ran nowhere
    # once, not twice (the line says "by the smallest lane's count")
    once = (1, *EVERYWHERE[1:])
    pairs = _write(tmp_path, {"py3.10": _log(EVERYWHERE), "py3.11": _log(EVERYWHERE), "linux3.10": _log(once)})
    lines = _skips().tables(pairs)
    assert lines[-2:] == ["tests run in no lane (skipped in every lane at the same place for the same reason; 1 by the "
                          "smallest lane's count; places, not test names):",
                          "        1  the clones are not available"]


def test_a_lane_without_a_summary_is_named_and_the_second_table_is_not_made(tmp_path):
    pairs = _write(tmp_path, {"py3.10": _log(EVERYWHERE), "py3.11": "the environment could not be set up: see x\n"})
    lines = _skips().tables(pairs)
    assert lines[1] == "  not read: py3.11 (the log ends without pytest's summary line)"
    assert lines[-1] == "tests run in no lane (skipped in every lane): not made, since not every lane was read"


def test_skips_that_the_lines_do_not_account_for_are_said(tmp_path):
    pairs = _write(tmp_path, {"py3.10": _log(EVERYWHERE, summary="4 passed, 3 skipped in 0.10s"),
                              "py3.11": _log(summary="4 passed, 1 skipped in 0.10s")})
    lines = _skips().tables(pairs)
    assert "  CHECK: py3.10: the SKIPPED lines add up to 2, its summary line says 3 skipped" in lines
    assert "  CHECK: py3.11: the SKIPPED lines add up to 0, its summary line says 1 skipped" in lines
    assert not [line for line in lines if line.startswith("  check:")]


def test_the_script_refuses_an_argument_that_names_no_lane(capsys):
    assert _skips().main(["matrix_skips.py", "py3.10"]) == 2
    assert _skips().main(["matrix_skips.py"]) == 2
