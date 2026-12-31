# AGENTS.md: Conventions for AI coding agents

This document describes how AI coding agents should use Headrace in projects that connect to the Headrace MCP server. You can copy its content into the agent instructions file of the project being checked. For how to configure the server, see "MCP server and AI agents" in the Headrace README.

The tools named in this document belong to the Headrace MCP server; a host shows them under the name its own configuration gives the server, `headrace` in the examples of the README, and where it shows the tools of several servers, that name tells Headrace's tools from another server's tool of the same name.

---

## Verdict

The `go_ahead` field of the check result is what counts:

- `go_ahead` is true: the file passes, and you can write or commit it;
- `go_ahead` is false: the file does not pass, because there are error-level violations or the risk score has reached the pass threshold (default 60).

A `summary` that starts with "⏭️" ("⏭️ not checked", "⏭️ exempt", or "⏭️ exempted") means that nothing was checked (`skipped_checks` gives the reason, for example a file type Headrace has no checks for), so `go_ahead` says only that nothing blocks.

The risk score is computed as follows: each error counts 30 points, each warning 10, and each info 5, summed and capped at 100; a `file` or `path` violation (the file, or a path its check needs, cannot be used) counts 100, a `duplicate_content` finding at info counts 0, and the duplicate-name findings of one file add at most `duplication.max_score` points together, its size findings at most `size.max_score`, and a finding the baseline knows (`.headrace/baseline.json`) adds nothing (docs/GUIDE.md, "What Headrace checks", and section 7 of CONFIG.md). `risk_level` is `low`, `medium`, or `high`, or `not_checked` when no check ran for the file (its summary starts with "⏭️"); `high` corresponds exactly to not passing, and `medium` means the file passes but its risk score has reached half the threshold, which is worth a look.

---

## Recommended workflow

Headrace's check of the content comes before any other judgement of the same change, because the verdict of its built-in engine is deterministic: the same content, in the same project with the same rules, gets the same verdict every time. Where a project asks a second opinion, the result names the findings that come from it.

### 1. Before writing a file

Call `pre_flight_check` with the path to write and the complete content:

```json
{"name": "pre_flight_check", "arguments": {"file_path": "src/services/user_service.py", "code": "..."}}
```

