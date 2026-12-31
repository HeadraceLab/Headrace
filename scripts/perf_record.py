#!/usr/bin/env python3
"""Record Headrace's performance on a fixed set of repositories, at pinned commits, in docs/PERFORMANCE.md.

Usage:
    python3 scripts/perf_record.py CLONES [--runs N] [--python PYTHON] [--note TEXT] [--work DIR] [--output FILE]
                                         [--tree DIR]

CLONES is a directory that holds a clone of each repository of REPOSITORIES under its name, with the pinned commit
checked out (a shallow clone of that one commit is enough; the script names the commands that make one for each clone
that is missing). The clones are only read: each is copied, without its .git and .headrace, into a work directory, and
every run happens in the copy. The Headrace measured is the working tree that holds this script, or the Headrace checkout
--tree names: its src/headrace is copied into the work directory and run from there, so no process writes bytecode
into the checkout (the worker processes Headrace starts ignore PYTHONDONTWRITEBYTECODE). PYTHON runs it (default: the
interpreter running this script; install the tree-sitter extra into it to measure the function lengths of the
languages that need it). The work directory is a temporary one unless --work names one, and is removed at the end.

For each repository, each figure is the median of N runs (default 3), each run a new process:
    scan_cold   Headrace(".").scan_project() with no .headrace/cache: the first full scan
    scan_warm   the same with the cache the first scan left: a repeat scan in a new process
    check_dir   headrace check . --no-baseline
    check_file  headrace check <one source file of the repository>
and peak_mb is the largest median peak resident memory of the four (ru_maxrss of the Headrace process; the worker
processes it starts count apart).

One record is appended to the output (default docs/PERFORMANCE.md of the working tree): one row of its table, and one
JSON line in its block of records. The record names the date, the commit of Headrace, the Python version, whether
tree-sitter was installed, the machine, the load average before, during and after the runs, and the note given with
--note (what else the machine was doing). Needs a POSIX system (the peak memory comes from wait4)."""
import argparse
import datetime
import json
import os
import platform
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

TREE = Path(__file__).resolve().parent.parent
# name, language, pinned commit, URL, the file of the single-file check (the pins of the identity harness, 2026-11-19)
REPOSITORIES = (
    ("framework", "PHP", "8ea2470af6e534035e587f71f5f57817f0be4a70", "https://github.com/laravel/framework",
     "src/Illuminate/Database/Eloquent/Builder.php"),
    ("abseil-cpp", "C++", "5e3d5a86ffd7d454f6d5c23a16682bdb501f256f", "https://github.com/abseil/abseil-cpp",
     "absl/strings/str_cat.cc"),
    ("Exposed", "Kotlin", "82de21cc42b15413fa98111ebf25c63592b0951a", "https://github.com/JetBrains/Exposed",
     "exposed-core/src/main/kotlin/org/jetbrains/exposed/v1/core/Table.kt"),
    ("dplyr", "R", "819c99f7284b3a413b391c60bea49ae7bfb8bafc", "https://github.com/tidyverse/dplyr", "R/mutate.R"),
    ("express", "JavaScript", "43fca52d28a422c8be48fd489cbd4f2d6152bab6", "https://github.com/expressjs/express",
     "lib/response.js"),
)
FIGURES = ("scan_cold", "scan_warm", "check_dir", "check_file")
TABLE_END = "<!-- perf_record: end of table -->"
JSON_END = "```\n<!-- perf_record: end of records -->"
SCAN = "from headrace import Headrace; print(len(Headrace('.').scan_project()['files']))"
PROBE = ("import importlib.util, platform; "
         "print(platform.python_version(), importlib.util.find_spec('tree_sitter') is not None)")


def missing_clones(clones: Path, repositories) -> list:
    """One line per repository whose clone is missing, is not at its pinned commit, or has changes"""
    problems = []
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0")  # read only: git status does not refresh the index
    for name, _, commit, url, single in repositories:
        clone = clones / name
        fetch = (f"git init {name} && git -C {name} remote add origin {url} && "
                 f"git -C {name} fetch --depth 1 origin {commit} && git -C {name} checkout FETCH_HEAD")
        head = subprocess.run(["git", "-C", str(clone), "rev-parse", "HEAD", "--show-toplevel"], capture_output=True,
                              text=True, env=env)
        # a directory inside another checkout answers with that checkout's HEAD: only a clone of its own counts
        at, top = (head.stdout.splitlines() + ["", ""])[:2] if head.returncode == 0 else ("", "")
        if not clone.is_dir() or not top or Path(top).resolve() != clone.resolve():
            problems.append(f"{name}: no clone at {clone}; in {clones}: {fetch}")
        elif at.strip() != commit:
            problems.append(f"{name}: {clone} is at {at.strip()}, not at the pinned commit {commit}; "
                            f"in {clone}: git fetch --depth 1 origin {commit} && git checkout FETCH_HEAD")
        elif subprocess.run(["git", "-C", str(clone), "status", "--porcelain", "--untracked-files=no"],
                            capture_output=True, text=True, env=env).stdout.strip():
            problems.append(f"{name}: {clone} has changes to tracked files; the record needs the pinned commit as is")
        elif not (clone / single).is_file():
            problems.append(f"{name}: {clone} has no {single}, the file of the single-file check")
    return problems


