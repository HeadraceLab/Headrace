# Test coverage records

Each record below gives the line and branch coverage of the test suite over `src/headrace`, per package and in total,
and the ten modules with the lowest line coverage, measured in one lane of the test matrix at one commit. Records are
appended, never edited.

## Making a record

```bash
scripts/test-matrix.sh --coverage
```

`--coverage` runs the `py3.12` environment's suite under coverage.py (`coverage run --branch --source=src/headrace -m
pytest`; the script installs `coverage` into that environment), and every other environment as usual; after the lanes,
the tests of measured time, which the lanes leave out, run once more alone in that environment under coverage.py
(`coverage run --append`), so that the figures count them too. When that suite passes, `scripts/coverage_record.py` writes the JSON report of coverage.py into a record and appends it below; the
matrix prints the totals after its timing line (the timed tests' line). The data and the JSON report stay beside the logs
(`logs/py3.12.coverage` and `logs/py3.12.coverage.json` under the directory of the virtual environments).

The figures count the code that runs in the test process. Tests that start Headrace in a process of its own (the command
line through `python -m headrace.cli`, the MCP server, the tree-sitter worker, the parse isolation subprocess) exercise
code that this measure does not count, so the figures are a lower bound of what the suite runs.

## Records

### 2026-11-27 18:05 UTC, Headrace `c57b768b`, Python 3.12.16, coverage.py 7.17.5

| Package | Statements | Lines | Branches |
|---|---|---|---|
| `headrace` | 36505 | 96.5 % | 92.9 % |
| `headrace.checkers` | 5577 | 97.7 % | 95.9 % |
| `headrace.checkers.dangerous_calls` | 1992 | 97.8 % | 93.6 % |
| `headrace.scan_entries` | 437 | 99.8 % | 97.7 % |
| `headrace.tools` | 1262 | 98.7 % | 94.8 % |
| **total** | 45773 | 96.8 % | 93.4 % |

The 10 least covered modules:

| Module | Statements | Lines | Branches |
|---|---|---|---|
| `headrace.__main__` | 4 | 0.0 % | 0.0 % |
| `headrace.ts_visit` | 309 | 30.4 % | 15.0 % |
| `headrace.ts_extract` | 107 | 40.2 % | 17.1 % |
| `headrace.enforcement_status` | 18 | 66.7 % | 100.0 % |
| `headrace.cli_rules_schema` | 36 | 80.6 % | 50.0 % |
| `headrace.ts_worker` | 263 | 80.6 % | 76.2 % |
| `headrace.core_unclosed` | 94 | 80.9 % | 66.7 % |
| `headrace.ts_languages` | 86 | 81.4 % | 20.0 % |
| `headrace.thread_mask` | 13 | 84.6 % | 50.0 % |
| `headrace.rust_ancestor_globs` | 293 | 86.7 % | 78.8 % |

<!-- coverage_record: end of records -->