- When `go_ahead` is false, do not write; revise according to `violations` and `recommendations`, then check again;
- A `rules_file` violation means a file of the project's rules (the rules file, a family file, `.headrace/enforcement.json`) cannot be loaded, so no file passes (for a family file, no file of that family in the `scope`, exempt ones included; for the family files of a directory that cannot be listed, every file) and nothing can be written through `safe_write` or committed through the hook until it is repaired: the agent's tools cannot write the rules file, so stop and ask a person to repair it (`headrace rules check` names the problem); the data tools carry the same words in `notes`;
- When there is a `parse_error`, handle it first according to its `suggestion`, because otherwise naming, layer, and duplicate checks cannot run: fix syntax or encoding problems first; when the reason is "code too complex" or nesting too deep, shorten the import names and split up the deeply nested code; when the interpreter reports out of memory, the source exceeds the size limit, or the parse thread has a problem, split the file or check again as suggested, and leave switching the interpreter version to the user; when the suggestion is to raise the parse limits or to exempt generated files, that is project configuration, so leave it to the user;
- A `path` violation means the path cannot be used (it is outside the project directory, points to a directory, has a file name that is too long, etc.); a tool that returns data answers such a path with an error instead. Use a different path.
- A `file` violation "file does not exist" or "not a file" for a path you expect to exist means the path was resolved against another directory: `enforcement_status` names the project directory in use (`HEADRACE_PROJECT` when set, otherwise the client's workspace root or the directory the server was started in).
- The project is never chosen by a tool argument (a tool refuses an argument it does not have); `enforcement_status` names the project directory in use.
- A file inside a linked worktree of the project's own Git repository below the project directory (for example the worktree you work in) is checked against that worktree's own root and rules, as `headrace check` does there; the result then names that root in `project_path`. A file inside a submodule or another nested repository is treated as a file of the project itself.

### 2. Writing

After the file passes, you can write it yourself, or call `safe_write`, which checks again and writes only if the check passes (when the project has disabled the enforcement layer, it only warns and writes as usual, and the result includes `pre_check`):

```json
{"name": "safe_write", "arguments": {"file_path": "src/services/user_service.py", "content": "..."}}
```

`action` in the `safe_write` result:

| `action` | Meaning | What to do |
|----------|------|------|
| `written` | Written | Continue; if the result includes `pre_check`, look at the problems it describes first |
| `blocked` | The quality check did not pass | Revise the content according to `violations` and try again |
| `rejected` | Writing to this location is not allowed | Do not work around it by writing some other way; ask the user to make the change by hand, or let the user decide whether to relax the configuration |
| `failed` | The write failed (for example, the target is a read-only file), and the original file is unchanged | Tell the user the `error` |

Beside `action`, the result carries `check`, the result of the check the write made: for `written`, the recheck of the file as written (`check.action_taken` is `warned` when the written file does not pass or reaches a post-write threshold, `not_checked` when no check runs for it); for `blocked`, the pre-write check with its violations. A refused write has no `check`.

A `dependency_cycle` violation means that the write would make files depend on each other in a circle the project does not have yet; move what both files need into a third file, or turn one of the dependencies round, rather than splitting the write into steps (`explain_violation` gives the fixes).

`safe_write` writes only code files, and does not write hidden paths (files or directories starting with `.`), executables, or files under Git or `.headrace/`; for details, see "Pre-write check and `safe_write`" in the Headrace docs/GUIDE.md.

### 3. After writing a file

Call `check_file` to confirm the file on disk:

```json
{"name": "check_file", "arguments": {"file_path": "src/services/user_service.py"}}
```

When you move a function into a new file, check the new file while the old file still holds the function: a `duplicate_content` violation at `info` level, `function '<name>' (lines <first>-<last>, <count> lines) has the same body as '<name>' in <old file>:<line>`, confirms that the function arrived unchanged. The check compares the normalized bodies (statements, calls, member names and keywords; the names of locals, parameters and types, one-line literals, comments and spacing are normalized). Then remove the function from the old file.

### 4. Before committing

```bash
headrace pre-commit --staged
```

This check also compares the commit with `HEAD`: a commit that closes a circular dependency between files that `HEAD` does not have gets a `dependency_cycle` finding (section 16 of CONFIG.md), unless the rules set `dependency_cycles.commits: false` for the family of its files. Where a file could not be read as it was in `HEAD` (a syntax error, for example), the finding can say that it cannot be determined whether the cycle is new, and what to do. Check the new code of a file with `pre_flight_check` before writing it, so that the cycle is found before it is written.

Exit code 0 means that all the content in the index about to be committed passes, and 1 means that some file does not pass (it is also 1 when not run in a Git repository). When the project has the Git hooks installed (`headrace hooks install`), commits run the same check automatically.

When the project has a baseline (`.headrace/baseline.json`, section 15 of CONFIG.md) and a file is moved or renamed, move it with `git mv` and run `headrace baseline --update`: the file's entries follow it to the new path (a file moved with its content unchanged is judged against its old path's entries even before that), so its known findings stay known; a new baseline (`headrace baseline --force`) is not the way to make findings known.

---

## Things not to do

1. Do not write or commit when `go_ahead` is false.
2. Do not modify `.headrace/rules.yaml`, the family files beside it (`.headrace/rules.<family>.yaml`, such as `.headrace/rules.go.yaml`), or `.headrace/enforcement.json` to get past the check; these files are maintained only by people, `safe_write` refuses to write them, and the `enforcement_config` tool is read-only.
3. Unless the user explicitly asks, do not skip the hooks with `git commit --no-verify`, and do not set `HEADRACE_HOOK_LENIENT=1`.
4. When `safe_write` returns `rejected`, do not write to the same location some other way.
5. When the Headrace tools (`pre_flight_check`, `safe_write` and the others) are not among your tools, do not write project files; tell the user that the Headrace MCP server is not connected.