def copy_clone(clone: Path, target: Path) -> None:
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(clone, target, symlinks=True, ignore=shutil.ignore_patterns(".git", ".headrace"))


def measure(argv, cwd: Path, env: dict) -> tuple:
    """Seconds, peak resident memory (MB) and the last line of the output of one process; RuntimeError when it fails
    (exit status above 1)"""
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        started = time.perf_counter()
        process = subprocess.Popen(argv, cwd=cwd, env=env, stdout=out, stderr=err)
        _, status, usage = os.wait4(process.pid, 0)
        seconds = time.perf_counter() - started
        process.returncode = os.waitstatus_to_exitcode(status)
        if process.returncode not in (0, 1):
            err.seek(0)
            tail = err.read().decode("utf-8", "replace").strip().splitlines()[-5:]
            raise RuntimeError(f"{' '.join(argv)} in {cwd} ended with {process.returncode}: " + " | ".join(tail))
        out.seek(0)
        last = (out.read().decode("utf-8", "replace").strip().splitlines() or [""])[-1]
    peak = usage.ru_maxrss / (1024 * 1024) if sys.platform == "darwin" else usage.ru_maxrss / 1024
    return seconds, peak, last


def measure_repository(copy: Path, single: str, python: list, env: dict, runs: int, loads: list) -> dict:
    """The median seconds and peak memory of each figure for one copy (python: the interpreter and its options; the
    last cold scan leaves the cache the warm scans read)"""
    commands = {"scan_cold": [*python, "-c", SCAN], "scan_warm": [*python, "-c", SCAN],
                "check_dir": [*python, "-m", "headrace.cli", "check", ".", "--no-baseline"],
                "check_file": [*python, "-m", "headrace.cli", "check", single, "--no-baseline"]}
    figures = {}
    for figure in FIGURES:
        samples = []
        for _ in range(runs):
            if figure == "scan_cold":
                shutil.rmtree(copy / ".headrace", ignore_errors=True)
            samples.append(measure(commands[figure], copy, env))
            loads.append(os.getloadavg()[0])
        figures[figure] = {"seconds": round(statistics.median(s for s, _, _ in samples), 3),
                           "peak_mb": round(statistics.median(m for _, m, _ in samples), 1)}
        if figure == "scan_cold":  # the scan prints the number of files it collected
            figures["files"] = int(samples[-1][2])
    return figures


def machine_facts() -> dict:
    def sysctl(key):
        done = subprocess.run(["sysctl", "-n", key], capture_output=True, text=True)
        return done.stdout.strip() if done.returncode == 0 else ""
    cpu, memory = platform.processor(), 0
    if sys.platform == "darwin":
        cpu, memory = sysctl("machdep.cpu.brand_string") or cpu, int(sysctl("hw.memsize") or 0)
    elif Path("/proc/meminfo").is_file():
        info = Path("/proc/cpuinfo").read_text(encoding="utf-8", errors="replace") if Path("/proc/cpuinfo").is_file() \
            else ""
        cpu = next((line.split(":", 1)[1].strip() for line in info.splitlines() if line.startswith("model name")), cpu)
        total = next((line.split()[1] for line in Path("/proc/meminfo").read_text().splitlines()
                      if line.startswith("MemTotal:")), "0")
        memory = int(total) * 1024
    return {"system": f"{platform.system()} {platform.release()}", "machine": platform.machine(), "cpu": cpu,
            "cores": os.cpu_count(), "memory_gb": round(memory / 1024 ** 3)}


def headrace_facts(tree: Path, python: str) -> dict:
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
    commit = subprocess.run(["git", "-C", str(tree), "rev-parse", "--short=8", "HEAD"], capture_output=True, text=True,
                            env=env).stdout.strip() or "unknown"
    if subprocess.run(["git", "-C", str(tree), "status", "--porcelain", "--untracked-files=no"], capture_output=True,
                      text=True, env=env).stdout.strip():
        commit += "+changes"
    version, tree_sitter = subprocess.run([python, "-c", PROBE], capture_output=True, text=True,
                                          check=True).stdout.split()
    return {"headrace": commit, "python": version, "tree_sitter": tree_sitter == "True"}


def table_header(repositories) -> str:
    columns = ["Date (UTC)", "Headrace", "Python", "tree-sitter", "Machine", "Load (1 min): before / max / after"]
    columns += [f"{name} ({language})" for name, language, *_ in repositories]
    return "| " + " | ".join(columns) + " |\n|" + "---|" * len(columns)


