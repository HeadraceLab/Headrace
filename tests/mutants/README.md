# Mutants and plants of the systemic guards (guard 1, the state grid; guard 2, announced changes)

One patch per behaviour, in the form of `current/structure/scripts/mutate.py` (guard 6):
`mutate.py <worktree> tests/mutants`. `plant-<instance>.patch` puts back a defect of classes A, B and C of the plan's
section 1 (the review's plants and the others the grid can express); the grid's acceptance is that `mutate.py` kills
every plant by a failing cell whose message names its assertion (`assertion N (...)`), never by an expected failure.
`0N-*.patch` are the first mutants of the grid and of guard 2's matcher.
`plant-tail5-*.patch` put back the defects the three further rows hold (tests/test_state_grid_rows.py: the current
directory removed, a link to a file of the project, `.headrace` that cannot be searched); each is killed by a cell of its
row, whose message names the row. `plant-SC-T3.patch` is the plant assertion 6 alone kills: with it in place the only
failing cell of the grid is `claims|enforcement-off+opinion|directory`.
`plant-r1-*`, `plant-r3-*` and `plant-r4-*` are the second look's r-1 (a rule at threshold 0 read as wrong, so the
state is off at every entry point: killed by the `no pass` cells of assertion 4 since threshold-0 closes the gate), r-3
(FU M in the text listing) and r-4 (RU L1, `report` counting one file more). The second look's r-2 (C1 of the first
review, `outside_the_rules` dropped in `joined_results`) is not here: it is equivalent since main 7f776852, whose
`check_file` applies the outside-scope pass itself (`check .` byte-identical with and without it), as `plant-SE-H1` was.