---

## Common tools

| Tool | When to use it |
|------|----------|
| `pre_flight_check` | Before writing, to see whether the file passes; it also gives overall `recommendations` |
| `check_new_code` | Before writing, to check the content; returns `file`, `go_ahead`, `risk_score`, `risk_level`, `summary`, `violations` (each violation with a `suggestion`), `skipped_checks`, `thresholds`, `score_points`, `block_reason` when the file does not pass, `baseline` with a baseline, and `analysis_mode`, and `second_opinion` where the rules name a second opinion (each of its findings with `source`), without `recommendations` |
| `safe_write` | Writes after the check passes (only warns when the enforcement layer is disabled) |
| `check_file` | After writing, to recheck an existing file |
| `check_project` | To get the verdict of the project or of a directory: whether it passes, the counts of the files checked and not checked, and the files that do not pass, the 50 of highest risk; `detail` `full` gives every file and finding |
| `check_dependency` | When you are unsure whether an import violates the layer rules or `forbidden_packages` |
| `explain_violation` | When you need to explain what a kind of violation means and how to fix it |
| `scan_project` | To get to know a project: the summary (the default) gives the counts, the top directories and the largest files; `detail` `full` with `path` gives the files, functions, classes and imports of one part |
| `suggest_refactoring` | Before a code review or refactoring, to find oversized files and functions and circular dependencies; cycles come first, then the items furthest over their limit; `limit` and `path` keep the list short |
| `enforcement_status` | To see the enforcement rules and thresholds currently in effect, and which language families have rules of their own (`family_notes` marks those this project does not read); `deviations` lists every key away from its default, with its value and source, which the instructions name or count as `and N more`; `rules_problems` lists the errors and warnings of `headrace rules check`, such as a key that has no effect; `second_opinion` shows a second opinion the rules name (its `name`, `command`, `required`, whether this host has `enabled` it, and its `files`) |
| `scan_trend` | To see how the size of the project and its circular dependencies changed over recent scans |

For all 27 tools, see "Tool list (27 tools)" under "MCP server" in the Headrace docs/GUIDE.md.

With `HEADRACE_AUTO_SENSING` off (the default), the tools marked read-only (`readOnlyHint` in `tools/list`, `nothing` in docs/GUIDE.md's column Writes) can be called freely. The others write: those marked `own cache` only Headrace's own cache, under `.headrace/cache/` and the local cache key, which the checks keep up to date, and those marked `a file` a file of the project, which may replace an existing one (`destructiveHint`), so call these when you mean to write. With `HEADRACE_AUTO_SENSING` on, the server may update `.headrace/` after any call.

---

## Auto-sensing after calls (optional)

When the MCP server is run with `HEADRACE_AUTO_SENSING=1`, at the end of every tool call it does the following in the background:

- Checks for added, modified, and deleted source files and refreshes the scan results incrementally, appending a size trend snapshot to `.headrace/cache/history.jsonl` when files changed and the snapshot differs from the last one;
- When source files have changed, or the external `.headrace/external-graph.json` is newer than the last sync, exports `.headrace/graph.json` and updates `.headrace/.sync_marker`.

It is off by default. When it is off, tool calls do not write files in the project, except for the scan cache and the tools whose job is to write files (`safe_write`, `sync_export`, `sync_auto`). To sync by hand, call `sync_auto`, or run `headrace sync auto` in a terminal.

---

## Example enforcement layer configuration

`.headrace/enforcement.json` (maintained by people; for the fields, see "8. Enforcement layer configuration (`enforcement.json`)" in the Headrace CONFIG.md):

```json
{
  "enforcement": {
    "rules": [
      {"name": "pre_write_check", "check_type": "pre-write", "threshold": 60, "blocking": true},
      {"name": "post_write_verify", "check_type": "post-write", "threshold": 80, "blocking": false}
    ]
  }
}
```

The threshold of `pre_write_check` is also the pass threshold for every check entry point.
