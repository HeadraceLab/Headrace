# Performance records

Each record below gives Headrace's times and memory on five public repositories at pinned commits, measured with
`scripts/perf_record.py` on one machine at one commit of Headrace. Records are appended, never edited, so a change in the
figures from one record to the next shows what a change of Headrace, of the machine, or of its load did.

## The repositories

| Repository | Language | Commit | File of the single-file check |
|---|---|---|---|
| [laravel/framework](https://github.com/laravel/framework) | PHP | `8ea2470a` | `src/Illuminate/Database/Eloquent/Builder.php` (2,466 lines) |
| [abseil/abseil-cpp](https://github.com/abseil/abseil-cpp) | C++ | `5e3d5a86` | `absl/strings/str_cat.cc` (339 lines) |
| [JetBrains/Exposed](https://github.com/JetBrains/Exposed) | Kotlin | `82de21cc` | `exposed-core/src/main/kotlin/org/jetbrains/exposed/v1/core/Table.kt` (2,304 lines) |
| [tidyverse/dplyr](https://github.com/tidyverse/dplyr) | R | `819c99f7` | `R/mutate.R` (542 lines) |
| [expressjs/express](https://github.com/expressjs/express) | JavaScript | `43fca52d` | `lib/response.js` (1,050 lines) |

The five come from the reference repositories of Headrace's identity checks, at the same commits. They differ in
language and in size: the largest PHP project of that set and a small JavaScript one, a C++ library whose files are
read through the C++ project model, a Kotlin project of many modules (the Java and Kotlin family), and an R package,
whose functions Headrace measures with its own reader rather than with tree-sitter. The number of files the first scan
collects is in each JSON record (`files`).

## The figures

For each repository, each figure is the median of the runs a record names, each run a new process with the working
tree's Headrace on `PYTHONPATH`, in a copy of the repository without `.git`:

- **first scan**: `Headrace(".").scan_project()` with no `.headrace/cache`, the first full scan of a project;
- **repeat scan**: the same in a new process that finds the cache the first scan left;
- **check dir**: `headrace check . --no-baseline`, the whole project;
- **check file**: `headrace check <file> --no-baseline` for the file named above;
- **peak**: the largest of the four median peak resident memories of the Headrace process (its `ru_maxrss`; the
  tree-sitter worker and the parse subprocesses it starts are processes of their own and count apart).

A record gives the four times as `first scan / repeat scan / check dir / check file`, in seconds, then the peak in MB.
The load average of the machine is read before the runs, after each run, and after the last one, and the record keeps
the first, the largest, and the last; its note says what else the machine was doing.

## Making a record

```bash
python3 scripts/perf_record.py CLONES --runs 3 --note "what else the machine was doing"
```

`CLONES` is a directory that holds a clone of each repository under the name in the table (`framework`, `abseil-cpp`,
`Exposed`, `dplyr`, `express`) with the pinned commit checked out; a shallow clone of that one commit is enough, and
the script names the commands that make one for each clone that is missing or at another commit. The clones are only
read. `--python` names the interpreter that runs Headrace (by default the one that runs the script); the record says
whether it has tree-sitter. The script appends one row to the table and one JSON line to the records below.

## Records

| Date (UTC) | Headrace | Python | tree-sitter | Machine | Load (1 min): before / max / after | framework (PHP) | abseil-cpp (C++) | Exposed (Kotlin) | dplyr (R) | express (JavaScript) |
|---|---|---|---|---|---|---|---|---|---|---|
| 2026-11-23 20:55 | `ed80b6c4` | 3.12.16 | yes | Apple M5 Pro, 15 cores, 48 GB, Darwin 27.2.0 | 8.2 / 9.5 / 8.0 | 9.33 / 0.95 / 13.95 / 1.17 s; 129 MB | 8.77 / 0.42 / 9.04 / 0.65 s; 90 MB | 3.88 / 0.76 / 6.31 / 1.44 s; 86 MB | 0.68 / 0.25 / 1.82 / 0.26 s; 53 MB | 0.55 / 0.20 / 0.67 / 0.41 s; 44 MB |
<!-- perf_record: end of table -->

### The records as JSON lines

One line per record, in the order of the table, with every figure of every repository (`seconds` and `peak_mb` per
figure; `files`, `peak_mb` and `commit` per repository) and the facts of the run.

```jsonl
{"date": "2026-11-23 20:55", "headrace": "ed80b6c4", "load": {"after": 8.0, "before": 8.2, "max": 9.5}, "machine": {"cores": 15, "cpu": "Apple M5 Pro", "machine": "arm64", "memory_gb": 48, "system": "Darwin 27.2.0"}, "note": "first record, taken under load: four to five other implementers of the parallel wave ran their test suites on this machine during the runs, and a file-sync daemon was busy", "python": "3.12.16", "repositories": {"Exposed": {"check_dir": {"peak_mb": 86.0, "seconds": 6.311}, "check_file": {"peak_mb": 77.0, "seconds": 1.442}, "commit": "82de21cc42b15413fa98111ebf25c63592b0951a", "files": 991, "peak_mb": 86.0, "scan_cold": {"peak_mb": 81.4, "seconds": 3.885}, "scan_warm": {"peak_mb": 75.1, "seconds": 0.764}}, "abseil-cpp": {"check_dir": {"peak_mb": 90.0, "seconds": 9.045}, "check_file": {"peak_mb": 80.4, "seconds": 0.646}, "commit": "5e3d5a86ffd7d454f6d5c23a16682bdb501f256f", "files": 886, "peak_mb": 90.0, "scan_cold": {"peak_mb": 88.5, "seconds": 8.765}, "scan_warm": {"peak_mb": 78.4, "seconds": 0.418}}, "dplyr": {"check_dir": {"peak_mb": 53.4, "seconds": 1.821}, "check_file": {"peak_mb": 49.3, "seconds": 0.256}, "commit": "819c99f7284b3a413b391c60bea49ae7bfb8bafc", "files": 209, "peak_mb": 53.4, "scan_cold": {"peak_mb": 48.8, "seconds": 0.676}, "scan_warm": {"peak_mb": 46.5, "seconds": 0.25}}, "express": {"check_dir": {"peak_mb": 43.8, "seconds": 0.665}, "check_file": {"peak_mb": 43.6, "seconds": 0.413}, "commit": "43fca52d28a422c8be48fd489cbd4f2d6152bab6", "files": 142, "peak_mb": 43.8, "scan_cold": {"peak_mb": 42.3, "seconds": 0.552}, "scan_warm": {"peak_mb": 41.2, "seconds": 0.204}}, "framework": {"check_dir": {"peak_mb": 128.3, "seconds": 13.952}, "check_file": {"peak_mb": 114.9, "seconds": 1.174}, "commit": "8ea2470af6e534035e587f71f5f57817f0be4a70", "files": 3207, "peak_mb": 129.0, "scan_cold": {"peak_mb": 129.0, "seconds": 9.328}, "scan_warm": {"peak_mb": 113.5, "seconds": 0.948}}}, "runs": 3, "tree_sitter": true}
```
<!-- perf_record: end of records -->
