"""CONFIG.md names the known limits of names spelt in two ways, by git, the volume, the rules file or the person who types them
(ledger rows N-328, N-329, N-335, N-336 and N-369; the designer's letter of 2026-12-25: "keep the three rows visible as standing HIGH
limits until the repair lands"), as a table of measured cases: tests/_names_spelt_in_two_ways.py."""
import sys
from pathlib import Path

import pytest

import _names_spelt_in_two_ways as names

CONFIG = (Path(__file__).resolve().parents[1] / "CONFIG.md").read_text(encoding="utf-8")
TITLE = "### Names spelt in two ways, a known limit"


def test_the_table_is_the_one_written_from_the_cases():
    start = CONFIG.index(f"\n{TITLE}\n")
    assert start > CONFIG.index("\n## 16. Dependency cycles")
    part = CONFIG[start:CONFIG.index("\n## ", start)]
    assert "\n".join(line for line in part.split("\n") if line.startswith("|")) == names.table()


def test_no_two_rows_say_one_thing_of_a_command_and_answer_apart():
    said = {}
    for item in names.CASES:
        for command, answer in item.answers.items():
            assert said.setdefault((*names.facts(item), command), answer) == answer, (item.name, command)


@pytest.mark.parametrize("item", names.CASES, ids=[item.name for item in names.CASES])
def test_a_case_that_goes_wrong_has_one_beside_it_that_goes_right(item):
    """A fault that a command misses is found by another command in the same project, or by the same command where the names
    are spelt alike; a change without a fault passes there"""
    twins = [other.answers for other in names.twin(item)]
    if item.finding is names.NO_FAULT:
        assert item.stored[0] == item.stored[1] or any(set(given.values()) == {"pass"} for given in twins)
        return
    found = any(answer.startswith("found") for answer in item.answers.values())
    missed = [command for command, answer in item.answers.items() if not answer.startswith("found")]
    assert found or any(all(given.get(command, "").startswith("found") for command in missed) for given in twins)


@pytest.mark.parametrize("section", ["## 2. ", "## 10. ", "## 17. "])
def test_the_sections_whose_globs_are_compared_as_text_lead_to_the_table(section):
    start = CONFIG.index("\n" + section)
    assert f'"{TITLE[4:]}"' in CONFIG[start:CONFIG.index("\n## ", start + 1)]


@pytest.mark.skipif(sys.platform != "darwin", reason="measured on macOS, whose volumes ignore letter case by default")
@pytest.mark.parametrize("item", names.CASES, ids=[item.name for item in names.CASES])
def test_each_command_answers_as_its_row_says(tmp_path, item):
    (tmp_path / "folds").touch()
    if not (tmp_path / "FOLDS").exists():
        pytest.skip("this volume tells letter case apart")
    found = names.answers(item, tmp_path.resolve())
    assert {command: names.outcome(item, *answer) for command, answer in zip(item.answers, found)} == item.answers
