"""IT-2, part E: the listed exceptions of tests/test_is_it_there_one_function.py are each run, not only read. The row
one-answer of the state grid records, per cell and way, which functions of the package it starts
(conformance.state_reached); a listed site counts as "reached while a cell is in the state" when one cell reaches its
function in each of the three ways a directory cannot be told, so that the cell's assertion holds what the entry point
answers then (not proved: the cell's directory is not shown to be on the site's own path; queue row IT-3). A listed
site not reached is named in conformance.state_sites_not_run (the work left): a new listed site must be reached."""
import sys
from pathlib import Path

import pytest

from conformance import state_reached, state_ways
from conformance.state_sites_not_run import NOT_YET_RUN, PLATFORM_DEPENDENT, platform_excused
from test_is_it_there_one_function import ALLOWED

pytestmark = [pytest.mark.skipif(sys.platform == "win32", reason="symbolic links and modes (POSIX)"),
              pytest.mark.skipif(not state_reached.available(), reason="sys.monitoring (Python 3.12 on) records the run")]


_BASE = []  # the directory the row ran in


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    state_reached.REACHED.clear()
    base = Path(tmp_path_factory.mktemp("sites"))
    state_ways.run_one_answer(base, "rules")
    _BASE[:] = [base]
    return state_reached.run_in_the_three_ways(state_ways.WAYS)


def test_every_listed_site_is_reached_in_the_three_ways_or_named_as_not_yet_reached(run):
    """A site whose reaching depends on the platform (PLATFORM_DEPENDENT) is owed only where its condition holds:
    the expectation does not depend on the platform the test runs on, and each excused site says why"""
    excused = platform_excused(_BASE[0])
    for site, why in sorted(excused.items()):
        print(f"not owed here: {site}: {why}")
    assert sorted(site for site in ALLOWED if site[0] not in run and site not in NOT_YET_RUN
                  and site not in excused) == []


def test_the_row_reaches_most_of_the_listed_sites(run):
    """The row reaches the sites it was built for: the readers of the command line, the tools and the API"""
    assert len([site for site in ALLOWED if site[0] in run]) >= 115


def test_no_name_of_the_not_yet_reached_list_is_stale():
    assert sorted(NOT_YET_RUN - set(ALLOWED)) == []


def test_a_platform_dependent_site_is_owed_only_where_its_condition_holds(tmp_path):
    """Round 3 (the gate's linux3.15): utils._canonical_case runs only on a case-insensitive file system (macOS,
    Windows); on a case-sensitive one (Linux) it is not owed. Every entry names a listed site that is not in
    NOT_YET_RUN, and a condition that is asked of the directory the row runs in"""
    assert set(PLATFORM_DEPENDENT) <= set(ALLOWED) and not set(PLATFORM_DEPENDENT) & NOT_YET_RUN
    assert all(why.strip() for _, why in PLATFORM_DEPENDENT.values())
    site = ("utils._canonical_case", "os.listdir", 1)
    holds, _ = PLATFORM_DEPENDENT[site]
    assert (site in platform_excused(tmp_path)) == (not holds(tmp_path))