def table_row(record: dict) -> str:
    machine = record["machine"]
    load = record["load"]
    cells = [record["date"], f"`{record['headrace']}`", record["python"], "yes" if record["tree_sitter"] else "no",
             f"{machine['cpu']}, {machine['cores']} cores, {machine['memory_gb']} GB, {machine['system']}",
             f"{load['before']} / {load['max']} / {load['after']}"]
    for name, *_ in record["order"]:
        figures = record["repositories"][name]
        times = " / ".join(f"{figures[figure]['seconds']:.2f}" for figure in FIGURES)
        cells.append(f"{times} s; {figures['peak_mb']:.0f} MB")
    return "| " + " | ".join(cell.replace("|", "/") for cell in cells) + " |"


def append_record(output: Path, record: dict, repositories) -> None:
    """The table row before the table's end marker, the JSON line before the records' end marker; the table's header
    must name the same repositories"""
    text = output.read_text(encoding="utf-8")
    if table_header(repositories) not in text or TABLE_END not in text or JSON_END not in text:
        raise SystemExit(f"{output}: no table for these repositories, or an end marker is missing; "
                         "start a new table with the header this script writes (see its table_header)")
    row = table_row(dict(record, order=[(name,) for name, *_ in repositories]))
    line = json.dumps(record, sort_keys=True)
    text = text.replace(TABLE_END, row + "\n" + TABLE_END, 1).replace(JSON_END, line + "\n" + JSON_END, 1)
    output.write_text(text, encoding="utf-8")


def run(clones: Path, work: Path, python: str, runs: int, note: str, repositories, tree: Path = TREE) -> dict:
    env = {key: value for key, value in os.environ.items() if not key.startswith("HEADRACE_")}
    source = work / "headrace-src"  # a copy of the package: what Headrace's worker processes write lands here
    if source.exists():
        shutil.rmtree(source)
    shutil.copytree(tree / "src" / "headrace", source / "headrace", ignore=shutil.ignore_patterns("__pycache__"))
    env.update(PYTHONPATH=str(source), HEADRACE_KEY_DIR=str(work / "key"), PYTHONDONTWRITEBYTECODE="1")
    loads = [os.getloadavg()[0]]
    record = {"date": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M"),
              **headrace_facts(tree, python), "machine": machine_facts(), "runs": runs, "note": note,
              "repositories": {}}
    # -P (3.11 and later): the copy's own files never shadow a module, as the copy is the working directory
    interpreter = [python, "-P"] if tuple(int(part) for part in record["python"].split(".")[:2]) >= (3, 11) else [python]
    for name, _, commit, _, single in repositories:
        copy = work / "copies" / name
        copy_clone(clones / name, copy)
        figures = measure_repository(copy, single, interpreter, env, runs, loads)
        figures["peak_mb"] = max(figures[figure]["peak_mb"] for figure in FIGURES)
        figures["commit"] = commit
        record["repositories"][name] = figures
        shutil.rmtree(copy)
        print(f"{name}: " + ", ".join(f"{f} {figures[f]['seconds']:.2f} s" for f in FIGURES)
              + f", peak {figures['peak_mb']:.0f} MB", flush=True)
    record["load"] = {"before": round(loads[0], 1), "max": round(max(loads), 1),
                      "after": round(os.getloadavg()[0], 1)}
    return record


def main(argv=None, repositories=REPOSITORIES) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("clones", type=Path, help="the directory that holds a clone of each repository")
    parser.add_argument("--runs", type=int, default=3, help="runs per figure; the record keeps the median")
    parser.add_argument("--python", default=sys.executable, help="the interpreter that runs Headrace")
    parser.add_argument("--note", default="", help="what else the machine was doing during the runs")
    parser.add_argument("--work", type=Path, help="the work directory for the copies (default: a temporary one)")
    parser.add_argument("--output", type=Path, default=TREE / "docs" / "PERFORMANCE.md")
    parser.add_argument("--tree", type=Path, default=TREE, help="the Headrace checkout to measure (default: this one)")
    args = parser.parse_args(argv)
    if args.runs < 1:
        parser.error("--runs needs a positive whole number")
    if not (args.tree / "src" / "headrace").is_dir():
        parser.error(f"--tree: {args.tree} holds no src/headrace")
    problems = missing_clones(args.clones.resolve(), repositories)
    if problems:
        print(f"perf_record: {len(problems)} of {len(repositories)} repositories cannot be measured:", file=sys.stderr)
        for problem in problems:
            print(f"  {problem}", file=sys.stderr)
        return 2
    work = args.work or Path(tempfile.mkdtemp(prefix="headrace-perf-"))
    try:
        record = run(args.clones.resolve(), work.resolve(), args.python, args.runs, args.note, repositories,
                     args.tree.resolve())
    finally:
        if args.work is None:
            shutil.rmtree(work, ignore_errors=True)
    append_record(args.output, record, repositories)
    print(f"recorded in {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
