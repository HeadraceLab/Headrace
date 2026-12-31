"""The cells of guard 1's grid that fail on main, each with the exact list of what is wrong in it and where the defect
is tracked (the plan's section 5, the queue, or the stream that is repairing it). A cell holds when its list equals
this one: the moment the repair lands the cell turns red until its entry here is removed, and a second defect in the
same cell is seen.

Key: (assertion, project, entry point or "directory"); value: (where it is tracked, the exact items)."""
_H1 = ("old: main answers the same (the review of IT-2, H1; queue: IT-3): an argument of the Python API once excused as "
       "not a path is read as one; its answer in the three ways is not yet one")

EXPECTED = {
    ('one-answer', 'rules', 'reach:api:Headrace.normalize_path|file_path|Headrace.normalize_path|@pkg'): (_H1, (
        'row one-answer (one state, one answer): with mode 0: the state of pkg is not said (exit []): \'["pkg/bad.py", null]\'',
        'row one-answer (one state, one answer): with a link that leads nowhere: the state of pkg is not said (exit []): \'["nowhere/bad.py", null]\'',
        'row one-answer (one state, one answer): with a link loop: the state of pkg is not said (exit []): \'[null, "path cannot be resolved: <root>/pkg/bad.py (...)"]\'',
    )),
    ('one-answer', 'rules', 'reach:api:Headrace.skipped_checks|file_path|Headrace.skipped_checks|@pkg'): (_H1, (
        "row one-answer (one state, one answer): with mode 0: the state of pkg is not said (exit []): '[]'",
        'row one-answer (one state, one answer): with a link that leads nowhere: the state of pkg is not said (exit []): \'["layer dependencies (...)"]\'',
        "row one-answer (one state, one answer): with a link loop: the state of pkg is not said (exit []): '[]'",
    )),
    ('one-answer', 'rules', 'reach:api:ProjectScanner.parse_path|rel_path|ProjectScanner.parse_path|@pkg'): (_H1, (
        "row one-answer (one state, one answer): with mode 0: the state of pkg is not said (exit []): '0'",
        "row one-answer (one state, one answer): with a link that leads nowhere: the state of pkg is not said (exit []): 'null'",
        "row one-answer (one state, one answer): with a link loop: the state of pkg is not said (exit []): '0'",
    )),
    ('one-answer', 'rules', 'reach:api:ProjectScanner.scan_files|rel_paths|ProjectScanner.scan_files|@pkg'): (_H1, (
        'row one-answer (one state, one answer): with mode 0: the state of pkg is not said (exit []): \'["pkg/bad.py"]\'',
        "row one-answer (one state, one answer): with a link that leads nowhere: the state of pkg is not said (exit []): '[]'",
        'row one-answer (one state, one answer): with a link loop: the state of pkg is not said (exit []): \'["pkg/bad.py"]\'',
    )),
    ('one-answer', 'rules', 'reach:api:ProjectScanner.get_function_body|file_path|ProjectScanner.get_function_body|@pkg'): (_H1, (
        "row one-answer (one state, one answer): with mode 0: the state of pkg is not said (exit []): ''",
        "row one-answer (one state, one answer): with a link that leads nowhere: the state of pkg is not said (exit []): ''",
        "row one-answer (one state, one answer): with a link loop: the state of pkg is not said (exit []): ''",
    )),
    ('one-answer', 'rules', 'reach:api:benchmark_guard|test_files|benchmark_guard|@pkg'): (_H1, (
        'row one-answer (one state, one answer): raised with a link that leads nowhere False, with mode 0 True',
        'row one-answer (one state, one answer): raised with a link loop False, with mode 0 True',
        'row one-answer (one state, one answer): with mode 0: the state of pkg is not said (exit []): "PermissionError: [Errno 13] Permission denied: \'<root>/pkg/bad.py\'"',
        "row one-answer (one state, one answer): with a link that leads nowhere: the state of pkg is not said (exit []): 'true'",
        "row one-answer (one state, one answer): with a link loop: the state of pkg is not said (exit []): 'true'",
    )),
    ('one-answer', 'rules', 'reach:api:Headrace.auto_check|file_path|Headrace.auto_check|@pkg'): (_H1, (
        "row one-answer (judged and written by the resolved path (the designer's text on safe_write: 'a name not yet there; links resolved'; the lead's ruling (b))): through a link that leads nowhere refused, not judged by the resolved path",
    )),
}
