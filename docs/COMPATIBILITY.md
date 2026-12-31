# Compatibility

What a project may rely on across Headrace versions, and what may change, for each surface Headrace offers: the result of a check, the command line, the MCP tools, the Python API, the rules file, the enforcement file, the schemas, graph.json, the baseline file, the cache, the size trend history, and the documents.

## Status

Headrace 0.1.0 is the first public release, and this policy starts with it. The versions tagged before it were internal and were never published: until this release a key, an option or a measure could be renamed or changed directly, and each such change has a line in the [CHANGELOG](CHANGELOG.md).

## The rules that apply to every surface

1. **Machine-readable output is a contract, changed additively.** A new key, field, attribute, option or argument may be added in any release. A reader ignores what it does not know (the baseline file's entries are the exception, below).
2. **Nothing machine-readable is removed or renamed without a deprecation.** The release that deprecates something keeps it at its place, with the value and the meaning it had, and its CHANGELOG lists it under "Deprecated" with its replacement (or says that it has none) and the release that removes it. The removal comes no earlier than the next release (one tag between the deprecation and the removal), and that release's CHANGELOG lists it under "Removed".
3. **From 1.0 on**, nothing machine-readable is removed or renamed within a major version: what is deprecated is removed in the next major version.
4. **What a person reads is not a contract.** The wording of messages, summaries, suggestions and notes, the layout of the text, Markdown and HTML outputs, and the order of lines may change in any release. A script reads the structured outputs: JSON and SARIF.
5. **What Headrace finds may change.** A release may add a check, read a language better, or change a default; a file may then get a different verdict. Each such change is in the CHANGELOG. The same version, files, rules, baseline, installed extras (the tree-sitter extra) and `HEADRACE_*` environment settings give the same findings of the built-in engine and, in a project without a second opinion, the same verdict. Where the rules name a second opinion, its findings carry `source`, and `second_opinion.decides` says whether the verdict depends on them.
6. **Where a document and the program differ** in a way a project can see, the program's behaviour stands and the document is corrected, unless the CHANGELOG announces the change.

## The result of a check

Every entry point that checks a file or a directory returns the result of a check. A verdict entry point returns the whole result; a partial one answers one question and returns the part of the result that answers it.

### The entry points

| Entry point | Scope | Structured | Kind | How it is called |
|---|---|---|---|---|
| `api.check_file` | file | yes | verdict | `Headrace.check_file` |
| `api.check_new_code` | file | yes | verdict | `Headrace.check_new_code` |
| `api.check_bytes` | file | yes | verdict | `Headrace.check_bytes` |
| `api.check_file_incremental` | file | yes | verdict | `Headrace.check_file_incremental` |
| `api.auto_check` | file | yes | verdict | `Headrace.auto_check` |
| `api.check_before_write` | file | yes | verdict | `EnforcementLayer.check_before_write` |
| `api.check_after_write` | file | yes | verdict | `EnforcementLayer.check_after_write` |
| `api.safe_write` | file | yes | verdict | `EnforcementLayer.safe_write` |
| `api.safe_write_file` | file | yes | verdict | `headrace.safe_write_file` |
| `api.safe_write.force` | file | yes | verdict | `EnforcementLayer.safe_write(..., force=True)` |
| `api.check_naming` | file | yes | partial | `Headrace.check_naming` (a list of violations, read as violations) |
| `cli.check.json` | file | yes | verdict | `headrace check <file> --format json` |
| `cli.check.text` | file | no | verdict | `headrace check <file> --format text` |
| `cli.check.markdown` | file | no | verdict | `headrace check <file> --format markdown` |
| `cli.check.sarif` | file | yes | verdict | `headrace check <file> --format sarif` |
| `cli.report.json` | file | yes | verdict | `headrace report <file> --format json` |
| `cli.report.markdown` | file | no | verdict | `headrace report <file> --format markdown` |
| `cli.report.html` | file | no | verdict | `headrace report <file> --format html` |
| `cli.pre-commit` | file | no | verdict | `headrace pre-commit --staged` |
| `cli.pre-commit.worktree` | file | no | verdict | `headrace pre-commit` (the working tree's changed files) |
| `mcp.check_file` | file | yes | verdict | the MCP tool `check_file` |
| `mcp.check_new_code` | file | yes | verdict | the MCP tool `check_new_code` |
| `mcp.pre_flight_check` | file | yes | verdict | the MCP tool `pre_flight_check` |
| `mcp.enforcement_check` | file | yes | verdict | the MCP tool `enforcement_check` |
| `mcp.safe_write` | file | yes | verdict | the MCP tool `safe_write` |
| `mcp.check_naming` | file | yes | partial | the MCP tool `check_naming` |
| `mcp.check_dependency` | file | yes | partial | the MCP tool `check_dependency` |
| `cli.check.json` | directory | yes | verdict | `headrace check <dir> --format json` |
| `cli.check.text` | directory | no | verdict | `headrace check <dir> --format text` |
| `cli.check.markdown` | directory | no | verdict | `headrace check <dir> --format markdown` |
| `cli.check.sarif` | directory | yes | verdict | `headrace check <dir> --format sarif` |
| `cli.report.json` | directory | yes | verdict | `headrace report <dir> --format json` |
| `cli.report.markdown` | directory | no | verdict | `headrace report <dir> --format markdown` |
| `cli.report.html` | directory | no | verdict | `headrace report <dir> --format html` |
| `mcp.check_project` | directory | yes | verdict | the MCP tool `check_project` with `detail` `full` |
| `mcp.check_project.summary` | directory | yes | verdict | the MCP tool `check_project` (`detail` `summary`, the default) |

### What a project may rely on

- **Fields are added, never removed or renamed without a deprecation**, by the rules above. A field keeps its type and its meaning, and a field an entry point carries today is kept. The result table is the program's one list of the result's fields; the reference is the entry points `api.check_file` and `cli.check.json` (the API's `CheckResult` and `headrace check --format json`), which carry all of it. The answer of `safe_write` carries the result of the check the write made under its key `check`, beside the write's own keys. The reference result carries, for a file and for a directory: `file`, `risk_score`, `go_ahead`, `risk_level`, `summary`, `violations`, `skipped_checks`, `skips`, `thresholds`. Other fields are present only when their condition holds (for example `baseline` with a usable baseline, `block_reason` when the result does not pass); a reader takes a missing conditional field as not applicable. The fields and their conditions are listed in docs/API.md (`CheckResult`) and in docs/GUIDE.md. Some verdict entry points leave out one of these fields today, or give it another value or shape: they are listed below. Each is a known gap of the result table, and closing one is an addition.
- **The values of the verdict are stable in kind**: `go_ahead` is a boolean, `risk_score` a whole number from 0 to 100, `risk_level` one of a fixed set of words. A new value of an enumerated field (for example a new violation `type`, or a new `action_taken`) is an addition and is listed in the CHANGELOG.
- **The result carries no version number of its own.** It needs none under rule 1: a reader that ignores unknown keys reads the result of every later release of the same major version.
- **The text of `summary`, of each violation's `message` and `suggestion`, and of each `skipped_checks` entry is for a person** (rule 4): a script tests the fields, not the sentences.
- **An entry point is added, never removed without a deprecation**, and a partial entry point may become a verdict entry point (it then gains fields).

### Where an entry point differs today

The outputs for a person (the text and Markdown output of `check`, the Markdown and HTML of `report`, and `pre-commit`) show the fields the program's table of those outputs states (`headrace.core_person_outputs`), each in words and a layout for a person; every other verdict entry point gives every field of the reference result today.

`cli.report.json` gives every field of the reference result at its top level, for a file and a directory, but `summary`: its `summary` is the deprecated object of totals until the next release, which makes it the sentence the reference gives.

The summary of the MCP tool `check_project` leaves out `violations` by its purpose (a small answer for a large project); its `omitted` says so, and `detail` `full` gives them.

| Entry point | Scope | Leaves out | Gives another value |
|---|---|---|---|
| `mcp.check_project.summary` | directory | `violations` | none |

## The command line

- **Commands and options** are added, never removed or renamed without a deprecation. An option's meaning stays; a default may change, listed in the CHANGELOG under "Changed".
- **Exit codes** keep their meaning:

| Exit code | Meaning |
|---|---|
| 0 | Success; for `check` and `pre-commit`, every file passes, or no check ran for any file |
| 1 | The check does not pass, `rules check` finds an error, or the operation fails |
| 2 | A usage error, a path that cannot be used, or an internal error |
| 130 | Interrupted |
| 141 | The reader of standard output closed it early |

  docs/GUIDE.md, "Exit codes", gives each case. A new case may be added to a code; a case does not move to another code without a deprecation.
- **Formats**: `--format json` and `--format sarif` are machine-readable and follow the rules above (the SARIF output is a SARIF 2.1.0 log); `text`, `markdown` and `html` are for a person.

## The MCP tools

- **The tool names** are kept; a tool is added, never removed or renamed without a deprecation. docs/GUIDE.md lists them in its section on the tool list.
- **The arguments** of a tool are added, never removed or renamed without a deprecation; a new argument is optional. An argument's meaning, its default and its bounds stay; a widened bound is an addition.
- **The answers** are JSON and follow the rules of the result of a check: keys are added, a reader ignores the keys it does not know, and the sentences inside are for a person.
- **Lists for an agent**: an MCP answer lists the records of cuts, and the directories a file switched off, up to a bound, with their count beside the list and a sentence when it leaves some out, and in `check_project` a record of a file's result that is not that file's own stands once at the top of the answer, not in the file's entry; the command line's JSON and SARIF give every one, in every entry. A program reads the command line's outputs; an MCP answer is advice to an agent whose context pays for every record.
- **The exchange tools**: today the tools `sync_export`, `sync_import`, `sync_status`, `sync_auto`, `graph_json_visualize`, `graph_json_cycles` and `graph_json_edge_types`, and their commands `headrace sync` and `headrace visualize --source graph-json`, are part of Headrace; they read and write graph.json in the format below. Whether they stay is the team's decision, recorded here when made.
- **The result's schema**: each tool that checks declares `outputSchema`, generated from the result table; in a session of `2025-06-18` an answer that is no error carries the same object as `structuredContent` beside the text, and an answer with `isError` true carries the text only and is outside the schema. The schema follows the rules of the result: a property is added in any release, a required key stays required, a property keeps its type, and no word set is closed; a property added, or an optional key that becomes required, is an addition, and the schema carries no version of its own. A session of `2025-03-26` or `2024-11-05` is sent neither field, and with `HEADRACE_STRUCTURED_RESULTS` turned off no session is.
- **The instructions** the server sends at the start of a session are text for an AI client and may change in any release.

## The Python API

The classes, functions and attributes docs/API.md describes are public and follow the rules above: added, never removed or renamed without a deprecation, a parameter added only with a default. A module or a name docs/API.md does not describe is internal and may change in any release.

## The rules file

- **Format 1.** The rules file (`.headrace/rules.yaml`, and the family files `.headrace/rules.<family>.yaml`) is read as format 1. The key `version` of the rules file names the format of the rules file and its family files, not the version of Headrace; a family file may not hold it (an error, and the key is ignored). Not written, the files are read as format 1 with no message. A version newer than the newest format a Headrace reads is read as that newest format, with a warning, and a key it does not know has no effect. CONFIG.md, section "The format version (`version`)", gives every case.
- **Within one format** a key is added, never removed or renamed without a deprecation, and a key keeps its meaning. A change that would give an existing file another meaning raises the format number, and a Headrace that reads the new format reads the older ones.
- **Unknown keys** have no effect, and `headrace rules check` names each one; a check still runs.
- **Defaults** may change in a release, listed in the CHANGELOG under "Changed"; a project that writes a value keeps it.

## The enforcement file

`.headrace/enforcement.json` holds no version key and is of format 1. Its keys follow the rules of the rules file within its one format: added, never removed or renamed without a deprecation, unknown keys without effect and named by `headrace rules check` (as errors: a mistaken gate setting is an error), a changed default listed in the CHANGELOG.

## The schemas

Headrace prints a JSON Schema of each file it reads (`headrace rules schema`), and a checkout holds the same schemas under `schemas/`. The schema of each file is one per format version, and its name ends in the version; a key added to a format is added to that format's schema. The enforcement file has no version key and is of format 1, so its schema's name ends in the version as the others do. The copies:

- `rules.schema.v1.json`: the rules file `.headrace/rules.yaml`, format 1
- `rules.python.schema.v1.json`: the family file `.headrace/rules.python.yaml`, format 1
- `rules.js.schema.v1.json`: the family file `.headrace/rules.js.yaml`, format 1
- `rules.go.schema.v1.json`: the family file `.headrace/rules.go.yaml`, format 1
- `rules.jvm.schema.v1.json`: the family file `.headrace/rules.jvm.yaml`, format 1
- `rules.rust.schema.v1.json`: the family file `.headrace/rules.rust.yaml`, format 1
- `rules.php.schema.v1.json`: the family file `.headrace/rules.php.yaml`, format 1
- `rules.csharp.schema.v1.json`: the family file `.headrace/rules.csharp.yaml`, format 1
- `rules.swift.schema.v1.json`: the family file `.headrace/rules.swift.yaml`, format 1
- `rules.cpp.schema.v1.json`: the family file `.headrace/rules.cpp.yaml`, format 1
- `rules.r.schema.v1.json`: the family file `.headrace/rules.r.yaml`, format 1
- `enforcement.schema.v1.json`: `.headrace/enforcement.json` (no version key), format 1

One more schema lies beside them, of something Headrace reads from a program, not from a file of the project: the answer of a second opinion (section 18 of CONFIG.md). It is strict, so a key added to the answer raises its format and its name:

- `second_opinion.answer.schema.v1.json`: the answer a second opinion's program prints, format 1

## graph.json

- **`.headrace/graph.json` is the exchange format**: the file a tool reads to use what Headrace found in a project. Its format is described in [GRAPH_JSON.md](GRAPH_JSON.md), with a JSON Schema and samples, and the current format is format 1 (the `format` attribute of its graph object).
- **Within one format number** no attribute is removed or renamed and none changes its meaning; attributes may be added, and a reader ignores the ones it does not know. Any other change raises the number, and the CHANGELOG says so.
- **Reading**: a Headrace reads every format from 1 up to its own. A file of a newer format is read as a file of another tool, and every answer built from it says so.
- **The cache is no exchange format.** A tool that wants the files, functions and imports Headrace found reads graph.json, never the cache (below).

## The baseline file

`.headrace/baseline.json` is written in format 4. This Headrace reads formats 2, 3 and 4. A release that raises the format reads the formats the release before it wrote, so a baseline written by one release is used by the next. `headrace baseline --update` and `--force` write the current format, except that a format 2 file stays format 2 under `--update`, and under `--force` while it keeps entries of the old file (CONFIG.md, section 15). A baseline of a format a Headrace does not read is not used, and the check says so; the project takes a new one with `headrace baseline --force`. Headrace does not use a baseline whose entries hold a key it does not know, so a key added to an entry raises the format; a key added at the top level of the file is ignored by a Headrace that does not know it. docs/API.md and CONFIG.md, section 15, describe the file.

## The cache

The scan cache under `.headrace/cache/` (the incremental cache and the per-file cache of parallel scans) is private to Headrace and to the user who wrote it: its entries are signed with a key of that user, and no other tool and no other machine can use them. Its format may change in any release, without a CHANGELOG line and without a deprecation; a scan uses only the entries that the same code of Headrace wrote under the same version of Python, and parses the files of all others again, with no message (docs/API.md names three calls of the Python API that do not ask which code wrote an entry). Nothing outside Headrace should read it; graph.json is the format for other tools.

## The size trend history

`.headrace/cache/history.jsonl` holds the size trend snapshots, one JSON object per line. Its fields are added, never removed or renamed without a deprecation, and a line Headrace cannot read is skipped. It is bounded in its snapshots and in its bytes, and `history.older.jsonl` beside it is the name an earlier history too large to be read is kept under: docs/API.md, "Size trend", says when, and what each answer says of it. `history.jsonl` lives in the cache directory and may be deleted at any time; a new history then starts. A script reads it through `headrace trend --format json`, which gives each snapshot whole and nothing else (what the command has to say of the file's bound goes to standard error); the MCP tool `scan_trend`, whose answer an agent reads, gives the snapshots without `edges_cut` (the whole list of the files whose dependency edges were cut).

## Deprecated in this release

Each of these stays at its place, with the value and the meaning it has, until the release that removes it, the next one (one tag later), and the CHANGELOG lists each under "Deprecated". The result table holds the deprecation entries of the result's fields (`core_result_fields.DEPRECATED`), and the table of keys those of the rules file (`config_deprecated.DEPRECATED_KEYS`), from which `headrace rules check`'s info line, the schemas' `deprecated` mark and CONFIG.md's rows follow.

- `CheckResult.timestamp`, of the Python API: no replacement, removed in the next release.
- `summary`, the object of `report --format json`: no replacement as an object, removed in the next release, when `summary` becomes the sentence `check --format json` gives; each of its keys is replaced by the top-level key of the same name, `summary.max_risk_score` by `risk_score`, and `summary.total_violations`, `summary.failed_files` and `summary.verdict` have none at a path (docs/GUIDE.md, on `report --format json`).
- `files`, of a one-file `report --format json`: no replacement (the fields of its one entry are at the top level), removed in the next release.
- `analyze_architecture.quality`, of the MCP tool `analyze_architecture`: replaced by `suggestions_per_100_files`, removed in the next release.
- `size.overrides`, of the rules file, with the keys of its entries: replaced by `overrides`, removed in the next release.
- `test_coverage`, the section of the rules file and its keys, and the name as a check name of `exemptions[].checks`, as the violation type `explain_violation` takes and in a baseline file: replaced by `test_presence`, removed in the next release.
- `CONTENT_HASH_VERSION`, of the Python API (`headrace.content_hash`): no replacement, removed in the next release. It keeps its last value; the key of a cached scan entry, which it was a part of, is made from Headrace's own code.

## The documents

README, CONFIG.md and the documents under `docs/` describe the program as it is and may be rewritten in any release. The CHANGELOG records every change to public behaviour, under "Added", "Changed", "Deprecated", "Removed" and "Fixed".
